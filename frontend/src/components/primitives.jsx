import React from "react";

export const RISK_ORDER = ["high", "medium", "low", "unknown"];

export const RISK_LABEL = {
  high: "Critical",
  medium: "Watch",
  low: "Sound",
  unknown: "Unread",
};

export function Sheet({ title, note, flush, style, children, index = 0 }) {
  return (
    <section
      className={`dd-sheet${flush ? " dd-sheet--flush" : ""} dd-reveal`}
      style={{ "--i": index, ...style }}
    >
      {title && (
        <header className="dd-sheet__head" style={flush ? { padding: "16px 20px 11px", margin: 0 } : undefined}>
          <span className="dd-sheet__title">{title}</span>
          {note && <span className="dd-sheet__note">{note}</span>}
        </header>
      )}
      {children}
    </section>
  );
}

export function Readout({ label, value, foot, tone = "", index = 0 }) {
  return (
    <div className={`dd-readout dd-reveal ${tone ? `dd-readout--${tone}` : ""}`} style={{ "--i": index }}>
      <div className="dd-readout__label">{label}</div>
      <div className="dd-readout__value">{value}</div>
      {foot && <div className="dd-readout__foot">{foot}</div>}
    </div>
  );
}

export function Chip({ tone = "unknown", children }) {
  return <span className={`dd-chip dd-chip--${tone}`}>{children}</span>;
}

export function RiskMeter({ risk, score, index = 0 }) {
  return (
    <div className={`dd-meter dd-meter--${risk}`} title={`${RISK_LABEL[risk]} · ${score}/100`}>
      <i style={{ "--w": `${Math.max(score, 3)}%`, "--i": index }} />
    </div>
  );
}

/** Proportional risk distribution drawn as a hull waterline. */
export function Waterline({ counts, total }) {
  if (!total) return null;
  return (
    <>
      <div className="dd-waterline">
        {RISK_ORDER.map((risk, i) => {
          const value = counts[risk] || 0;
          if (!value) return null;
          return (
            <span
              key={risk}
              className={`seg-${risk}`}
              style={{ width: `${(value / total) * 100}%`, animationDelay: `${i * 90}ms` }}
              title={`${RISK_LABEL[risk]}: ${value}`}
            />
          );
        })}
      </div>
      <div className="dd-legend">
        {RISK_ORDER.map((risk) => (
          <span key={risk}>
            <i className={`seg-${risk}`} style={swatch(risk)} />
            {RISK_LABEL[risk]} — {counts[risk] || 0}
          </span>
        ))}
      </div>
    </>
  );
}

function swatch(risk) {
  const map = {
    high: "var(--vermillion)",
    medium: "var(--brass)",
    low: "var(--petrol)",
    unknown: "var(--ink-faint)",
  };
  return { background: map[risk] };
}

export function Empty({ children }) {
  return <div className="dd-empty">{children}</div>;
}

/** Patch-health trend, drawn as inline SVG so no chart library is needed. */
export function Sparkline({ points, height = 84 }) {
  if (!points || points.length < 2) {
    return (
      <Empty>
        {points?.length === 1
          ? "One scan recorded. Haul out again to start a trend."
          : "No history yet — the first scan starts the record."}
      </Empty>
    );
  }

  const width = 100;
  const values = points.map((p) => p.value);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  // Keep a flat line off the very edge so it stays visible.
  const pad = max === min ? 0.5 : 0.12;

  const coords = points.map((point, i) => {
    const x = (i / (points.length - 1)) * width;
    const normalised = (point.value - min) / span;
    const y = height - (pad + normalised * (1 - pad * 2)) * height;
    return { x, y, ...point };
  });

  const line = coords.map((c, i) => `${i ? "L" : "M"}${c.x.toFixed(2)},${c.y.toFixed(2)}`).join(" ");
  const area = `${line} L${width},${height} L0,${height} Z`;
  const last = coords[coords.length - 1];
  const trend = values[values.length - 1] - values[0];

  return (
    <div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        preserveAspectRatio="none"
        style={{ width: "100%", height, display: "block", overflow: "visible" }}
        role="img"
        aria-label={`Patch health across ${points.length} scans`}
      >
        <defs>
          <linearGradient id="dd-spark" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--petrol)" stopOpacity="0.26" />
            <stop offset="100%" stopColor="var(--petrol)" stopOpacity="0" />
          </linearGradient>
        </defs>
        <path d={area} fill="url(#dd-spark)" />
        <path
          d={line}
          fill="none"
          stroke="var(--petrol)"
          strokeWidth="1.5"
          vectorEffect="non-scaling-stroke"
          strokeLinejoin="round"
        />
        <circle cx={last.x} cy={last.y} r="3" fill="var(--vermillion)" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="dd-legend" style={{ justifyContent: "space-between" }}>
        <span>{points.length} scans</span>
        <span>
          low {min} · high {max}
        </span>
        <span style={{ color: trend < 0 ? "var(--vermillion)" : "var(--petrol)" }}>
          {trend > 0 ? `+${trend}` : trend} since first
        </span>
      </div>
    </div>
  );
}
