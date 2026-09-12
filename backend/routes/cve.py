"""Known-vulnerability lookup against the NIST National Vulnerability Database.

An important honesty note that the UI repeats to the user: this is a *keyword*
search on the product name, not a CPE match against the exact installed build.
It answers "has this product had vulnerabilities reported" — not "your specific
version is definitely vulnerable". Treat results as leads, not verdicts.
"""

import os
import re
import threading
import time
from typing import Dict, List

import requests
from fastapi import APIRouter, Query

router = APIRouter()

NVD_ENDPOINT = "https://services.nvd.nist.gov/rest/json/cves/2.0"

# NVD allows ~5 requests per 30s unencrypted, or 50 with a free key. Leave headroom.
_MIN_INTERVAL = 1.2 if os.getenv("NVD_API_KEY") else 6.5
_RATE_LOCK = threading.Lock()
_last_call = 0.0

CACHE_TTL = 6 * 3600
_CACHE: Dict[str, tuple] = {}
_CACHE_LOCK = threading.Lock()

# Registry display names are noisy: "PyCharm 2025.3.4", "WinRAR 7.13 (64-bit)",
# "Microsoft OneNote - en-us". Reduce to the product name a CVE would be filed under.
_NOISE = re.compile(
    r"\s*\((?:x86|x64|64-bit|32-bit|user|machine)[^)]*\)|"
    r"\s+-\s+[a-z]{2}-[a-z]{2}\b|"
    r"\s+v?\d+(?:\.\d+)+.*$|"
    r"\s+\d{4}\b.*$",
    re.IGNORECASE,
)

SEVERITY_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "NONE": 0, "UNKNOWN": 0}


def clean_product_name(raw: str) -> str:
    name = _NOISE.sub("", raw or "").strip()
    name = re.sub(r"[,:;]+$", "", name).strip()
    return name or (raw or "").strip()


def _throttle() -> None:
    """Serialise outbound NVD calls and space them out enough to stay under the cap."""
    global _last_call
    with _RATE_LOCK:
        wait = _MIN_INTERVAL - (time.time() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.time()


def _severity(cve: Dict) -> tuple:
    """Pull the best available CVSS reading, preferring v3.1 then v3.0 then v2."""
    metrics = cve.get("metrics") or {}
    for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
        entries = metrics.get(key) or []
        if not entries:
            continue
        entry = entries[0]
        data = entry.get("cvssData") or {}
        score = data.get("baseScore")
        # v2 reports severity beside cvssData rather than inside it.
        label = data.get("baseSeverity") or entry.get("baseSeverity") or "UNKNOWN"
        if score is not None:
            return float(score), str(label).upper()
    return 0.0, "UNKNOWN"


def _request(params: Dict) -> Dict:
    headers = {"User-Agent": "Drydock/2.1"}
    api_key = os.getenv("NVD_API_KEY")
    if api_key:
        headers["apiKey"] = api_key

    _throttle()
    response = requests.get(NVD_ENDPOINT, params=params, headers=headers, timeout=25)
    response.raise_for_status()
    return response.json()


_WINDOW = 40


def _lookup(product: str, limit: int) -> List[Dict]:
    # NVD returns keyword matches oldest-first, so a naive query yields CVEs from
    # 2009 for a browser on version 153. Read the total, then page to the tail to
    # get the most recently published advisories.
    head = _request({"keywordSearch": product, "resultsPerPage": 1})
    total = int(head.get("totalResults") or 0)
    if total == 0:
        return []

    if total <= _WINDOW:
        payload = head if total <= 1 else _request(
            {"keywordSearch": product, "resultsPerPage": _WINDOW}
        )
    else:
        payload = _request({
            "keywordSearch": product,
            "resultsPerPage": _WINDOW,
            "startIndex": total - _WINDOW,
        })

    findings = []
    for item in payload.get("vulnerabilities", []):
        cve = item.get("cve") or {}
        identifier = cve.get("id")
        if not identifier:
            continue

        description = next(
            (d.get("value") for d in cve.get("descriptions", []) if d.get("lang") == "en"),
            "",
        )
        score, label = _severity(cve)
        findings.append({
            "id": identifier,
            "severity": label,
            "score": score,
            "published": (cve.get("published") or "")[:10],
            "summary": description[:320] + ("…" if len(description) > 320 else ""),
            "url": f"https://nvd.nist.gov/vuln/detail/{identifier}",
        })

    # Keyword search matches loosely; prefer entries that actually name the product.
    token = product.split()[0].lower() if product.split() else ""
    relevant = [f for f in findings if token and token in f["summary"].lower()]
    if relevant:
        findings = relevant

    # Recency first: a 2009 advisory says little about a build shipped last month.
    findings.sort(
        key=lambda f: (f["published"], SEVERITY_RANK.get(f["severity"], 0), f["score"]),
        reverse=True,
    )
    return findings[:limit]


@router.get("/cve", tags=["Vulnerabilities"])
def search_cves(
    app: str = Query(..., min_length=2, description="Installed application name."),
    limit: int = Query(6, ge=1, le=20),
):
    """Look up vulnerabilities reported against a product, newest and worst first."""
    product = clean_product_name(app)
    cache_key = f"{product.lower()}:{limit}"

    with _CACHE_LOCK:
        hit = _CACHE.get(cache_key)
        if hit and time.time() - hit[1] < CACHE_TTL:
            return {**hit[0], "cached": True}

    try:
        findings = _lookup(product, limit)
        result = {
            "query": product,
            "originalName": app,
            "count": len(findings),
            "findings": findings,
            "source": "NVD",
            "confidence": "keyword-match",
            "caveat": (
                "Matched on product name, not on your exact installed build. "
                "Treat these as leads to verify, not confirmed exposure."
            ),
        }
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else 0
        message = (
            "NVD is rate-limiting these lookups. Wait a moment and try again."
            if status in (403, 429)
            else f"NVD returned HTTP {status}."
        )
        return {"query": product, "findings": [], "count": 0, "error": message}
    except requests.RequestException as exc:
        return {
            "query": product,
            "findings": [],
            "count": 0,
            "error": f"Could not reach NVD: {type(exc).__name__}",
        }

    with _CACHE_LOCK:
        _CACHE[cache_key] = (result, time.time())

    return {**result, "cached": False}
