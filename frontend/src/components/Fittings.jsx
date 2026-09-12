import React, { useMemo, useState } from "react";
import { Sheet, Chip, Empty } from "./primitives";

function years(days) {
  if (days == null) return "undated";
  const value = days / 365;
  return `${value.toFixed(1)} yr old`;
}

export default function Fittings({ drivers }) {
  const [showAll, setShowAll] = useState(false);

  const {
    supported,
    message,
    problemDevices = [],
    staleDrivers = [],
    unsignedDrivers = [],
    installedDrivers = [],
    staleAfterDays = 1460,
  } = drivers || {};

  const byClass = useMemo(() => {
    const groups = {};
    installedDrivers.forEach((d) => {
      const key = d.class || "Unclassified";
      groups[key] = (groups[key] || 0) + 1;
    });
    return Object.entries(groups).sort((a, b) => b[1] - a[1]);
  }, [installedDrivers]);

  if (supported === false) {
    return (
      <Sheet title="Fittings">
        <Empty>{message}</Empty>
      </Sheet>
    );
  }

  return (
    <div className="dd-grid">
      <Sheet
        index={0}
        title="Defect list"
        note="Devices Windows itself reports as unhealthy"
      >
        {problemDevices.length ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {problemDevices.map((device, i) => (
              <div
                key={device.deviceId || `${device.device}-${i}`}
                className="dd-reveal"
                style={{
                  "--i": i,
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "flex-start",
                  gap: 16,
                  paddingBottom: 10,
                  borderBottom: "1px solid var(--rule)",
                }}
              >
                <div>
                  <div className="dd-name">{device.device}</div>
                  <div className="dd-pub">
                    {device.problem} · code {device.code}
                    {device.vendor ? ` · ${device.vendor}` : ""}
                  </div>
                </div>
                <Chip tone={device.severity === "high" ? "high" : "medium"}>
                  {device.status}
                </Chip>
              </div>
            ))}
          </div>
        ) : (
          <Empty>No defects logged. Every device reports a working driver.</Empty>
        )}
      </Sheet>

      <div className="dd-grid dd-grid--2">
        <Sheet
          index={1}
          title="Ageing fittings"
          note={`Third-party, older than ${Math.round(staleAfterDays / 365)} years`}
        >
          {staleDrivers.length ? (
            staleDrivers.map((driver, i) => (
              <div
                key={driver.driver}
                className="dd-reveal"
                style={{
                  "--i": i,
                  display: "flex",
                  justifyContent: "space-between",
                  gap: 14,
                  padding: "8px 0",
                  borderBottom: "1px solid var(--rule)",
                }}
              >
                <div>
                  <div className="dd-name">{driver.driver}.sys</div>
                  <div className="dd-pub">
                    {driver.vendor || "Unknown vendor"} · {driver.device}
                  </div>
                </div>
                <div style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                  <div className="dd-ver">{driver.date || "—"}</div>
                  <div className="dd-pub">{years(driver.ageDays)}</div>
                </div>
              </div>
            ))
          ) : (
            <Empty>Nothing overdue for replacement.</Empty>
          )}
        </Sheet>

        <Sheet index={2} title="Unsigned" note="No verifiable vendor signature">
          {unsignedDrivers.length ? (
            unsignedDrivers.map((driver, i) => (
              <div
                key={driver.driver}
                className="dd-reveal"
                style={{ "--i": i, padding: "8px 0", borderBottom: "1px solid var(--rule)" }}
              >
                <div className="dd-name">{driver.driver}.sys</div>
                <div className="dd-pub">{driver.device}</div>
              </div>
            ))
          ) : (
            <Empty>Every third-party driver carries a valid signature.</Empty>
          )}
        </Sheet>
      </div>

      <Sheet
        index={3}
        title="Full driver register"
        note={`${installedDrivers.length} packages across ${byClass.length} classes`}
      >
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 16 }}>
          {byClass.slice(0, showAll ? byClass.length : 12).map(([name, count]) => (
            <Chip key={name} tone="flag">
              {name} · {count}
            </Chip>
          ))}
        </div>
        <button
          type="button"
          className="dd-btn dd-btn--ghost dd-btn--tiny"
          onClick={() => setShowAll((v) => !v)}
        >
          {showAll ? "Collapse register" : "Show every class"}
        </button>
      </Sheet>
    </div>
  );
}
