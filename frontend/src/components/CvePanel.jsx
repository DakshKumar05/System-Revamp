import React, { useEffect, useState } from "react";
import { fetchCves } from "../services/api";

const SEVERITY_TONE = {
  CRITICAL: "high",
  HIGH: "high",
  MEDIUM: "medium",
  LOW: "low",
};

export default function CvePanel({ appName }) {
  const [state, setState] = useState({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    setState({ status: "loading" });

    fetchCves(appName)
      .then((data) => !cancelled && setState({ status: "done", data }))
      .catch((err) => !cancelled && setState({ status: "error", message: err.message }));

    return () => {
      cancelled = true;
    };
  }, [appName]);

  if (state.status === "loading") {
    return (
      <div className="dd-cve">
        <div className="dd-cve__head">
          <span className="dd-sheet__title">Querying NVD…</span>
          <span className="dd-sheet__note">first lookup can take a few seconds</span>
        </div>
      </div>
    );
  }

  if (state.status === "error") {
    return (
      <div className="dd-cve">
        <div className="dd-empty">Lookup failed: {state.message}</div>
      </div>
    );
  }

  const { data } = state;

  if (data.error) {
    return (
      <div className="dd-cve">
        <div className="dd-empty">{data.error}</div>
      </div>
    );
  }

  return (
    <div className="dd-cve">
      <div className="dd-cve__head">
        <span className="dd-sheet__title">
          Reported vulnerabilities — {data.query}
        </span>
        <span className="dd-sheet__note">
          {data.count} shown{data.cached ? " · cached" : ""} · source NVD
        </span>
      </div>

      {data.findings.length === 0 ? (
        <div className="dd-empty">No advisories matched this product name.</div>
      ) : (
        <ul className="dd-cvelist">
          {data.findings.map((finding, i) => (
            <li key={finding.id} style={{ "--i": i }}>
              <div className="dd-cvelist__top">
                <a href={finding.url} target="_blank" rel="noreferrer noopener">
                  {finding.id}
                </a>
                <span className={`dd-chip dd-chip--${SEVERITY_TONE[finding.severity] || "unknown"}`}>
                  {finding.severity} {finding.score ? finding.score.toFixed(1) : ""}
                </span>
                <span className="dd-cvelist__date">{finding.published}</span>
              </div>
              <p>{finding.summary}</p>
            </li>
          ))}
        </ul>
      )}

      {data.caveat && <div className="dd-cve__caveat">⚑ {data.caveat}</div>}
    </div>
  );
}
