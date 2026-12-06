import { useEffect, useState } from "react";
import { KindIcon, STATUS_TEXT, StatusIcon } from "../components/icons";
import { MED_ATTRS, SECTIONS, msFmt } from "../rx";
import type { GuardrailReport, Line, RepairRecord } from "../types";
import { KIND_LABEL, specFor } from "./manifest";
import { type NodeRun, type Trace, finished } from "./useRunTrace";
import type { ToolEvent } from "../types";

/** A clock that ticks while something is running, so elapsed times stay live. */
export function useNow(active: boolean) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => setNow(Date.now()), 100);
    return () => clearInterval(t);
  }, [active]);
  return now;
}

export const runMs = (r: NodeRun | undefined, now: number) =>
  r ? (r.status === "running" && r.startedAt ? now - r.startedAt : r.ms) : undefined;

/** "medications[0].dose" -> "Medication 1 · dose" */
export function pathName(path: string): string {
  const med = path.match(/^medications\[(\d+)\]\.(\w+)$/);
  if (med) {
    const attr = MED_ATTRS.find(([k]) => k === med[2]);
    return `Medication ${Number(med[1]) + 1} · ${attr ? attr[1] : med[2]}`;
  }
  const key = path.replace(/\[\d+\]$/, "");
  return SECTIONS.find((s) => s.key === key)?.label ?? path;
}

const STATUS_CLASS: Record<RepairRecord["status"], string> = {
  applied: "ok",
  rejected: "missing",
  reverted: "missing",
  not_stated: "neutral",
};
const STATUS_WORD: Record<RepairRecord["status"], string> = {
  applied: "applied",
  rejected: "rejected",
  reverted: "reverted",
  not_stated: "not stated",
};

export function EvidenceLines({ ids, lines }: { ids: string[]; lines: Line[] }) {
  const by = new Map(lines.map((l) => [l.id, l]));
  return (
    <>
      {ids.map((id) => (
        <div key={id} className="evline">
          <span className="ev">
            {id}
            {by.get(id) ? ` · ${by.get(id)!.speaker}` : ""}
          </span>{" "}
          {by.get(id)?.text ?? ""}
        </div>
      ))}
    </>
  );
}

/** Every proposal the repair agent made, and what code did with it. */
export function RepairRecords({ records, lines }: { records: RepairRecord[]; lines: Line[] }) {
  if (records.length === 0) return <div className="muted">No proposals were made.</div>;
  return (
    <table className="rtable">
      <thead>
        <tr>
          <th>Field</th>
          <th>Pass</th>
          <th>Result</th>
          <th>Value and why</th>
        </tr>
      </thead>
      <tbody>
        {records.map((r, i) => (
          <tr key={i}>
            <td>{pathName(r.path)}</td>
            <td>{r.attempt}</td>
            <td>
              <span className={`chip ${STATUS_CLASS[r.status]}`}>{STATUS_WORD[r.status]}</span>
            </td>
            <td>
              {r.value && <b>{r.value}</b>}
              {r.reason && <div className="muted">{r.reason}</div>}
              {r.status === "not_stated" && <div className="muted">No doctor line states it.</div>}
              {r.evidence.length > 0 && <EvidenceLines ids={r.evidence} lines={lines} />}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function ToolCalls({ tools }: { tools: (ToolEvent & { at?: number })[] }) {
  if (tools.length === 0) return <div className="muted">No tool calls in this step.</div>;
  return (
    <table className="rtable">
      <thead>
        <tr>
          <th>Agent</th>
          <th>Tool</th>
          <th>Outcome</th>
          <th>Time</th>
          <th>Scrubbed</th>
        </tr>
      </thead>
      <tbody>
        {tools.map((t, i) => {
          const denied = t.outcome !== "allowed";
          return (
            <tr key={i} className={denied ? "denied" : ""}>
              <td>{t.agent}</td>
              <td>{t.tool}</td>
              <td>
                <span className={`chip ${denied ? "needs_doctor_check" : "ok"}`}>{denied ? t.outcome : "allowed"}</span>
              </td>
              <td>{t.latency_s != null ? `${Math.round(t.latency_s * 1000)} ms` : "–"}</td>
              <td>{t.scrubbed}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

export function GuardrailBlock({ report }: { report: GuardrailReport | undefined }) {
  if (!report || report.enabled === false) {
    return <div className="muted">No guardrail report. They were switched off, or this draft does not store one.</div>;
  }
  const drops = report.output_actions?.length ?? 0;
  const masked = report.masked_tokens ?? 0;
  return (
    <div>
      <div>
        {report.flags.length === 0 ? "No input flags." : `${report.flags.length} line(s) flagged on input.`} {masked}{" "}
        value(s) masked as personal data. {drops} output action(s).
      </div>
      {report.flags.map((f, i) => (
        <div key={i} className="finding warn">
          <b>
            {f.line_id} · {f.speaker}
          </b>{" "}
          <span className="chip unclear">{f.rule}</span>
          <div>{f.excerpt}</div>
        </div>
      ))}
      {report.output_actions?.map((a, i) => (
        <div key={i} className="finding warn">
          {JSON.stringify(a)}
        </div>
      ))}
    </div>
  );
}

interface DetailProps {
  trace: Trace;
  id: string;
  lines: Line[];
  /** The Agent view shows the long lists. The Pipeline page links to them instead. */
  full?: boolean;
  onSeeDetails?: () => void;
}

/** What one step is, who acts in it, and its real data. Shared by the Pipeline page and the Agent view. */
export function StepDetail({ trace, id, lines, full, onSeeDetails }: DetailProps) {
  const spec = specFor(id);
  const runs = trace.runs[id] ?? [];
  const live = runs.some((r) => r.status === "running");
  const now = useNow(live);
  const tools = trace.tools.filter((t) => t.node === id);
  const last = runs[runs.length - 1];
  const summary = last?.summary;
  const repairRecords = runs.flatMap((r) => r.summary?.records ?? []);
  const hasLong = repairRecords.length > 0 || tools.length > 0 || summary?.guardrails !== undefined;
  return (
    <div className="stepdetail">
      <div className="row between">
        <b>
          {spec.title} <span className="muted">· {spec.actor}</span>
        </b>
        <span className={`tag ${spec.kind}`}>
          <KindIcon kind={spec.kind} size={11} /> {KIND_LABEL[spec.kind]}
        </span>
      </div>
      <p className="detail">{spec.description}</p>
      {!trace.live && last === undefined && <div className="muted">No data for this step.</div>}
      {runs.length === 0 && trace.live && <div className="muted">Not started yet.</div>}
      {runs.map((r) => (
        <div key={r.iteration} className="passrow">
          <span className={`sicon ${r.status}`}>
            <StatusIcon status={r.status} />
          </span>
          <div>
            <b>
              {runs.length > 1 ? `Pass ${r.iteration}: ` : ""}
              {STATUS_TEXT[r.status]}
            </b>
            {runMs(r, now) !== undefined && r.status !== "waiting" && r.status !== "skipped" && (
              <span className="muted"> · {msFmt(runMs(r, now))}</span>
            )}
            {r.summary?.headline && <div>{r.summary.headline}</div>}
            {r.status === "skipped" && r.summary?.reason && <div className="muted">Reason: {r.summary.reason}</div>}
          </div>
        </div>
      ))}
      {summary?.substeps && (
        <div style={{ marginTop: 8 }}>
          {summary.substeps.map((st) => (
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
      <div className="io">
        <div>
          <span className="muted">Reads</span> {spec.reads.length ? spec.reads.join(", ") : "–"}
        </div>
        <div>
          <span className="muted">Writes</span> {spec.writes.length ? spec.writes.join(", ") : "–"}
        </div>
      </div>
      {full && summary?.guardrails !== undefined && (
        <>
          <h5>Guardrails</h5>
          <GuardrailBlock report={summary.guardrails} />
        </>
      )}
      {full && repairRecords.length > 0 && (
        <>
          <h5>What the repair agent tried</h5>
          <RepairRecords records={repairRecords} lines={lines} />
          {summary?.calls !== undefined && (
            <div className="muted">
              {summary.calls} model call(s), {summary.attempts_used} round(s)
              {summary.cost_usd != null ? `, $${summary.cost_usd.toFixed(4)}` : ""}.
            </div>
          )}
        </>
      )}
      {full && tools.length > 0 && (
        <>
          <h5>Tool calls</h5>
          <ToolCalls tools={tools} />
        </>
      )}
      {!full && hasLong && onSeeDetails && (
        <button className="link" onClick={onSeeDetails}>
          See details
        </button>
      )}
      {!trace.live && finished(trace) && <div className="note">Live trace is not available for this draft.</div>}
    </div>
  );
}
