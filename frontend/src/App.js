import React, { useCallback, useEffect, useRef, useState } from "react";
import Survey from "./components/Survey";
import Manifest from "./components/Manifest";
import Fittings from "./components/Fittings";
import Stores from "./components/Stores";
import Drill from "./components/Drill";
import { fetchScan, fetchDrivers, fetchHistory, openDrill } from "./services/api";

const THEME_KEY = "drydock.theme";

function initialTheme() {
  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // Private browsing can make localStorage throw; fall through to the OS setting.
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

const SECTIONS = [
  { id: "survey", idx: "01", label: "Survey", title: "Hull survey", blurb: "One reading of how seaworthy this machine is right now." },
  { id: "manifest", idx: "02", label: "Manifest", title: "The manifest", blurb: "Everything installed aboard, graded against the current release." },
  { id: "fittings", idx: "03", label: "Fittings", title: "Fittings", blurb: "Driver packages, defects Windows has logged, and parts past their service life." },
  { id: "stores", idx: "04", label: "Stores", title: "Ship's stores", blurb: "A sealed, checksummed installer bundle for machines with no network." },
];

export default function App() {
  const [section, setSection] = useState("survey");
  const [scan, setScan] = useState(null);
  const [drivers, setDrivers] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);
  const [scannedAt, setScannedAt] = useState(null);
  const [theme, setTheme] = useState(initialTheme);

  const [drill, setDrill] = useState(null);
  const closeStream = useRef(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      // Not being able to remember the choice is not worth breaking the page over.
    }
  }, [theme]);

  const haulOut = useCallback(async () => {
    setLoading(true);
    setOffline(false);
    const [scanResult, driverResult] = await Promise.allSettled([fetchScan(), fetchDrivers()]);

    if (scanResult.status === "fulfilled") setScan(scanResult.value);
    if (driverResult.status === "fulfilled") setDrivers(driverResult.value);
    if (scanResult.status === "rejected" && driverResult.status === "rejected") setOffline(true);

    // History is written by the scan itself, so read it back afterwards.
    fetchHistory()
      .then((data) => setHistory(data.scans || []))
      .catch(() => setHistory([]));

    setScannedAt(new Date());
    setLoading(false);
  }, []);

  useEffect(() => {
    haulOut();
  }, [haulOut]);

  useEffect(() => () => closeStream.current?.(), []);

  const startDrill = useCallback((appName) => {
    closeStream.current?.();
    setDrill({ app: appName, lines: [], summary: null, running: true, failed: false });

    closeStream.current = openDrill(appName, {
      onEvent: (line) => setDrill((d) => (d ? { ...d, lines: [...d.lines, line] } : d)),
      onSummary: (summary) => setDrill((d) => (d ? { ...d, summary } : d)),
      onEnd: () => setDrill((d) => (d ? { ...d, running: false } : d)),
      onError: () => setDrill((d) => (d ? { ...d, running: false, failed: true } : d)),
    });
  }, []);

  const stopDrill = useCallback(() => {
    closeStream.current?.();
    closeStream.current = null;
    setDrill(null);
  }, []);

  const meta = SECTIONS.find((s) => s.id === section);
  const summary = scan?.summary;

  const tallies = {
    survey: summary ? `${summary.outdated}` : "",
    manifest: summary ? `${summary.total}` : "",
    fittings: drivers?.problemDevices ? `${drivers.problemDevices.length}` : "",
    stores: "",
  };

  return (
    <>
      <div className="dd-ground" />
      <div className="dd-grain" />

      <div className="dd-shell">
        <nav className="dd-rail">
          <div>
            <div className="dd-mark">
              <span className="dd-anchor">⚓</span>
              <h1>Drydock</h1>
            </div>
            <div className="dd-tagline">
              Haul out · Inspect
              <br />
              Patch · Relaunch
            </div>
          </div>

          <div className="dd-nav">
            {SECTIONS.map((item) => (
              <button
                key={item.id}
                type="button"
                className="dd-navitem"
                aria-current={section === item.id}
                onClick={() => setSection(item.id)}
              >
                <span className="idx">{item.idx}</span>
                <span className="lbl">{item.label}</span>
                <span className="tally">{tallies[item.id]}</span>
              </button>
            ))}
          </div>

          <div className="dd-rail-foot">
            <div style={{ fontSize: 10, letterSpacing: "0.12em", textTransform: "uppercase", color: "var(--ink-faint)", lineHeight: 2 }}>
              Last haul-out
              <br />
              <b style={{ color: "var(--ink)", fontWeight: 500 }}>
                {scannedAt ? scannedAt.toLocaleTimeString() : "—"}
              </b>
              <br />
              {scan?.platform || "unknown host"}
            </div>

            <button
              type="button"
              className="dd-themetoggle"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
              aria-label={`Switch to ${theme === "dark" ? "day" : "night"} watch`}
            >
              <span>{theme === "dark" ? "Night watch" : "Day watch"}</span>
              <span className="glyph">{theme === "dark" ? "☾" : "☀"}</span>
            </button>

            <button type="button" className="dd-btn" onClick={haulOut} disabled={loading}>
              {loading ? "Hauling out…" : "Haul out again"}
            </button>
          </div>
        </nav>

        <main className="dd-main">
          <header className="dd-masthead">
            <div>
              <h2>{meta.title}</h2>
              <p className="dd-sub">{meta.blurb}</p>
            </div>
            <div className="dd-stamp">
              Survey <b>{stamp(scannedAt)}</b>
              <br />
              Sheet <b>{meta.idx} / 04</b>
              <br />
              Source <b>{scan?.source === "sample" ? "sample" : "this machine"}</b>
            </div>
          </header>

          <div className="dd-ribbon">
            <span>Drydock v2.0</span>
            <span>{scan?.platform || "—"}</span>
            <span>{summary ? `${summary.total} items` : "no inventory"}</span>
            <span>{drivers?.installedDrivers?.length ?? 0} drivers</span>
          </div>

          {loading ? (
            <div className="dd-loader">
              <div className="dd-sonar" />
              <div>
                <h3>Reading the hull</h3>
                <p>Inventorying software · querying vendor feeds</p>
              </div>
            </div>
          ) : offline ? (
            <div className="dd-notice">
              <span>⚑</span>
              <span>
                <b>No contact with the Drydock API.</b> Start it with{" "}
                <code>uvicorn main:app --port 8000</code> from the <code>backend</code> folder,
                then haul out again.
              </span>
            </div>
          ) : (
            <>
              {section === "survey" && (
                <Survey
                  scan={scan}
                  drivers={drivers}
                  history={history}
                  onDrill={startDrill}
                  onGoto={setSection}
                />
              )}
              {section === "manifest" && (
                <Manifest
                  apps={scan?.apps || []}
                  onDrill={startDrill}
                  drillingApp={drill?.running ? drill.app : null}
                  onUpdated={haulOut}
                />
              )}
              {section === "fittings" && <Fittings drivers={drivers} />}
              {section === "stores" && <Stores />}
            </>
          )}
        </main>
      </div>

      {drill && <Drill {...drill} onClose={stopDrill} />}
    </>
  );
}

function stamp(date) {
  if (!date) return "——";
  return date.toISOString().slice(0, 10).replace(/-/g, ".");
}
