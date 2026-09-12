import React, { useEffect, useState } from "react";
import { Sheet, Chip, Empty } from "./primitives";
import { fetchCatalog, downloadBundle } from "../services/api";

export default function Stores() {
  const [catalog, setCatalog] = useState(null);
  const [chosen, setChosen] = useState([]);
  const [state, setState] = useState("idle");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    fetchCatalog()
      .then((data) => {
        if (cancelled) return;
        setCatalog(data.available);
        setChosen(data.available.map((item) => item.name));
      })
      .catch(() => !cancelled && setCatalog([]));
    return () => {
      cancelled = true;
    };
  }, []);

  const toggle = (name) =>
    setChosen((prev) => (prev.includes(name) ? prev.filter((n) => n !== name) : [...prev, name]));

  const build = async () => {
    setState("working");
    setProgress(0);
    setError(null);
    try {
      await downloadBundle(chosen, (pct) => pct != null && setProgress(pct));
      setState("done");
    } catch (err) {
      setError(err.message);
      setState("idle");
    }
  };

  return (
    <div className="dd-grid">
      <Sheet index={0} title="Ship's stores" note="Installers for machines with no network">
        <p style={{ fontSize: 12, lineHeight: 1.8, color: "var(--ink-soft)", margin: "0 0 18px", maxWidth: "62ch" }}>
          Drydock fetches each vendor's current installer, hashes it, and seals the lot into one
          zip with a <b style={{ color: "var(--ink)" }}>SHA-256 manifest</b>. Carry it to an
          air-gapped machine and verify every file before you run it.
        </p>

        {catalog === null && <Empty>Reading the catalogue…</Empty>}
        {catalog?.length === 0 && <Empty>Catalogue unavailable — is the Drydock API running?</Empty>}

        {catalog?.length > 0 && (
          <>
            <div style={{ display: "flex", flexDirection: "column" }}>
              {catalog.map((item, i) => (
                <label
                  key={item.name}
                  className="dd-reveal"
                  style={{
                    "--i": i,
                    display: "flex",
                    alignItems: "center",
                    gap: 13,
                    padding: "10px 0",
                    borderBottom: "1px solid var(--rule)",
                    cursor: "pointer",
                  }}
                >
                  <input
                    type="checkbox"
                    checked={chosen.includes(item.name)}
                    onChange={() => toggle(item.name)}
                    style={{ accentColor: "var(--vermillion)", width: 15, height: 15 }}
                  />
                  <span style={{ flex: 1 }}>
                    <span className="dd-name">{item.name}</span>
                    <span className="dd-pub">{item.version}</span>
                  </span>
                  <Chip tone={item.pinned ? "medium" : "low"}>
                    {item.pinned ? "pinned" : "evergreen"}
                  </Chip>
                </label>
              ))}
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 16, marginTop: 20, flexWrap: "wrap" }}>
              <button
                type="button"
                className="dd-btn"
                onClick={build}
                disabled={state === "working" || !chosen.length}
              >
                {state === "working" ? `Loading stores… ${progress}%` : `Build bundle (${chosen.length})`}
              </button>
              {state === "done" && <span style={{ color: "var(--petrol)" }}>Bundle delivered.</span>}
              {error && <span style={{ color: "var(--vermillion)" }}>{error}</span>}
            </div>

            {state === "working" && (
              <div className="dd-waterline" style={{ marginTop: 16, height: 8 }}>
                <span className="seg-low" style={{ width: `${progress}%`, animation: "none" }} />
              </div>
            )}
          </>
        )}
      </Sheet>

      <Sheet index={1} title="Verify on arrival">
        <pre
          style={{
            margin: 0,
            fontSize: 11.5,
            lineHeight: 1.9,
            color: "var(--ink-soft)",
            whiteSpace: "pre-wrap",
          }}
        >
{`# Windows
Get-FileHash -Algorithm SHA256 .\\installers\\chrome_installer.exe

# Linux / macOS
sha256sum installers/chrome_installer.exe

Compare against the matching entry in manifest.json.
A mismatch means the file changed in transit — do not run it.`}
        </pre>
      </Sheet>
    </div>
  );
}
