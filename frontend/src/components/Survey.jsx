import React from "react";
import { Sheet, Readout, Chip, RiskMeter, Waterline, Empty, Sparkline } from "./primitives";

export default function Survey({ scan, drivers, history, onDrill, onGoto }) {
  const summary = scan?.summary || { total: 0, outdated: 0, risk: {} };
  const counts = summary.risk || {};
  const worst = (scan?.apps || []).filter((a) => a.risk === "high" || a.risk === "medium").slice(0, 6);
  const defects = drivers?.problemDevices?.length || 0;

  const hullScore = computeHull(counts, summary.total, defects);

  return (
    <div className="dd-grid">
      {scan?.source === "sample" && (
        <div className="dd-notice dd-reveal" style={{ "--i": 0 }}>
          <span>⚑</span>
          <span>
            <b>Sample data.</b> The live inventory scan could not run, so this survey is
            showing a demonstration set — not your machine.
            {scan.reason ? ` Reason: ${scan.reason}` : ""}
          </span>
        </div>
      )}

      <div className="dd-grid dd-grid--3">
        <Readout
          index={1}
          label="Hull condition"
          value={`${hullScore}`}
          foot={hullVerdict(hullScore)}
          tone={hullScore < 55 ? "alert" : hullScore < 80 ? "warn" : "ok"}
        />
        <Readout
          index={2}
          label="Items aboard"
          value={summary.total}
          foot={`${summary.outdated} behind the current release`}
        />
        <Readout
          index={3}
          label="Critical"
          value={counts.high || 0}
          foot="A major version or more behind"
          tone={counts.high ? "alert" : "ok"}
        />
        <Readout
          index={4}
          label="Defects"
          value={defects}
          foot="Devices flagged by Windows"
          tone={defects ? "warn" : "ok"}
        />
      </div>

      <Sheet index={5} title="Waterline" note="Condition of everything installed">
        <Waterline counts={counts} total={summary.total} />
      </Sheet>

      <Sheet
        index={6}
        title="Patch health over time"
        note="Recorded on every haul-out · software only"
      >
        <Sparkline
          points={(history || []).map((entry) => ({
            value: entry.hullScore,
            label: entry.scannedAt,
          }))}
        />
      </Sheet>

      <div className="dd-grid dd-grid--2">
        <Sheet index={7} title="Worst offenders" note="Patch these first">
          {worst.length ? (
            worst.map((app, i) => (
              <div
                key={app.name}
                className="dd-reveal"
                style={{
                  "--i": i,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 14,
                  padding: "9px 0",
                  borderBottom: "1px solid var(--rule)",
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div className="dd-name" style={{ overflow: "hidden", textOverflow: "ellipsis" }}>
                    {app.name}
                  </div>
                  <div className="dd-pub">
                    {app.current} → {app.latest}
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <RiskMeter risk={app.risk} score={app.riskScore} index={i} />
                  <button
                    type="button"
                    className="dd-btn dd-btn--ghost dd-btn--tiny"
                    onClick={() => onDrill(app.name)}
                  >
                    Drill
                  </button>
                </div>
              </div>
            ))
          ) : (
            <Empty>Nothing is materially behind. The hull is sound.</Empty>
          )}
        </Sheet>

        <Sheet index={8} title="Survey notes">
          <div style={{ display: "flex", flexDirection: "column", gap: 13, fontSize: 11.5, lineHeight: 1.75 }}>
            <Note label="Scope">
              {summary.total} applications and {drivers?.installedDrivers?.length || 0} driver
              packages were read directly from this machine.
            </Note>
            <Note label="Unread">
              {counts.unknown || 0} items have no published feed to compare against. They are
              logged so their sources can be added later.
            </Note>
            <Note label="Drills">
              Breach drills are entirely fictional and never touch the host or the network. They
              exist to make the cost of an unpatched item legible.
            </Note>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 4 }}>
              <button type="button" className="dd-btn dd-btn--ghost dd-btn--tiny" onClick={() => onGoto("manifest")}>
                Open manifest
              </button>
              <button type="button" className="dd-btn dd-btn--ghost dd-btn--tiny" onClick={() => onGoto("stores")}>
                Build offline bundle
              </button>
            </div>
          </div>
        </Sheet>
      </div>
    </div>
  );
}

function Note({ label, children }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "72px 1fr", gap: 12 }}>
      <Chip tone="flag">{label}</Chip>
      <span style={{ color: "var(--ink-soft)" }}>{children}</span>
    </div>
  );
}

/** A single 0-100 figure: how seaworthy is this machine right now. */
function computeHull(counts, total, defects) {
  if (!total) return 100;
  const penalty =
    ((counts.high || 0) * 9 + (counts.medium || 0) * 3 + defects * 6) / total * 10;
  return Math.max(0, Math.min(100, Math.round(100 - penalty)));
}

function hullVerdict(score) {
  if (score >= 90) return "Seaworthy — no action needed";
  if (score >= 80) return "Sound, with minor work outstanding";
  if (score >= 55) return "Survey overdue — schedule patching";
  return "Do not sail — critical gaps open";
}
