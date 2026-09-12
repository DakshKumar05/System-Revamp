"""Apply an update to one installed package via winget."""

import asyncio
import platform
import re
import subprocess
import time

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from utils.version_checker import invalidate_winget_cache
from utils.winget_lock import WINGET_LOCK

router = APIRouter()

# Package ids are vendor.product style. Anchoring on a leading alphanumeric also
# stops a value like "--uninstall" being handed to winget as a flag.
_VALID_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,127}$")

UPGRADE_TIMEOUT = 600

# winget surfaces failures as HRESULTs. Microsoft documents them in hex, so a raw
# decimal like 2147954407 is useless to anyone trying to look one up - always show
# the hex form, and name the ones that come up often.
WINGET_ERRORS = {
    0x8A15002B: ("no-update", "winget reports nothing to upgrade for this package."),
    0x8A150014: ("no-update", "winget has no installed package matching that id."),
    0x8A150011: ("failed", "No installer for this package matches your system."),
    0x80072EE7: ("network", "Could not resolve the vendor's download host. winget reached its own "
                            "catalogue fine, so this is the package's download server - check DNS, "
                            "VPN or firewall, then retry."),
    0x80072EE2: ("network", "The download timed out. The vendor's server may be slow or blocked."),
    0x80072EFD: ("network", "Could not connect to the vendor's download server."),
    0x80072F7D: ("network", "A secure (TLS) connection to the vendor's server failed."),
    0x80072F78: ("network", "The vendor's server returned an invalid response."),
    0x80070005: ("needs-admin", "Access denied. This package needs administrator rights."),
    0x80070652: ("busy", "Another install is already running. Let it finish, then retry."),
}


def _run_upgrade(app_id: str) -> dict:
    started = time.time()
    command = [
        "winget", "upgrade",
        "--id", app_id,
        "--exact",
        "--silent",
        "--accept-package-agreements",
        "--accept-source-agreements",
        "--disable-interactivity",
    ]

    try:
        with WINGET_LOCK:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=UPGRADE_TIMEOUT,
            )
    except subprocess.TimeoutExpired:
        return {
            "status": "timeout",
            "message": f"winget did not finish within {UPGRADE_TIMEOUT}s. It may still be running.",
            "output": "",
            "durationSeconds": round(time.time() - started, 1),
        }
    except OSError as exc:
        return {
            "status": "failed",
            "message": f"Could not launch winget: {exc}",
            "output": "",
            "durationSeconds": round(time.time() - started, 1),
        }

    output = (completed.stdout or "") + (completed.stderr or "")
    # winget animates progress bars and spinners. Drop the escape sequences first,
    # then the drawing characters, so the real message survives readable.
    cleaned = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", output)
    cleaned = re.sub(r"[\r\x00-\x08\x0b-\x1f\x7f]", "", cleaned)
    cleaned = re.sub(r"[█▓▒░■□▬]+", "", cleaned)
    cleaned = "\n".join(line.strip() for line in cleaned.splitlines() if line.strip())

    code = completed.returncode & 0xFFFFFFFF
    status, message = _classify(code, completed.returncode, output)

    return {
        "status": status,
        "message": message,
        "code": f"0x{code:08X}" if completed.returncode else None,
        "output": cleaned[-2000:],
        "durationSeconds": round(time.time() - started, 1),
    }


def _classify(code: int, raw_code: int, output: str) -> tuple:
    if raw_code == 0:
        return "success", "Update applied."

    if code in WINGET_ERRORS:
        return WINGET_ERRORS[code]

    lowered = output.lower()
    if "no applicable upgrade" in lowered or "no installed package" in lowered:
        return "no-update", "winget reports nothing to upgrade for this package."
    if "requires elevation" in lowered or "administrator" in lowered:
        return "needs-admin", (
            "This package needs administrator rights. Restart the Drydock API from an "
            "elevated terminal and try again."
        )

    return "failed", (
        f"winget failed with 0x{code:08X}. The captured output below usually names the cause."
    )


@router.post("/updates/{app_id}", tags=["Updates"])
async def apply_update(app_id: str):
    """Upgrade a single package. Only winget-managed ids are accepted."""
    if platform.system() != "Windows":
        return JSONResponse(
            status_code=400,
            content={"status": "failed", "message": "Applying updates is currently Windows-only."},
        )

    if not _VALID_ID.match(app_id):
        return JSONResponse(
            status_code=400,
            content={"status": "failed", "message": "That does not look like a winget package id."},
        )

    # subprocess.run blocks; keep it off the event loop so the API stays responsive.
    result = await asyncio.to_thread(_run_upgrade, app_id)

    if result["status"] == "success":
        invalidate_winget_cache(app_id)

    return {"id": app_id, **result}
