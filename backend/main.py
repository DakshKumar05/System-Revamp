"""Drydock API - one service for inventory, driver health, drills and offline bundles.

Run with:  uvicorn main:app --reload --port 8000
"""

import os
import platform
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from routes import cve, drivers, packages, simulate_attack, updates
from utils import history
from utils.scanner import get_installed_apps
from utils.version_checker import check_latest_versions, log_unknown_apps, read_unknown_apps

app = FastAPI(
    title="Drydock API",
    description="Haul the machine out, inspect the hull, patch it, relaunch.",
    version="2.1.0",
)

# Credentials are never sent, so an explicit origin list keeps this spec-compliant.
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "DRYDOCK_ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)

app.include_router(cve.router)
app.include_router(drivers.router)
app.include_router(packages.router)
app.include_router(simulate_attack.router)
app.include_router(updates.router)


@app.get("/health", tags=["Meta"])
def health():
    return {
        "status": "ok",
        "platform": platform.system(),
        "release": platform.release(),
        "time": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/scan", tags=["Inventory"])
def scan_system():
    """Inventory installed software and grade each entry against its latest release."""
    try:
        inventory = get_installed_apps()
        lookup = {app["name"]: app for app in inventory["apps"]}
        results = check_latest_versions(lookup)
        log_unknown_apps(results)

        counts = {"high": 0, "medium": 0, "low": 0, "unknown": 0}
        outdated = 0
        for entry in results:
            counts[entry["risk"]] = counts.get(entry["risk"], 0) + 1
            if entry["status"] == "update-available":
                outdated += 1

        summary = {
            "total": len(results),
            "outdated": outdated,
            "risk": counts,
            "patchScore": history.patch_score(counts, len(results)),
            "scannedAt": datetime.now(timezone.utc).isoformat(),
        }
        history.record_scan(inventory["platform"], inventory["source"], summary)

        return {
            "apps": sorted(results, key=lambda a: -a["riskScore"]),
            "source": inventory["source"],
            "platform": inventory["platform"],
            "reason": inventory.get("reason"),
            "summary": summary,
        }
    except Exception as exc:
        return JSONResponse(status_code=500, content={"error": f"{type(exc).__name__}: {exc}"})


@app.get("/history", tags=["Inventory"])
def scan_history(limit: int = 30):
    """Past scan summaries, oldest first, for plotting patch health over time."""
    return {"scans": history.recent_scans(limit)}


@app.get("/unknown", tags=["Inventory"])
def unresolved_apps():
    """Apps with no known version feed - the backlog for growing the mapping table."""
    data = read_unknown_apps()
    return {"count": len(data), "apps": data}
