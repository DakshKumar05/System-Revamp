"""Build an offline installer bundle for air-gapped machines."""

import hashlib
import json
import os
import shutil
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from typing import Dict, List, Optional

import requests
from fastapi import APIRouter, BackgroundTasks, Query
from fastapi.responses import FileResponse, JSONResponse

from utils.version_checker import DOTNET_INDEX_URL

router = APIRouter()

# Vendor endpoints that always redirect to the current release, so nothing rots.
STATIC_INSTALLERS = {
    "Google Chrome": "https://dl.google.com/chrome/install/latest/chrome_installer.exe",
    "Microsoft Edge": "https://go.microsoft.com/fwlink/?linkid=2108834",
    "Mozilla Firefox": "https://download.mozilla.org/?product=firefox-latest-ssl&os=win64&lang=en-US",
    "PowerShell 7": "https://aka.ms/powershell-release?tag=stable",
}

# Vendors with no evergreen URL. Bump these by hand; the manifest labels them pinned.
PINNED_INSTALLERS = {
    "7-Zip": ("https://www.7-zip.org/a/7z2408-x64.exe", "24.08"),
}

DOTNET_RUNTIMES = {
    "Microsoft .NET Runtime 8.0": "8.0",
    "Microsoft .NET Runtime 6.0": "6.0",
}


def _resolve_dotnet_installer(family: str) -> Optional[Dict]:
    """Look up the current win-x64 runtime installer for a .NET channel."""
    try:
        index = requests.get(DOTNET_INDEX_URL, timeout=10).json()
        channel = next(
            (rel for rel in index.get("releases-index", [])
             if rel.get("channel-version", "").startswith(family)),
            None,
        )
        if not channel:
            return None

        releases = requests.get(channel["releases.json"], timeout=15).json()
        latest = releases.get("latest-runtime")
        for release in releases.get("releases", []):
            runtime = release.get("runtime") or {}
            if runtime.get("version") != latest:
                continue
            for item in runtime.get("files", []):
                if item.get("rid") == "win-x64" and str(item.get("name", "")).endswith(".exe"):
                    return {"url": item["url"], "version": latest, "sha512": item.get("hash", "")}
    except (requests.RequestException, ValueError, KeyError):
        return None
    return None


def catalog() -> Dict[str, Dict]:
    """Everything the offline bundler knows how to fetch."""
    entries = {
        name: {"url": url, "version": "latest", "pinned": False}
        for name, url in STATIC_INSTALLERS.items()
    }
    for name, (url, pinned_version) in PINNED_INSTALLERS.items():
        entries[name] = {"url": url, "version": pinned_version, "pinned": True}
    for name, family in DOTNET_RUNTIMES.items():
        resolved = _resolve_dotnet_installer(family)
        if resolved:
            entries[name] = {**resolved, "pinned": False}
    return entries


@router.get("/packages/catalog", tags=["Updates"])
def get_catalog():
    """List what can be bundled, without downloading anything."""
    return {"available": [{"name": name, **meta} for name, meta in catalog().items()]}


def _download(url: str, destination: str) -> str:
    """Stream a file to disk and return its SHA-256."""
    digest = hashlib.sha256()
    with requests.get(url, stream=True, timeout=60, allow_redirects=True) as resp:
        resp.raise_for_status()
        with open(destination, "wb") as handle:
            for chunk in resp.iter_content(1024 * 512):
                if chunk:
                    handle.write(chunk)
                    digest.update(chunk)
    return digest.hexdigest()


def _filename_for(name: str, url: str) -> str:
    base = os.path.basename(url.split("?")[0].rstrip("/"))
    if not base or "." not in base:
        base = f"{name.replace(' ', '_').lower()}_setup.exe"
    return base


@router.get("/packages/offline", tags=["Updates"])
def generate_offline_package(
    background_tasks: BackgroundTasks,
    apps: Optional[List[str]] = Query(None, description="Subset of catalog names to include."),
):
    """Bundle vendor installers plus a checksum manifest into a single zip."""
    available = catalog()
    wanted = [name for name in (apps or available.keys()) if name in available]

    if not wanted:
        return JSONResponse(
            status_code=400,
            content={"error": "No known installers selected.", "available": sorted(available)},
        )

    workspace = tempfile.mkdtemp(prefix="drydock_")
    zip_path = os.path.join(workspace, f"drydock_offline_{int(time.time())}.zip")
    manifest = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "toolVersion": "2.0.0",
        "items": [],
    }

    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as bundle:
            for name in wanted:
                meta = available[name]
                filename = _filename_for(name, meta["url"])
                staged = os.path.join(workspace, filename)
                try:
                    checksum = _download(meta["url"], staged)
                    bundle.write(staged, arcname=f"installers/{filename}")
                    os.remove(staged)
                    manifest["items"].append({
                        "app": name,
                        "file": f"installers/{filename}",
                        "version": meta.get("version", "latest"),
                        "pinned": meta.get("pinned", False),
                        "sourceUrl": meta["url"],
                        "sha256": checksum,
                        "status": "ok",
                    })
                except (requests.RequestException, OSError) as exc:
                    manifest["items"].append({
                        "app": name,
                        "status": "failed",
                        "sourceUrl": meta["url"],
                        "error": f"{type(exc).__name__}: {exc}",
                    })

            bundle.writestr("manifest.json", json.dumps(manifest, indent=2))
            bundle.writestr("VERIFY.txt", _verify_instructions(manifest))

        background_tasks.add_task(shutil.rmtree, workspace, True)

        return FileResponse(
            path=zip_path,
            filename=os.path.basename(zip_path),
            media_type="application/zip",
        )
    except Exception as exc:
        shutil.rmtree(workspace, ignore_errors=True)
        return JSONResponse(status_code=500, content={"error": str(exc)})


def _verify_instructions(manifest: Dict) -> str:
    lines = [
        "Drydock offline bundle",
        f"Generated: {manifest['generatedAt']}",
        "",
        "Verify each installer before running it on the target machine:",
        "",
        "  PowerShell:  Get-FileHash -Algorithm SHA256 <file>",
        "  Linux/macOS: sha256sum <file>",
        "",
        "Expected checksums",
        "------------------",
    ]
    for item in manifest["items"]:
        if item["status"] == "ok":
            lines.append(f"{item['sha256']}  {item['file']}")
        else:
            lines.append(f"MISSING -- {item['app']}: {item.get('error', 'download failed')}")
    return "\n".join(lines) + "\n"
