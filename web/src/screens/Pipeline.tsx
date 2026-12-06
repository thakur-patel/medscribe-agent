import { useState } from "react";
import { StepDetail, useNow } from "../agents/details";
import { KIND_HELP, KIND_LABEL, type Kind } from "../agents/manifest";
import { type Trace, finished, lastRun } from "../agents/useRunTrace";
import FlowStrip from "../components/FlowStrip";
import { KindIcon, WorkflowIcon } from "../components/icons";
import ModeChip from "../components/ModeChip";
import { msFmt } from "../rx";
import type { Line } from "../types";

interface Props {
  lines: Line[];
  trace: Trace;
  mode: string;
  onOpen: () => void;
  onBack: () => void;
  /** Open the Agent view. */
  onAgents: () => void;
}

const KINDS: Kind[] = ["model", "bounded_agent", "code", "human"];

export default function Pipeline({ lines, trace, mode, onOpen, onBack, onAgents }: Props) {
  const [picked, setPicked] = useState<string | null>(null);
  const running = trace.nodeIds.some((id) => lastRun(trace, id)?.status === "running");
  const now = useNow(running && !trace.draft);

  const extract = lastRun(trace, "extract")?.summary;
  const repair = lastRun(trace, "repair");
  const elapsed = trace.draft ? trace.totalMs : now - trace.startedAt;
  const speakers = new Set(lines.map((l) => l.speaker)).size;
  const gate = lastRun(trace, "doctor_approval_gate");

  // The detail panel follows the workflow until the user clicks a step.
  const live = trace.nodeIds.find((id) => lastRun(trace, id)?.status === "running");
  const lastActive = [...trace.nodeIds].reverse().find((id) => (trace.runs[id]?.length ?? 0) > 0);
  const current = picked ?? live ?? lastActive ?? trace.nodeIds[0];

  const repairValue =
    repair?.status === "done" ? String(repair.summary?.applied ?? 0) : repair?.status === "skipped" ? "0" : "–";
  const toolValue = extract ? String(trace.tools.length) : "–";

  return (
    <div className="page">
      <div className="row between">
        <div>
          <h2>Understand: the model proposes, code checks</h2>
          <div className="sub">
            {trace.label} · {trace.draft ? "Draft ready for the doctor." : trace.error ? "The workflow stopped." : "Working…"} ·{" "}
            {lines.length} lines, {speakers} speaker type(s)
          </div>
        </div>
        <div className="titleside">
          <ModeChip mode={mode} scenario={trace.scenario} />
          <button className="btn sec agentsbtn" onClick={onAgents}>
            <WorkflowIcon /> How the agents work
          </button>
        </div>
      </div>

      <div className="pipeline">
        <FlowStrip trace={trace} selected={current} onSelect={setPicked} />
        <div className={`decision ${gate?.status === "waiting" ? "on" : ""}`}>
          <div className="row gap10">
            <b>Then the doctor decides</b>
            <span className="muted small">
              Approve (final prescription, PDF, audit entry) · Return for edits (re-checked, new version) · Reject
              (closed with comment). No agent can approve.
            </span>
          </div>
        </div>
        <div className="auditbar">
          <i /> Audit trail: every step above and every decision is recorded with who did it, when, and which version.
        </div>
      </div>

      <div className="stats stats7">
        <Stat value={extract?.fields ? String(extract.fields.filled) : "–"} label="fields filled from the transcript" />
        <Stat value={extract?.fields ? String(extract.fields.flagged) : "–"} label="flagged: not stated or to check" tone="attn" />
        <Stat value={extract ? String(extract.dropped ?? 0) : "–"} label="unsupported values dropped by post-check" />
        <Stat value={repairValue} label="repairs applied by the repair agent" />
        <Stat value={toolValue} label="tool calls" />
        <Stat
          value={extract?.cost_usd != null ? `$${extract.cost_usd.toFixed(4)}` : mode === "offline" && extract ? "$0" : "–"}
          label="model cost (extraction)"
        />
        <Stat value={msFmt(elapsed) || "–"} label={trace.draft ? "end to end" : "elapsed"} />
      </div>

      <div className="grid2">
        <div className="card">
          <StepDetail trace={trace} id={current} lines={lines} onSeeDetails={onAgents} />
        </div>
        <div className="card">
          <b>How to read this</b>
          <ul className="legend">
            {KINDS.map((k) => (
              <li key={k}>
                <span className={`tag ${k}`}>
                  <KindIcon kind={k} size={11} /> {KIND_LABEL[k]}
                </span>{" "}
                {KIND_HELP[k]}
              </li>
            ))}
          </ul>
          {trace.error && <div className="warn">{trace.error}</div>}
          <div className="row end gap10">
            <button className="btn sec" onClick={onBack}>
              {trace.error ? "Back to capture" : "Cancel"}
            </button>
            <button className="btn cta" disabled={!trace.draft || !finished(trace)} onClick={onOpen}>
              Open review →
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function Stat({ value, label, tone }: { value: string; label: string; tone?: "attn" }) {
  return (
    <div className={`stat ${tone ?? ""}`}>
      <b>{value}</b>
      <span>{label}</span>
    </div>
  );
}
