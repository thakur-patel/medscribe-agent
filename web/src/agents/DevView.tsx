import { useEffect, useMemo, useRef, useState } from "react";
import { KindIcon, STATUS_TEXT, StatusIcon } from "../components/icons";
import { msFmt } from "../rx";
import { runMs, useNow } from "./details";
import { edgeKey, layoutGraph, takenEdges } from "./graph";
import { KIND_LABEL, specFor } from "./manifest";
import { type Trace, lastRun } from "./useRunTrace";

export interface ViewProps {
  trace: Trace;
  selected: string | null;
  onSelect: (id: string) => void;
}

/**
 * Developer view: the real graph as boxes and arrows. Placement is computed from the stream's
 * nodes and edges. Arrows the run took are solid, the others dashed.
 */
export default function DevView({ trace, selected, onSelect }: ViewProps) {
  const layout = useMemo(() => layoutGraph(trace.nodeIds, trace.edges), [trace.nodeIds, trace.edges]);
  const taken = useMemo(() => takenEdges(trace), [trace]);
  const running = trace.nodeIds.some((id) => lastRun(trace, id)?.status === "running");
  const now = useNow(running);

  const box = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const fit = () => setScale(Math.min(1, el.clientWidth / layout.width));
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, [layout.width]);

  return (
    <div ref={box} className="devbox" style={{ height: layout.height * scale }}>
      <div className="devcanvas" style={{ width: layout.width, height: layout.height, transform: `scale(${scale})` }}>
        <svg className="devsvg" width={layout.width} height={layout.height} aria-hidden="true">
          <defs>
            <marker id="arrow-taken" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
              <path d="M0 0L10 5L0 10z" fill="#0f766e" />
            </marker>
            <marker id="arrow-untaken" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
              <path d="M0 0L10 5L0 10z" fill="#9ca3af" />
            </marker>
          </defs>
          {layout.edges.map((e) => {
            const used = taken.has(e.key);
            return (
              <path
                key={e.key}
                d={e.path}
                className={`dedge ${used ? "taken" : "untaken"} ${e.back ? "back" : ""}`}
                markerEnd={used ? "url(#arrow-taken)" : "url(#arrow-untaken)"}
              />
            );
          })}
        </svg>
        {layout.edges.map(
          (e) =>
            e.label && (
              <div
                key={`l-${e.key}`}
                className={`elabel ${e.label.side} ${taken.has(e.key) ? "taken" : ""}`}
                style={{ left: e.label.x, top: e.label.y }}
              >
                {e.label.text}
              </div>
            ),
        )}
        {layout.nodes.map((n) => {
          if (n.pill) {
            const reached = n.id === "start" || taken.has(edgeKey("extract", "end"));
            return (
              <div
                key={n.id}
                className={`dpill ${reached ? "on" : ""}`}
                style={{ left: n.x - n.w / 2, top: n.y - n.h / 2, width: n.w, height: n.h }}
              >
                {n.id === "start" ? "Start" : "End"}
              </div>
            );
          }
          const spec = specFor(n.id);
          const runs = trace.runs[n.id] ?? [];
          const run = lastRun(trace, n.id);
          const status = run?.status ?? "pending";
          const passes = runs.filter((r) => r.status !== "skipped").length;
          const ms = runMs(run, now);
          return (
            <button
              key={n.id}
              className={`dnode ${status} ${selected === n.id ? "sel" : ""}`}
              style={{ left: n.x - n.w / 2, top: n.y - n.h / 2, width: n.w, height: n.h }}
              onClick={() => onSelect(n.id)}
              aria-label={`${spec.title}, ${KIND_LABEL[spec.kind]}, ${STATUS_TEXT[status]}`}
              aria-pressed={selected === n.id}
            >
              <span className="dtop">
                <span className={`sicon ${status}`}>
                  <StatusIcon status={status} />
                </span>
                <b>{spec.title}</b>
              </span>
              <span className="dmeta">
                <span className={`tag ${spec.kind}`}>
                  <KindIcon kind={spec.kind} size={10} /> {KIND_LABEL[spec.kind]}
                </span>
                {passes > 1 && <span className="tag pass">Pass {passes}</span>}
              </span>
              <span className="dstate">
                {STATUS_TEXT[status]}
                {ms !== undefined && status !== "waiting" && status !== "skipped" ? ` · ${msFmt(ms)}` : ""}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
