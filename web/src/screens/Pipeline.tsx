import { Fragment, useEffect, useState } from "react";
import { msFmt } from "../rx";
import type { Draft, Line, NodeId, NodeState } from "../types";

export type NodeMap = Record<NodeId, NodeState>;

export interface RunState {
  nodes: NodeMap;
  draft: Draft | null;
  error: string | null;
  totalMs: number;
  startedAt: number;
  label: string;
}

export const NODE_IDS: NodeId[] = [
  "extract",
  "get_patient_history",
  "find_medications",
  "validate_rules",
  "assemble_review_package",
  "doctor_approval_gate",
];

export const emptyNodes = (): NodeMap =>
  Object.fromEntries(NODE_IDS.map((id) => [id, { status: "pending" }])) as NodeMap;

const META: Record<NodeId, { title: string; agent: string; kind: "model" | "code" | "human"; desc: string }> = {
  extract: {
    title: "Extract and ground",
    agent: "C1 pipeline",
    kind: "model",
    desc: "The model proposes every field. Code then requires each value to cite transcript lines, or drops it.",
  },
  get_patient_history: {
    title: "Patient history",
    agent: "Patient-records tool",
    kind: "code",
    desc: "Looks up prior records as context for the doctor. Never merged into the prescription.",
  },
  find_medications: {
    title: "Formulary check",
    agent: "Formulary search",
    kind: "code",
    desc: "Finds formulary candidates for each prescribed medicine. Never substitutes one.",
  },
  validate_rules: {
    title: "Safety rules",
    agent: "Deterministic rules",
    kind: "code",
    desc: "Plain-code checks on numbers, medication details and evidence. No model involved.",
  },
  assemble_review_package: {
    title: "Review package",
    agent: "Assembly agent",
    kind: "code",
    desc: "Bundles the draft, raw model output, checks and context for the doctor.",
  },
  doctor_approval_gate: {
    title: "Doctor approval",
    agent: "Human in the loop",
    kind: "human",
    desc: "The workflow pauses here. No agent can approve a prescription.",
  },
};
const KIND_LABEL = { model: "AI model", code: "Plain code", human: "Human" } as const;

interface Props {
  lines: Line[];
  run: RunState;
  mode: string;
  onOpen: () => void;
  onBack: () => void;
}

type Pick = NodeId | "input";

export default function Pipeline({ lines, run, mode, onOpen, onBack }: Props) {
  const [now, setNow] = useState(Date.now());
  const [picked, setPicked] = useState<Pick | null>(null);
  const running = NODE_IDS.some((id) => run.nodes[id].status === "running");
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setNow(Date.now()), 100);
    return () => clearInterval(t);
  }, [running]);

  const extract = run.nodes.extract.summary;
  const speakers = new Set(lines.map((l) => l.speaker)).size;
  const elapsed = run.draft ? run.totalMs : now - run.startedAt;

  // The detail panel follows the workflow until the user clicks a step.
  const live = NODE_IDS.find((id) => run.nodes[id].status === "running");
  const lastActive = [...NODE_IDS].reverse().find((id) => run.nodes[id].status !== "pending");
  const current: Pick = picked ?? live ?? lastActive ?? "input";
  const cur = current === "input" ? null : run.nodes[current];
  const meta = current === "input" ? null : META[current];
  const curMs = cur ? (cur.status === "running" && cur.startedAt ? now - cur.startedAt : cur.ms) : undefined;

  const steps: { id: Pick; title: string; kind: string; state: NodeState; line: string }[] = [
    {
      id: "input",
      title: "Transcript",
      kind: "Input",
      state: { status: "done" },
      line: `${lines.length} lines, ${speakers} speaker type(s)`,
    },
    ...NODE_IDS.map((id) => ({
      id: id as Pick,
      title: META[id].title,
      kind: KIND_LABEL[META[id].kind],
      state: run.nodes[id],
      line: run.nodes[id].summary?.headline ?? "",
    })),
  ];

  return (
    <div className="page">
      <div className="row between">
        <div>
          <h2>Understand: the model proposes, code checks</h2>
          <div className="sub">
            {run.label} · {run.draft ? "Draft ready for the doctor." : run.error ? "The workflow stopped." : "Working…"}
          </div>
        </div>
        <span className={`chip ${mode === "live" ? "ok" : "unclear"}`}>{mode === "live" ? "AI connected" : "Demo mode · sample result"}</span>
      </div>

      <div className="pipeline">
        <div className="scroller">
          <div className="flow3">
            {steps.map((st, i) => {
              const n = st.state;
              const ms = n.status === "running" && n.startedAt ? now - n.startedAt : n.ms;
              return (
                <Fragment key={st.id}>
                  {i > 0 && (
                    <div
                      className={`conn ${n.status === "running" ? "live" : n.status === "pending" ? "off" : ""}`}
                      style={{ gridColumn: 2 * i, gridRow: 1 }}
                    />
                  )}
                  <button
                    className={`step ${n.status} ${current === st.id ? "sel" : ""}`}
                    style={{ gridColumn: 2 * i + 1, gridRow: 1 }}
                    onClick={() => setPicked(st.id)}
                  >
                    <span className="num">
                      {n.status === "done" ? "✓" : n.status === "waiting" ? "⏸" : n.status === "failed" ? "!" : n.status === "running" ? <i className="spin" /> : i}
                    </span>
                    <b>{st.title}</b>
                    <span className={`tag ${st.kind === "AI model" ? "model" : st.kind === "Plain code" ? "code" : st.kind === "Human" ? "human" : ""}`}>{st.kind}</span>
                    <span className="sline">
                      {n.status === "pending" ? "Waiting" : n.status === "running" ? `Running · ${msFmt(ms)}` : st.line}
                    </span>
                    {ms !== undefined && n.status === "done" && st.id !== "input" && <span className="stime">{msFmt(ms)}</span>}
                  </button>
                </Fragment>
              );
            })}
            <div className="dropcell" style={{ gridColumn: 13, gridRow: 2 }}>
              <div className={`drop ${run.nodes.doctor_approval_gate.status === "waiting" ? "on" : ""}`} />
            </div>
            <div className={`decision ${run.nodes.doctor_approval_gate.status === "waiting" ? "on" : ""}`} style={{ gridColumn: "1 / -1", gridRow: 3 }}>
              <div className="row gap10">
                <b>Then the doctor decides</b>
                {run.draft && (
                  <button className="btn cta gate" onClick={onOpen}>
                    Review &amp; decide →
                  </button>
                )}
              </div>
              <div className="outcomes">
                <div className="oc ok">
                  <b>Approve</b>
                  <span>Final prescription, PDF, audit entry</span>
                </div>
                <div className="oc loop">
                  <b>Return for edits ↺</b>
                  <span>Doctor edits, evidence is re-checked, and it returns to review as a new version</span>
                </div>
                <div className="oc bad">
                  <b>Reject</b>
                  <span>Draft closed with the doctor's comment</span>
                </div>
              </div>
            </div>
          </div>
        </div>
        <div className="auditbar">
          <i /> Audit trail: every step above and every decision is recorded with who did it, when, and which version.
        </div>
      </div>

      <div className="stats">
        <Stat value={extract?.fields ? String(extract.fields.filled) : "–"} label="fields filled from the transcript" />
        <Stat value={extract?.fields ? String(extract.fields.flagged) : "–"} label="flagged: not stated or to check" tone="attn" />
        <Stat value={extract ? String(extract.dropped ?? 0) : "–"} label="unsupported values dropped by post-check" />
        <Stat value={extract?.cost_usd != null ? `$${extract.cost_usd.toFixed(4)}` : mode === "offline" && extract ? "$0" : "–"} label="model cost" />
        <Stat value={msFmt(elapsed) || "–"} label={run.draft ? "end to end" : "elapsed"} />
      </div>

      <div className="grid2">
        <div className="card">
          {current === "input" || !meta || !cur ? (
            <>
              <b>Transcript</b>
              <div className="sub small">Where everything starts.</div>
              <p className="detail">
                {lines.length} lines from {speakers} speaker type(s). Each line has a stable ID (u01, u02…), and every
                value on the prescription must cite at least one of them.
              </p>
            </>
          ) : (
            <>
              <div className="row between">
                <b>
                  {meta.title} <span className="muted">· {meta.agent}</span>
                </b>
                <span className={`tag ${meta.kind}`}>{KIND_LABEL[meta.kind]}</span>
              </div>
              <p className="detail">{meta.desc}</p>
              {cur.status === "pending" && <div className="muted">Not started yet.</div>}
              {cur.status === "running" && <div className="muted">Running for {msFmt(curMs)}…</div>}
              {cur.summary && (
                <div className="detail">
                  <b>{cur.summary.headline}</b>
                  {curMs !== undefined && cur.status !== "waiting" && <span className="muted"> · {msFmt(curMs)}</span>}
                </div>
              )}
              {current === "extract" && cur.summary?.substeps && (
                <div style={{ marginTop: 8 }}>
                  {cur.summary.substeps.map((st) => (
                    <div key={st.name} className="substep">
                      <span className="tick sm">✓</span>
                      <div>
                        <b>{st.name}</b>
                        <div className="muted">{st.detail}</div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
        <div className="card">
          <b>How to read this</b>
          <ul className="legend">
            <li>
              <span className="tag model">AI model</span> proposes. It can be wrong.
            </li>
            <li>
              <span className="tag code">Plain code</span> checks and fetches. Same input, same output.
            </li>
            <li>
              <span className="tag human">Human</span> decides. Nothing is final without the doctor.
            </li>
          </ul>
          {run.error && <div className="warn">{run.error}</div>}
          <div className="row end gap10">
            <button className="btn sec" onClick={onBack}>
              {run.error ? "Back to capture" : "Cancel"}
            </button>
            <button className="btn cta" disabled={!run.draft} onClick={onOpen}>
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
