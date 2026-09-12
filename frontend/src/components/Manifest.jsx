import React, { useMemo, useState } from "react";
import { Sheet, Chip, RiskMeter, Empty, RISK_ORDER, RISK_LABEL } from "./primitives";
import CvePanel from "./CvePanel";
import { applyUpdate } from "../services/api";

const PAGE_SIZE = 12;

const COLUMNS = [
  { key: "name", label: "Item", sortable: true },
  { key: "current", label: "Aboard", sortable: false },
  { key: "latest", label: "Available", sortable: false },
  { key: "riskScore", label: "Condition", sortable: true },
  { key: "actions", label: "", sortable: false },
];

export default function Manifest({ apps, onDrill, drillingApp, onUpdated }) {
  const [query, setQuery] = useState("");
  const [active, setActive] = useState([]);
  const [sort, setSort] = useState({ key: "riskScore", dir: "desc" });
  const [page, setPage] = useState(0);
  const [expanded, setExpanded] = useState(null);
  const [updates, setUpdates] = useState({});

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    let list = apps.filter((app) => {
      const matchesText =
        !needle ||
        app.name.toLowerCase().includes(needle) ||
        (app.publisher || "").toLowerCase().includes(needle);
      const matchesRisk = !active.length || active.includes(app.risk);
      return matchesText && matchesRisk;
    });

    const factor = sort.dir === "asc" ? 1 : -1;
    list = [...list].sort((a, b) => {
      const left = a[sort.key];
      const right = b[sort.key];
      if (typeof left === "number") return (left - right) * factor;
      return String(left).localeCompare(String(right)) * factor;
    });
    return list;
  }, [apps, query, active, sort]);

  const pageCount = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const current = Math.min(page, pageCount - 1);
  const visible = rows.slice(current * PAGE_SIZE, current * PAGE_SIZE + PAGE_SIZE);

  const toggleRisk = (risk) => {
    setPage(0);
    setActive((prev) => (prev.includes(risk) ? prev.filter((r) => r !== risk) : [...prev, risk]));
  };

  const toggleSort = (key, sortable) => {
    if (!sortable) return;
    setSort((prev) =>
      prev.key === key ? { key, dir: prev.dir === "asc" ? "desc" : "asc" } : { key, dir: "desc" }
    );
  };

  const runUpdate = async (app) => {
    setUpdates((prev) => ({ ...prev, [app.name]: { status: "working" } }));
    try {
      const result = await applyUpdate(app.wingetId);
      setUpdates((prev) => ({ ...prev, [app.name]: result }));
      if (result.status === "success") onUpdated?.();
    } catch (err) {
      setUpdates((prev) => ({
        ...prev,
        [app.name]: { status: "failed", message: err.message },
      }));
    }
  };

  return (
    <div className="dd-grid">
      <Sheet index={0}>
        <div className="dd-search">
          <span className="sig">Find</span>
          <input
            value={query}
            placeholder="Search the manifest by name or publisher…"
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(0);
            }}
          />
          <span className="sig">
            {rows.length} / {apps.length}
          </span>
        </div>
        <div className="dd-filters" style={{ marginTop: 14 }}>
          {RISK_ORDER.map((risk) => (
            <button
              key={risk}
              type="button"
              className="dd-filter"
              aria-pressed={active.includes(risk)}
              onClick={() => toggleRisk(risk)}
            >
              {RISK_LABEL[risk]} · {apps.filter((a) => a.risk === risk).length}
            </button>
          ))}
        </div>
      </Sheet>

      <Sheet flush index={1}>
        <div className="dd-tablewrap">
          <table className="dd-table">
            <thead>
              <tr>
                {COLUMNS.map((col) => (
                  <th
                    key={col.key}
                    onClick={() => toggleSort(col.key, col.sortable)}
                    style={{ cursor: col.sortable ? "pointer" : "default" }}
                  >
                    {col.label}
                    {sort.key === col.key && (
                      <span className="caret">{sort.dir === "asc" ? "▲" : "▼"}</span>
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visible.map((app, i) => {
                const update = updates[app.name];
                const open = expanded === app.name;
                return (
                  <React.Fragment key={`${app.name}-${app.current}`}>
                    <tr style={{ "--i": i }}>
                      <td style={{ maxWidth: 320 }}>
                        <div className="dd-name">{app.name}</div>
                        {app.publisher && <div className="dd-pub">{app.publisher}</div>}
                      </td>
                      <td className="dd-ver">{app.current}</td>
                      <td className={`dd-ver${app.status === "update-available" ? " dd-ver--new" : ""}`}>
                        {app.latest}
                        {app.source && <div className="dd-pub">via {app.source}</div>}
                      </td>
                      <td>
                        <div style={{ display: "flex", alignItems: "center", gap: 11 }}>
                          <RiskMeter risk={app.risk} score={app.riskScore} index={i} />
                          <Chip tone={app.risk}>{RISK_LABEL[app.risk]}</Chip>
                        </div>
                      </td>
                      <td>
                        <div style={{ display: "flex", gap: 6, justifyContent: "flex-end", flexWrap: "wrap" }}>
                          <button
                            type="button"
                            className="dd-btn dd-btn--ghost dd-btn--tiny"
                            aria-pressed={open}
                            onClick={() => setExpanded(open ? null : app.name)}
                          >
                            {open ? "Hide CVEs" : "CVEs"}
                          </button>
                          {app.wingetId && app.status === "update-available" && (
                            <button
                              type="button"
                              className="dd-btn dd-btn--tiny"
                              disabled={update?.status === "working"}
                              onClick={() => runUpdate(app)}
                            >
                              {update?.status === "working" ? "Updating…" : "Update"}
                            </button>
                          )}
                          <button
                            type="button"
                            className="dd-btn dd-btn--ghost dd-btn--tiny"
                            disabled={drillingApp === app.name}
                            onClick={() => onDrill(app.name)}
                          >
                            {drillingApp === app.name ? "Running" : "Drill"}
                          </button>
                        </div>
                      </td>
                    </tr>

                    {update && update.status !== "working" && (
                      <tr>
                        <td colSpan={COLUMNS.length} style={{ padding: "0 14px 10px" }}>
                          <div className={`dd-updatenote dd-updatenote--${update.status}`}>
                            <b>{update.status.replace("-", " ")}</b>
                            {update.code ? ` (${update.code})` : ""} — {update.message}
                            {update.output && (
                              <details className="dd-updatenote__more">
                                <summary>winget output</summary>
                                <pre>{update.output}</pre>
                              </details>
                            )}
                          </div>
                        </td>
                      </tr>
                    )}

                    {open && (
                      <tr>
                        <td colSpan={COLUMNS.length} style={{ padding: 0 }}>
                          <CvePanel appName={app.name} />
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
          {!visible.length && <Empty>Nothing on the manifest matches that filter.</Empty>}
        </div>

        <div className="dd-pager">
          <span>
            Sheet {current + 1} of {pageCount} · {rows.length} items
          </span>
          <span style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              className="dd-btn dd-btn--ghost dd-btn--tiny"
              disabled={current === 0}
              onClick={() => setPage(current - 1)}
            >
              ← Prev
            </button>
            <button
              type="button"
              className="dd-btn dd-btn--ghost dd-btn--tiny"
              disabled={current >= pageCount - 1}
              onClick={() => setPage(current + 1)}
            >
              Next →
            </button>
          </span>
        </div>
      </Sheet>
    </div>
  );
}
