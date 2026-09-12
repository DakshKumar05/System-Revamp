# ⚓ Drydock

**Haul out · Inspect · Patch · Relaunch**

A ship goes into drydock to be lifted out of the water, surveyed hull-to-keel, repaired,
and sent back out. Drydock does the same for a machine: it reads what is actually
installed, grades every item against the version its vendor currently publishes, checks
device drivers for defects, and can seal a checksummed installer bundle for machines that
have no network at all.

---

## Running it

Two processes, one port each.

```bash
# 1. API  (from backend/)
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# 2. Web  (from frontend/)
npm install
npm start                      # http://localhost:3000
```

The web app reads its API location from `frontend/.env`:

```
REACT_APP_API_BASE=http://127.0.0.1:8000
```

Optional backend environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DRYDOCK_ALLOWED_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | comma-separated CORS allow-list |
| `NVD_API_KEY` | unset | free NIST key; raises the CVE rate limit from ~5 to ~50 requests per 30s |

Interactive API docs are at `http://127.0.0.1:8000/docs`.

---

## What it does

### Survey
A single 0–100 hull-condition figure, the spread of risk across everything installed,
and a shortlist of what to patch first.

### Manifest
Every installed application with its version aboard, the version available, and how far
behind it is. Versions are resolved in this order:

1. **Bulk winget inventory** — one `winget list` call resolves most of the machine at once.
2. **Explicit mapping** — for products winget does not match cleanly.
3. **Live vendor feeds** — PyPI, npm, and the official .NET release index.

Anything that still cannot be resolved is recorded in `backend/unknown_apps.json` so the
mapping table can be grown from real data rather than guesswork.

### Fittings
Driver packages, deduplicated to one row each. "Missing" drivers come from
`Win32_PnPEntity.ConfigManagerErrorCode` — the same signal behind the yellow badge in
Device Manager — rather than a hand-written list of drivers a machine may not even need.
Also flags third-party drivers older than four years and anything unsigned.

### Stores
Downloads each vendor's current installer, hashes it, and seals the lot into one zip with
a **SHA-256 manifest** and a `VERIFY.txt`. Built for air-gapped machines: carry it across,
verify every file, then install.

### Known vulnerabilities (CVE lookup)
Each row in the manifest can be checked against the **NIST National Vulnerability
Database**, showing the most recently published advisories for that product with their
CVSS severity and a link to the full record.

This is a *keyword* search on the product name, not a CPE match against your exact build,
and the UI says so on every result. It answers "has this product had vulnerabilities
reported" — not "your specific version is definitely vulnerable". Treat the results as
leads to verify.

NVD allows roughly 5 requests per 30 seconds unauthenticated, so lookups are throttled,
cached for six hours, and only fire when you ask for them — never during a bulk scan.
Set `NVD_API_KEY` (free from NIST) to raise that ceiling and make lookups much faster.

### One-click updates
Apps that winget can manage show an **Update** button, which runs
`winget upgrade --id <id> --silent` on the backend and reports the outcome. Package ids
are validated against a strict pattern so a crafted value cannot be smuggled in as a
command-line flag, and every winget invocation in the codebase shares a single lock.

Some packages install machine-wide and need elevation. If winget reports that, the UI
says so — restart the API from an administrator terminal and try again.

### Scan history
Every scan appends a summary row to a local SQLite database (`backend/drydock.db`), and
the Survey page plots patch health across recent hauls as an inline sparkline. Driver
defects are deliberately excluded from the stored score so history does not depend on
whether the driver endpoint happened to be reachable at the time.

### Breach drill
A scripted, entirely fictional attack timeline streamed over Server-Sent Events, annotated
with MITRE ATT&CK technique IDs and closing with concrete remediation steps. It never
touches the host or the network — it exists to make the cost of an unpatched app legible.
It is kept deliberately separate from the CVE panel so fiction is never mistaken for data.

### Day and night watch
The interface ships in two themes — a bone-paper survey sheet by day, the same document
under a chart-table lamp at night. It follows your OS preference until you pick one, then
remembers the choice.

---

## Layout

```
backend/
  main.py                    FastAPI app — one service, all routes
  routes/cve.py              NVD vulnerability lookup (throttled + cached)
  routes/drivers.py          driver inventory + defect detection
  routes/packages.py         offline bundle builder
  routes/simulate_attack.py  SSE breach drill
  routes/updates.py          one-click winget upgrade
  utils/history.py           SQLite scan history
  utils/scanner.py           cross-platform software inventory
  utils/version_checker.py   version resolution + risk grading
  utils/winget_lock.py       one gate for every winget invocation
frontend/src/
  App.js                     shell, navigation, theme, drill lifecycle
  components/                Survey · Manifest · Fittings · Stores · Drill · CvePanel
  services/api.js            every API call, one base URL
```

### Endpoints

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/scan` | inventory + risk grading (records history) |
| GET | `/history?limit=` | past scan summaries for the trend chart |
| GET | `/drivers` | driver packages, defects, stale and unsigned |
| GET | `/cve?app=&limit=` | NVD advisories for a product |
| POST | `/updates/{winget_id}` | upgrade one package |
| GET | `/packages/catalog` | what can be bundled offline |
| GET | `/packages/offline?apps=` | build the checksummed zip |
| GET | `/drill/{app}` | SSE breach-drill stream |
| GET | `/health` | liveness |

---

## Design

Drydock is drawn as a classification-society survey sheet rather than a neon security
console: bone paper, warm ink, signal vermillion, and one dark inset panel — the drill
recorder — for contrast. Type is **Fraunces** for display and **DM Mono** for data.
No UI framework; the interface is hand-built CSS, which is why the whole bundle is 66 kB.
