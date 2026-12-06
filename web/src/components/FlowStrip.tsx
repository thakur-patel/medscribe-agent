import "../agents/agents.css";
import { Fragment } from "react";
import { runMs, useNow } from "../agents/details";
import { KIND_LABEL, specFor } from "../agents/manifest";
import { type Trace, lastRun } from "../agents/useRunTrace";
import { msFmt } from "../rx";
import { KindIcon, LoopIcon, STATUS_TEXT, StatusIcon } from "./icons";

interface Props {
  trace: Trace;
  selected: string | null;
  onSelect: (id: string) => void;
}

/**
 * The compact flow: one wrapping row of steps, built from the manifest and the run store.
 * A loop-back arrow is drawn only on an arrow the run really took.
 */
export default function FlowStrip({ trace, selected, onSelect }: Props) {
  const running = trace.nodeIds.some((id) => lastRun(trace, id)?.status === "running");
  const now = useNow(running);
  const ids = trace.nodeIds;
  return (
    <ol className="flowstrip" aria-label="Workflow steps">
      {ids.map((id, i) => {
        const spec = specFor(id);
        const runs = trace.runs[id] ?? [];
        const run = lastRun(trace, id);
        const status = run?.status ?? "pending";
        const passes = runs.filter((r) => r.status !== "skipped").length;
        const ms = runMs(run, now);
        const loop = spec.edges.find((e) => e.loopBack);
        // The loop-back arrow is shown only if the step ran and the target ran again after it.
        const looped =
          !!loop && status !== "pending" && status !== "skipped" && (trace.runs[loop.to]?.length ?? 0) > 1;
        const loopTarget = loop ? specFor(loop.to).title : "";
        const line =
          status === "pending"
            ? "Waiting"
            : status === "skipped"
              ? (run?.summary?.reason ?? "Skipped")
              : status === "running"
                ? `Running · ${msFmt(ms)}`
                : (run?.summary?.headline ?? STATUS_TEXT[status]);
        return (
          <Fragment key={id}>
            {i > 0 && <li className={`flowarrow ${status === "pending" ? "off" : ""}`} aria-hidden="true" />}
            <li className="flowitem">
              <button
                className={`fstep ${status} ${selected === id ? "sel" : ""}`}
                onClick={() => onSelect(id)}
                aria-label={`${spec.title}, ${KIND_LABEL[spec.kind]}, ${STATUS_TEXT[status]}`}
              >
                <span className="ftop">
                  <span className={`sicon ${status}`}>
                    <StatusIcon status={status} />
                  </span>
                  <b>{spec.title}</b>
                </span>
                <span className="ftags">
                  <span className={`tag ${spec.kind}`}>
                    <KindIcon kind={spec.kind} size={11} /> {KIND_LABEL[spec.kind]}
                  </span>
                  {passes > 1 && <span className="tag pass">Pass {passes}</span>}
                </span>
                <span className="fline">{line}</span>
                <span className="fstatus">
                  {STATUS_TEXT[status]}
                  {ms !== undefined && status === "done" ? ` · ${msFmt(ms)}` : ""}
                </span>
                {looped && (
                  <span className="floop">
                    <LoopIcon /> Back to {loopTarget}
                  </span>
                )}
              </button>
            </li>
          </Fragment>
        );
      })}
    </ol>
  );
}
