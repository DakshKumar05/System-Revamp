"""A scripted, entirely fictional breach drill streamed over Server-Sent Events.

Nothing here touches the host or the network. Every line is generated locally from
the script below; it exists to make the cost of an unpatched app legible.
"""

import asyncio
import json
import random
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

router = APIRouter()

# Phases loosely follow the MITRE ATT&CK kill chain so the drill teaches real vocabulary.
SCRIPT = [
    ("recon", "INFO", "Enumerating exposed surface for {app}", "TA0043"),
    ("recon", "INFO", "Fingerprinting build metadata and linked libraries", "T1592"),
    ("discovery", "INFO", "Cross-referencing build against public advisory feeds", "T1518"),
    ("discovery", "WARN", "Advisory match: unpatched build is listed as affected", "T1518.001"),
    ("exploit", "WARN", "Staging proof-of-concept payload against the vulnerable path", "T1203"),
    ("exploit", "CRIT", "Payload accepted - arbitrary code execution in user context", "T1059"),
    ("escalate", "WARN", "Harvesting cached tokens for privilege escalation", "T1134"),
    ("escalate", "CRIT", "Elevated to administrator via token impersonation", "T1134.001"),
    ("persist", "WARN", "Registering scheduled task for persistence", "T1053.005"),
    ("exfil", "CRIT", "Staging archive for exfiltration to 203.0.113.{octet}", "T1041"),
    ("report", "DONE", "Drill complete - no real action was taken on this machine", None),
]

REMEDIATION = [
    "Apply the pending update; it closes the entry point used in step 4.",
    "Remove standing administrator rights from day-to-day accounts.",
    "Alert on new scheduled tasks created outside your deployment window.",
    "Egress-filter outbound traffic to untrusted destinations.",
]


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


@router.get("/drill/{app_name}", tags=["Breach Drill"])
async def run_drill(app_name: str, request: Request, speed: float = 1.0):
    """Stream a simulated breach timeline for one application."""

    pace = max(0.15, min(3.0, 1.0 / speed if speed else 1.0))
    octet = random.randint(2, 254)

    async def timeline():
        try:
            for index, (phase, level, template, technique) in enumerate(SCRIPT, start=1):
                if await request.is_disconnected():
                    return

                event = {
                    "step": index,
                    "total": len(SCRIPT),
                    "progress": round(index / len(SCRIPT) * 100),
                    "phase": phase,
                    "level": level,
                    "technique": technique,
                    "timestamp": _timestamp(),
                    "message": template.format(app=app_name, octet=octet),
                }
                yield f"data: {json.dumps(event)}\n\n"
                await asyncio.sleep(random.uniform(0.45, 1.3) * pace)

            if await request.is_disconnected():
                return

            summary = {
                "app": app_name,
                "simulated": True,
                "outcome": "compromised",
                "phasesCompleted": len({phase for phase, *_ in SCRIPT}),
                "techniques": [t for *_, t in SCRIPT if t],
                "remediation": REMEDIATION,
                "finishedAt": datetime.now(timezone.utc).isoformat(),
            }
            yield f"event: summary\ndata: {json.dumps(summary)}\n\n"
            yield 'event: end\ndata: {"done": true}\n\n'

        except asyncio.CancelledError:
            return

    return StreamingResponse(
        timeline(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
