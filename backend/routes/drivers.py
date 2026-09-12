"""Device driver health: what is broken, what is unsigned, what has gone stale.

Windows already knows which devices lack a working driver - it is the yellow badge
in Device Manager, exposed as Win32_PnPEntity.ConfigManagerErrorCode. Reading that
is far more honest than checking a hand-written list of "expected" drivers, which
cannot tell an absent NVIDIA driver from a machine that has no NVIDIA card.
"""

import json
import platform
import re
import subprocess
from datetime import datetime, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter

router = APIRouter()

STALE_AFTER_DAYS = 365 * 4

# Inbox drivers ship with this placeholder date and are serviced by Windows Update,
# so ageing them like third-party drivers produces nothing but false positives.
_INBOX_PLACEHOLDER_DATES = {"2006-06-21", "1968-06-21"}
_INBOX_VENDORS = ("microsoft", "standard", "generic", "(standard")

# https://learn.microsoft.com/windows/win32/cimwin32prov/win32-pnpentity
DEVICE_PROBLEMS = {
    1: "Device is not configured correctly",
    3: "Driver may be corrupted, or the system is low on resources",
    10: "Device cannot start",
    12: "Device cannot find enough free resources",
    14: "Device requires a restart to work",
    16: "Windows cannot identify all resources this device uses",
    18: "Drivers must be reinstalled",
    19: "Registry configuration is incomplete or damaged",
    21: "Windows is removing the device",
    22: "Device is disabled",
    24: "Device is not present, not working, or missing a driver",
    28: "Drivers are not installed",
    31: "Windows cannot load the drivers for this device",
    32: "A driver service for this device has been disabled",
    35: "Firmware does not include enough information for this device",
    37: "Driver returned a failure when initialising the device",
    38: "A previous instance of the driver is still in memory",
    39: "Driver is corrupted, or missing",
    40: "Registry service key information is invalid",
    43: "Windows stopped this device because it reported problems",
    44: "An application or service shut this device down",
    45: "Device is not connected",
    47: "Device is prepared for safe removal",
    48: "Driver is blocked from starting as it is known to have problems",
    49: "System hive has exceeded its size limit",
    52: "Driver signature could not be verified",
}

_DRIVER_QUERY = (
    "Get-CimInstance Win32_PnPSignedDriver -ErrorAction SilentlyContinue | "
    "Select-Object DeviceName, DriverVersion, DriverDate, InfName, Manufacturer, "
    "DeviceClass, IsSigned | ConvertTo-Json -Compress -Depth 2"
)

_PROBLEM_QUERY = (
    "Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue | "
    "Where-Object { $_.ConfigManagerErrorCode -ne 0 } | "
    "Select-Object Name, DeviceID, ConfigManagerErrorCode, Manufacturer, PNPClass, Status | "
    "ConvertTo-Json -Compress -Depth 2"
)


def _run_powershell(script: str, timeout: int = 90) -> List[Dict]:
    try:
        output = subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            text=True,
            encoding="utf-8",
            errors="replace",
            stderr=subprocess.DEVNULL,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return []

    if not output.strip():
        return []
    try:
        payload = json.loads(output)
    except ValueError:
        return []
    if isinstance(payload, dict):
        return [payload]
    return payload if isinstance(payload, list) else []


def _parse_cim_date(raw) -> str:
    """Normalise CIM date forms into an ISO date string, or an empty string."""
    if not raw:
        return ""
    text = str(raw)

    epoch = re.search(r"/Date\((-?\d+)", text)
    if epoch:
        try:
            return datetime.fromtimestamp(int(epoch.group(1)) / 1000, tz=timezone.utc).date().isoformat()
        except (ValueError, OSError, OverflowError):
            return ""

    if re.match(r"^\d{14}", text):
        try:
            return datetime.strptime(text[:8], "%Y%m%d").date().isoformat()
        except ValueError:
            return ""

    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return ""


def _age_in_days(iso_date: str) -> Optional[int]:
    if not iso_date:
        return None
    try:
        then = datetime.fromisoformat(iso_date).replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - then).days


def _is_inbox(vendor: str, date: str) -> bool:
    return date in _INBOX_PLACEHOLDER_DATES or vendor.lower().startswith(_INBOX_VENDORS)


def _collect_drivers() -> List[Dict]:
    """One row per driver package, not per device instance bound to it."""
    by_inf: Dict[str, Dict] = {}

    for row in _run_powershell(_DRIVER_QUERY):
        inf = (row.get("InfName") or "").strip()
        name = inf.rsplit(".", 1)[0].lower() if inf else ""
        if not name:
            continue

        vendor = (row.get("Manufacturer") or "").strip()
        date = _parse_cim_date(row.get("DriverDate"))
        entry = {
            "driver": name,
            "device": (row.get("DeviceName") or "Unknown device").strip(),
            "class": (row.get("DeviceClass") or "").strip().title(),
            "vendor": vendor,
            "version": (row.get("DriverVersion") or "").strip(),
            "date": date,
            "signed": bool(row.get("IsSigned")),
            "inbox": _is_inbox(vendor, date),
            "deviceCount": 1,
        }

        existing = by_inf.get(name)
        if existing is None:
            by_inf[name] = entry
        else:
            existing["deviceCount"] += 1
            if date > existing["date"]:
                existing.update({k: entry[k] for k in ("device", "version", "date")})

    return sorted(by_inf.values(), key=lambda d: d["driver"])


def _collect_problems() -> List[Dict]:
    """Devices Windows itself reports as unhealthy."""
    problems = []
    for row in _run_powershell(_PROBLEM_QUERY):
        code = row.get("ConfigManagerErrorCode")
        try:
            code = int(code)
        except (TypeError, ValueError):
            continue

        problems.append({
            "device": (row.get("Name") or "Unknown device").strip(),
            "vendor": (row.get("Manufacturer") or "").strip(),
            "class": (row.get("PNPClass") or "").strip().title(),
            "deviceId": (row.get("DeviceID") or "").strip(),
            "code": code,
            "problem": DEVICE_PROBLEMS.get(code, f"Unrecognised problem code {code}"),
            "severity": "high" if code in (24, 28, 31, 39, 52) else "medium",
            "status": "missing" if code in (24, 28, 39) else "faulty",
        })
    return sorted(problems, key=lambda d: (d["severity"] != "high", d["device"]))


@router.get("/drivers", tags=["Drivers"])
def get_drivers():
    """Driver packages, devices Windows flags as unhealthy, and ageing third-party drivers."""
    if platform.system() != "Windows":
        return {
            "supported": False,
            "platform": platform.system(),
            "installedDrivers": [],
            "problemDevices": [],
            "staleDrivers": [],
            "unsignedDrivers": [],
            "message": "Driver inspection is currently Windows-only.",
        }

    drivers = _collect_drivers()

    stale, unsigned = [], []
    for entry in drivers:
        age = _age_in_days(entry["date"])
        entry["ageDays"] = age
        # Only third-party drivers age meaningfully; inbox drivers keep a fixed date.
        if age is not None and age > STALE_AFTER_DAYS and not entry["inbox"]:
            stale.append(entry)
        if not entry["signed"] and not entry["inbox"]:
            unsigned.append(entry)

    return {
        "supported": True,
        "platform": "Windows",
        "installedDrivers": drivers,
        "problemDevices": _collect_problems(),
        "staleDrivers": sorted(stale, key=lambda d: d["ageDays"], reverse=True),
        "unsignedDrivers": unsigned,
        "staleAfterDays": STALE_AFTER_DAYS,
    }
