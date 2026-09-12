import React, { useEffect, useRef } from "react";

export default function Drill({ app, lines, summary, running, failed, onClose }) {
  const tail = useRef(null);

  useEffect(() => {
    tail.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [lines, summary]);

  const progress = summary ? 100 : lines.length ? lines[lines.length - 1].progress : 0;

  return (
    <aside className="dd-drill" role="log" aria-live="polite">
      <div className="dd-drill__bar">
        <span>
          {running && <span className="dot" />}
          Breach drill — simulated
        </span>
        <button type="button" className="dd-drill__close" onClick={onClose}>
          Close
        </button>
      </div>
      <div className="dd-drill__progress">
        <i style={{ width: `${progress}%` }} />
      </div>

      <div className="dd-drill__body">
        <div className="dd-line" style={{ marginBottom: 8 }}>
          <span className="t">--:--:--</span>
          <span className="p">target</span>
          <span className="m" style={{ color: "#e8e0c6" }}>
            {app}
          </span>
        </div>

        {lines.map((line, i) => (
          <div
            key={`${line.step}-${i}`}
            className={`dd-line dd-line--${line.level}`}
            style={{ animationDelay: `${Math.min(i, 3) * 40}ms` }}
          >
            <span className="t">{line.timestamp}</span>
            <span className="p">{line.phase}</span>
            <span className="m">
              {line.message}
              {line.technique && <span className="tech">[{line.technique}]</span>}
            </span>
          </div>
        ))}

        {failed && (
          <div className="dd-line dd-line--CRIT">
            <span className="t" />
            <span className="p">error</span>
            <span className="m">Lost the stream. Is the Drydock API running?</span>
          </div>
        )}
        <div ref={tail} />
      </div>

      {summary && (
        <div className="dd-drill__summary">
          <h4>How this is closed off</h4>
          <ol>
            {summary.remediation.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ol>
        </div>
      )}
    </aside>
  );
}
