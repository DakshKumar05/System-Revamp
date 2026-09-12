"""Inventory the software installed on the host machine."""

import json
import platform
import subprocess
from typing import Dict, List

# Shown only when a real scan is impossible, and always tagged as such in the
# API response so the UI never presents fabricated rows as live data.
SAMPLE_INVENTORY = [
    {"name": "Node.js", "version": "20.11.0", "publisher": "OpenJS Foundation"},
    {"name": "Google Chrome", "version": "126.0.6478.62", "publisher": "Google LLC"},
    {"name": "Python 3", "version": "3.11.4", "publisher": "Python Software Foundation"},
    {"name": "Microsoft Edge", "version": "125.0.2535.51", "publisher": "Microsoft"},
    {"name": "Epic Games Launcher", "version": "1.4.0.0", "publisher": "Epic Games"},
    {"name": "Microsoft .NET Host - 6.0", "version": "6.0.11", "publisher": "Microsoft"},
]

# Registry flags that mark an entry as an update or a hidden sub-component
# rather than a product a user actually installed.
_UPDATE_RELEASE_TYPES = {"Security Update", "Update Rollup", "Hotfix", "ServicePack"}


def _scan_windows() -> List[Dict[str, str]]:
    import winreg

    def read(key, name):
        try:
            return winreg.QueryValueEx(key, name)[0]
        except OSError:
            return None

    def harvest(hive, path, view_flag):
        found = []
        try:
            root = winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view_flag)
        except OSError:
            return found

        with root:
            subkey_count = winreg.QueryInfoKey(root)[0]
            for index in range(subkey_count):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, index)) as entry:
                        name = read(entry, "DisplayName")
                        if not name:
                            continue
                        if read(entry, "SystemComponent") == 1:
                            continue
                        if read(entry, "ReleaseType") in _UPDATE_RELEASE_TYPES:
                            continue
                        # An entry with a parent is a patch to another product.
                        if read(entry, "ParentKeyName"):
                            continue

                        version = read(entry, "DisplayVersion")
                        found.append({
                            "name": str(name).strip(),
                            "version": str(version).strip() if version else "Unknown",
                            "publisher": str(read(entry, "Publisher") or "").strip(),
                        })
                except OSError:
                    continue
        return found

    hives = [
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Wow6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]

    raw = []
    for hive, path in hives:
        raw.extend(harvest(hive, path, winreg.KEY_WOW64_64KEY))
        raw.extend(harvest(hive, path, winreg.KEY_WOW64_32KEY))

    seen, apps = set(), []
    for app in raw:
        key = (app["name"].lower(), app["version"])
        if key not in seen:
            seen.add(key)
            apps.append(app)
    return apps


def _scan_linux() -> List[Dict[str, str]]:
    output = subprocess.check_output(
        ["dpkg-query", "-W", "-f=${Package}\t${Version}\t${Maintainer}\n"],
        text=True,
        timeout=30,
    )
    apps = []
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[0].strip():
            apps.append({
                "name": parts[0].strip(),
                "version": parts[1].strip() or "Unknown",
                "publisher": parts[2].strip() if len(parts) > 2 else "",
            })
    return apps


def _scan_macos() -> List[Dict[str, str]]:
    output = subprocess.check_output(
        ["system_profiler", "SPApplicationsDataType", "-json"],
        timeout=120,
    )
    data = json.loads(output)
    apps = []
    for entry in data.get("SPApplicationsDataType", []):
        name = entry.get("_name")
        if not name:
            continue
        apps.append({
            "name": name.strip(),
            "version": (entry.get("version") or "Unknown").strip(),
            "publisher": (entry.get("obtained_from") or "").strip(),
        })
    return apps


def scan_installed_apps() -> List[Dict[str, str]]:
    """Read the host's software inventory. Raises if the platform scan fails."""
    scanners = {"Windows": _scan_windows, "Linux": _scan_linux, "Darwin": _scan_macos}
    scanner = scanners.get(platform.system())
    if scanner is None:
        raise RuntimeError(f"Unsupported platform: {platform.system()}")
    return scanner()


def get_installed_apps() -> Dict:
    """Inventory the host, falling back to a clearly-labelled sample set."""
    try:
        apps = scan_installed_apps()
        if apps:
            return {"apps": apps, "source": "system", "platform": platform.system()}
        reason = "The platform scan returned no entries."
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"

    return {
        "apps": list(SAMPLE_INVENTORY),
        "source": "sample",
        "platform": platform.system(),
        "reason": reason,
    }
