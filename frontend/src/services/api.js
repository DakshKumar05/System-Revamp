const BASE = (process.env.REACT_APP_API_BASE || "http://127.0.0.1:8000").replace(/\/$/, "");

async function getJSON(path, init) {
  const res = await fetch(`${BASE}${path}`, init);
  if (!res.ok) throw new Error(`${path} responded ${res.status}`);
  return res.json();
}

export const fetchScan = () => getJSON("/scan");
export const fetchDrivers = () => getJSON("/drivers");
export const fetchCatalog = () => getJSON("/packages/catalog");
export const fetchHistory = (limit = 30) => getJSON(`/history?limit=${limit}`);
export const fetchCves = (appName, limit = 6) =>
  getJSON(`/cve?app=${encodeURIComponent(appName)}&limit=${limit}`);

/** Ask winget to upgrade one package. Resolves with a status, never throws on a
 *  refusal — the backend reports "needs-admin"/"no-update" as normal responses. */
export const applyUpdate = (wingetId) =>
  getJSON(`/updates/${encodeURIComponent(wingetId)}`, { method: "POST" });

/** Open the drill stream. Returns a close() handle. */
export function openDrill(appName, { onEvent, onSummary, onEnd, onError }) {
  const source = new EventSource(`${BASE}/drill/${encodeURIComponent(appName)}`);

  source.onmessage = (e) => onEvent(JSON.parse(e.data));
  // The backend ends the stream with named events, which never reach onmessage.
  source.addEventListener("summary", (e) => onSummary(JSON.parse(e.data)));
  source.addEventListener("end", () => {
    source.close();
    onEnd();
  });
  source.onerror = () => {
    source.close();
    onError();
  };

  return () => source.close();
}

/** Stream the offline bundle so real byte progress can be reported. */
export async function downloadBundle(apps, onProgress) {
  const query = apps?.length
    ? `?${apps.map((a) => `apps=${encodeURIComponent(a)}`).join("&")}`
    : "";
  const res = await fetch(`${BASE}/packages/offline${query}`);
  if (!res.ok) throw new Error(`Bundle request failed (${res.status})`);

  const total = Number(res.headers.get("Content-Length")) || 0;
  const reader = res.body.getReader();
  const chunks = [];
  let loaded = 0;

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    loaded += value.length;
    onProgress?.(total ? Math.round((loaded / total) * 100) : null, loaded);
  }

  const url = URL.createObjectURL(new Blob(chunks, { type: "application/zip" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "drydock_offline_bundle.zip";
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
