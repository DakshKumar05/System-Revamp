"""Resolve the latest published version for installed software and grade the gap."""

import json
import re
import subprocess
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional

import requests
from packaging import version as semver

from utils.winget_lock import WINGET_LOCK as _WINGET_LOCK

CACHE_TTL = 3600
_CACHE: Dict[str, tuple] = {}
_CACHE_LOCK = threading.Lock()

UNKNOWN = "Unknown"
SUBPROCESS_TIMEOUT = 25

APP_NAME_MAPPING = {
    "Python 3": {"type": "winget", "query": "Python.Python.3.13"},
    "Node.js": {"type": "winget", "query": "OpenJS.NodeJS"},
    "Java SE Development Kit": {"type": "winget", "query": "Oracle.JDK.22"},
    "Microsoft Edge": {"type": "winget", "query": "Microsoft.Edge"},
    "Google Chrome": {"type": "winget", "query": "Google.Chrome"},
    "Mozilla Firefox": {"type": "winget", "query": "Mozilla.Firefox"},
    "7-Zip": {"type": "winget", "query": "7zip.7zip"},
    "Git": {"type": "winget", "query": "Git.Git"},
    "VLC media player": {"type": "winget", "query": "VideoLAN.VLC"},
    "Notepad++": {"type": "winget", "query": "Notepad++.Notepad++"},
    "Microsoft Visual Studio Code": {"type": "winget", "query": "Microsoft.VisualStudioCode"},
    "Epic Games Launcher": {"type": "winget", "query": "EpicGames.EpicGamesLauncher"},
    "Epic Online Services": {"type": "winget", "query": "EpicGames.EpicOnlineServices"},
    "pip": {"type": "pypi", "query": "pip"},
    "setuptools": {"type": "pypi", "query": "setuptools"},
    "Microsoft .NET Host - 6.0": {"type": "dotnet", "version_family": "6.0"},
    "Microsoft .NET Host - 8.0": {"type": "dotnet", "version_family": "8.0"},
    "Microsoft .NET Host - 9.0": {"type": "dotnet", "version_family": "9.0"},
    "Microsoft ASP.NET Core 6.0": {"type": "dotnet", "version_family": "6.0"},
    "Microsoft ASP.NET Core 8.0": {"type": "dotnet", "version_family": "8.0"},
}

# Runtimes with no queryable feed; refresh these by hand when a new one ships.
PINNED_VERSIONS = {
    "Microsoft Visual C++ 2015-2022 X64 Minimum Runtime": "14.42.34438",
    "Microsoft Visual C++ 2015-2022 X86 Minimum Runtime": "14.42.34438",
    "Microsoft Visual C++ 2019 X64 Debug Runtime": "14.29.30157",
    "Microsoft Visual C++ 2019 X86 Debug Runtime": "14.29.30157",
}

DOTNET_INDEX_URL = "https://dotnetcli.blob.core.windows.net/dotnet/release-metadata/releases-index.json"

_UNKNOWN_LOG = Path(__file__).resolve().parent.parent / "unknown_apps.json"


def _cached(key: str, fetch):
    now = time.time()
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit and now - hit[1] < CACHE_TTL:
            return hit[0]

    value = fetch()

    with _CACHE_LOCK:
        _CACHE[key] = (value, time.time())
    return value


def check_pypi(package: str) -> str:
    def fetch():
        try:
            resp = requests.get(f"https://pypi.org/pypi/{package}/json", timeout=8)
            if resp.ok:
                return resp.json()["info"]["version"]
        except (requests.RequestException, KeyError, ValueError):
            pass
        return UNKNOWN

    return _cached(f"pypi:{package}", fetch)


def check_npm(package: str) -> str:
    def fetch():
        try:
            resp = requests.get(f"https://registry.npmjs.org/{package}/latest", timeout=8)
            if resp.ok:
                return resp.json()["version"]
        except (requests.RequestException, KeyError, ValueError):
            pass
        return UNKNOWN

    return _cached(f"npm:{package}", fetch)


def check_winget(app_id: str) -> str:
    def fetch():
        try:
            with _WINGET_LOCK:
                output = subprocess.check_output(
                    ["winget", "show", "--id", app_id, "--exact",
                     "--accept-source-agreements", "--disable-interactivity"],
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    stderr=subprocess.DEVNULL,
                    timeout=SUBPROCESS_TIMEOUT,
                )
            match = re.search(r"Version:\s*([\d][\w\.\-]*)", output)
            if match:
                return match.group(1).strip()
        except (OSError, subprocess.SubprocessError):
            pass
        return UNKNOWN

    return _cached(f"winget:{app_id}", fetch)


def winget_inventory() -> Dict[str, Dict]:
    """Ask winget once what it knows about everything installed.

    `winget list` already resolves installed software to package ids and reports an
    Available column when an upgrade exists. Harvesting that in a single call
    resolves far more of the inventory than a hand-maintained mapping table ever
    could, and an entry with a source but no Available value is known-current.
    """

    def fetch():
        try:
            with _WINGET_LOCK:
                output = subprocess.check_output(
                    ["winget", "list", "--accept-source-agreements", "--disable-interactivity"],
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    stderr=subprocess.DEVNULL,
                    timeout=180,
                )
        except (OSError, subprocess.SubprocessError):
            return {}

        lines = [line.rstrip() for line in output.splitlines()]
        header_index = next(
            (i for i, line in enumerate(lines)
             if line.startswith("Name") and "Id" in line and "Version" in line),
            None,
        )
        if header_index is None:
            return {}

        header = lines[header_index]
        # Columns are fixed-width; take each field's start from the header itself.
        bounds = {}
        for field in ("Name", "Id", "Version", "Available", "Source"):
            position = header.find(field)
            if position >= 0:
                bounds[field] = position
        order = sorted(bounds.items(), key=lambda kv: kv[1])

        def slice_row(row, field):
            start = bounds.get(field)
            if start is None or start >= len(row):
                return ""
            following = [pos for _, pos in order if pos > start]
            end = following[0] if following else len(row)
            return row[start:end].strip()

        inventory = {}
        for row in lines[header_index + 1:]:
            if not row.strip() or set(row.strip()) <= {"-"}:
                continue
            name = slice_row(row, "Name")
            if not name:
                continue
            inventory[name.strip().lower()] = {
                "id": slice_row(row, "Id"),
                "current": slice_row(row, "Version"),
                "available": slice_row(row, "Available"),
                "feed": slice_row(row, "Source"),
            }
        return inventory

    return _cached("winget:inventory", fetch)


def check_dotnet(version_family: str) -> str:
    def fetch():
        try:
            index = requests.get(DOTNET_INDEX_URL, timeout=8).json()
            for release in index.get("releases-index", []):
                if release.get("channel-version", "").startswith(version_family):
                    return release.get("latest-runtime") or UNKNOWN
        except (requests.RequestException, ValueError):
            pass
        return UNKNOWN

    return _cached(f"dotnet:{version_family}", fetch)


def _normalise(raw: str) -> Optional[semver.Version]:
    """Coerce vendor version strings such as '6.0.11.30726' into something comparable."""
    if not raw or raw == UNKNOWN:
        return None
    cleaned = re.sub(r"^[vV]", "", str(raw).strip())
    match = re.match(r"\d+(?:\.\d+){0,3}", cleaned)
    if not match:
        return None
    try:
        return semver.parse(match.group(0))
    except semver.InvalidVersion:
        return None


def assess_risk(current: str, latest: str) -> Dict:
    """Grade how far behind an install is. Returns a level plus a 0-100 score."""
    cur, lat = _normalise(current), _normalise(latest)
    if cur is None or lat is None:
        return {"risk": "unknown", "riskScore": 0, "status": "unknown"}

    if cur >= lat:
        return {"risk": "low", "riskScore": 8, "status": "up-to-date"}

    major_gap = lat.major - cur.major
    if major_gap >= 1:
        return {"risk": "high", "riskScore": min(100, 70 + major_gap * 10), "status": "update-available"}

    minor_gap = lat.minor - cur.minor
    if minor_gap >= 1:
        return {"risk": "medium", "riskScore": min(69, 40 + minor_gap * 5), "status": "update-available"}

    # Patch releases are where security fixes land, so a long patch tail still counts.
    patch_gap = (lat.micro or 0) - (cur.micro or 0)
    if patch_gap >= 10:
        return {"risk": "medium", "riskScore": min(69, 40 + patch_gap), "status": "update-available"}

    return {"risk": "low", "riskScore": 25, "status": "update-available"}


def _resolve_latest(app_name: str) -> tuple:
    """Return (latest_version, feed_name, winget_id) for an installed application.

    The winget id is carried back so a one-click upgrade can target the exact
    package later, without having to re-derive the match.
    """
    # The bulk winget inventory is both cheaper and better-matched than any
    # hand-written entry, so it gets first refusal.
    entry = winget_inventory().get(app_name.strip().lower())
    if entry and entry.get("feed"):
        latest = entry["available"] or entry["current"] or UNKNOWN
        return latest, "winget", entry.get("id") or None

    mapping = APP_NAME_MAPPING.get(app_name)

    if mapping is None:
        # Registry display names carry suffixes such as "(64-bit)" or a version
        # number; retry against the bare product name before giving up.
        stem = re.split(r"\s+\d|\s*\(", app_name)[0].strip()
        mapping = APP_NAME_MAPPING.get(stem)

    if mapping:
        kind = mapping["type"]
        if kind == "winget":
            return check_winget(mapping["query"]), "winget", mapping["query"]
        if kind == "pypi":
            return check_pypi(mapping["query"]), "pypi", None
        if kind == "npm":
            return check_npm(mapping["query"]), "npm", None
        if kind == "dotnet":
            return check_dotnet(mapping["version_family"]), "dotnet", None

    if app_name in PINNED_VERSIONS:
        return PINNED_VERSIONS[app_name], "pinned", None

    lowered = app_name.lower()

    if "python" in lowered:
        if "pip" in lowered:
            return check_pypi("pip"), "pypi", None
        return check_winget("Python.Python.3.13"), "winget", "Python.Python.3.13"
    if "node.js" in lowered or lowered.startswith("npm"):
        return check_npm("npm"), "npm", None
    if ".net" in lowered:
        family = re.search(r"(\d+\.\d+)", app_name)
        if family:
            return check_dotnet(family.group(1)), "dotnet", None

    return UNKNOWN, None, None


def invalidate_winget_cache(app_id: Optional[str] = None) -> None:
    """Drop cached winget answers so the next scan reflects a fresh upgrade."""
    with _CACHE_LOCK:
        _CACHE.pop("winget:inventory", None)
        if app_id:
            _CACHE.pop(f"winget:{app_id}", None)


def check_latest_versions(installed_apps: Dict[str, Dict], max_workers: int = 8) -> List[Dict]:
    """Grade every installed app against its newest published release."""

    def grade(item):
        name, meta = item
        current = meta.get("version", UNKNOWN)
        latest, feed, winget_id = _resolve_latest(name)
        verdict = assess_risk(current, latest)
        return {
            "name": name,
            "current": current,
            "latest": latest,
            "wingetId": winget_id,
            "publisher": meta.get("publisher", ""),
            "source": feed,
            **verdict,
        }

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(grade, installed_apps.items()))


def log_unknown_apps(results: List[Dict]) -> None:
    """Track apps we cannot resolve, so the mapping table can be grown over time."""
    counts = defaultdict(int)
    if _UNKNOWN_LOG.exists():
        try:
            counts.update(json.loads(_UNKNOWN_LOG.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass

    for app in results:
        if app["latest"] == UNKNOWN:
            counts[app["name"]] += 1

    try:
        _UNKNOWN_LOG.write_text(json.dumps(dict(counts), indent=2), encoding="utf-8")
    except OSError:
        pass


def read_unknown_apps() -> Dict:
    if not _UNKNOWN_LOG.exists():
        return {}
    try:
        return json.loads(_UNKNOWN_LOG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
