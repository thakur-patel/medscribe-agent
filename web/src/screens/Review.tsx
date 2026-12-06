import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { appliedRepairs } from "../agents/repair";
import { api } from "../api";
import AgentChecks from "../components/AgentChecks";
import ApprovalNotice from "../components/ApprovalNotice";
import ModeChip from "../components/ModeChip";
import RepairBadge from "../components/RepairBadge";
import {
  FLAG_LABEL,
  MED_ATTRS,
  SECTIONS,
  allFields,
  clone,
  display,
  emptyImportant,
  flaggedFields,
  isEmpty,
  setValueAt,
  splitFindings,
} from "../rx";
import type { ListKey, ScalarKey } from "../rx";
import type { AuditEvent, Draft, Field, Prescription } from "../types";

const STATUS_LABEL: Record<string, string> = {
  pending_review: "Draft, awaiting doctor",
  approved: "Approved",
  rejected: "Rejected",
  returned_for_edits: "Returned for edits",
};

export function pathLabel(path: string) {
  const med = path.match(/^medications\[(\d+)\]\.(\w+)$/);
  if (med) {
    const attr = MED_ATTRS.find(([k]) => k === med[2]);
    return `Medication ${Number(med[1]) + 1} · ${attr ? attr[1] : med[2]}`;
  }
  if (path.startsWith("patient_details.")) return `Patient · ${path.split(".")[1]}`;
  const key = path.replace(/\[\d+\]$/, "");
  return SECTIONS.find((s) => s.key === key)?.label ?? key;
}

interface Props {
  draft: Draft;
  setDraft: (d: Draft) => void;
  onApproved: (d: Draft) => void;
  onNew: () => void;
  mode: string;
  onAgents: () => void;
}

type Tab = "checks" | "formulary" | "history" | "audit";

export default function Review({ draft, setDraft, onApproved, onNew, mode, onAgents }: Props) {
  const pkg = draft.data.review_package;
  const lines = draft.data.transcript.lines;
  const [rx, setRx] = useState<Prescription>(pkg.prescription);
  const [editing, setEditing] = useState(false);
  const [hlLines, setHlLines] = useState<Set<string>>(new Set());
  const [hlPaths, setHlPaths] = useState<Set<string>>(new Set());
  const [tab, setTab] = useState<Tab>("checks");
  const [comment, setComment] = useState("");
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const lineRefs = useRef<Record<string, HTMLDivElement | null>>({});

  // Keep the local copy in step with the server whenever the draft changes.
  useEffect(() => {
    setRx(pkg.prescription);
    setEditing(draft.status === "returned_for_edits");
  }, [pkg.prescription, draft.status]);
  useEffect(() => {
    void api.audit(draft.id).then(setAudit).catch(() => undefined);
  }, [draft.id, draft.version]);

  const repairs = useMemo(() => appliedRepairs(pkg.repair_report), [pkg.repair_report]);
  const clearAck = useCallback(() => setAck(false), []);
  const fields = useMemo(() => allFields(rx), [rx]);
  const flagged = useMemo(() => flaggedFields(pkg.prescription), [pkg.prescription]);
  const gaps = useMemo(() => emptyImportant(pkg.prescription), [pkg.prescription]);
  const toCheck = flagged.length + gaps.length;
  const { attention, passed } = useMemo(() => splitFindings(pkg.rule_findings), [pkg.rule_findings]);
  const groundCounts = useMemo(() => {
    const c: Record<string, number> = {};
    pkg.grounding_report.forEach((g) => (c[g.status] = (c[g.status] ?? 0) + 1));
    return c;
  }, [pkg.grounding_report]);

  const pick = (path: string | null, ev: string[]) => {
    setHlPaths(new Set(path ? [path] : []));
    setHlLines(new Set(ev));
    const first = ev[0];
    if (first) lineRefs.current[first]?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  };
  const pickLine = (id: string) => {
    setHlLines(new Set([id]));
    setHlPaths(new Set(fields.filter((p) => p.field.evidence.includes(id)).map((p) => p.path)));
  };

  const act = async (fn: () => Promise<Draft>, then?: (d: Draft) => void) => {
    setBusy(true);
    setError(null);
    try {
      const d = await fn();
      setDraft(d);
      then?.(d);
      setComment("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const readOnly = draft.status === "approved" || draft.status === "rejected";
  const needsAck = toCheck > 0 && !ack;

  const fieldView = (path: string, f: Field) => {
    const on = hlPaths.has(path);
    return (
      <div
        key={path}
        className={`fld ${f.flag ? "f-" + f.flag : ""} ${on ? "hl" : ""}`}
        onClick={() => pick(path, f.evidence)}
      >
        {editing && !isEmpty(f) ? (
          <input
            className="edit"
            value={String(f.value)}
            onClick={(e) => e.stopPropagation()}
            onChange={(e) => setRx((cur) => setValueAt(cur, path, e.target.value))}
          />
        ) : (
          <span>{display(f) ?? <span className="gap">not stated</span>}</span>
        )}{" "}
        {f.flag && <span className={`chip ${f.flag}`}>{FLAG_LABEL[f.flag]}</span>}
        {f.evidence.length > 0 && <span className="ev">{f.evidence.join(", ")}</span>}
        <RepairBadge record={repairs.get(path)} field={f} lines={lines} />
        {on && f.quote && <div className="quote">Heard: “{f.quote}”</div>}
      </div>
    );
  };

  const p = rx.patient_details;
  return (
    <div className="page wide">
      <div className="row between">
        <div>
          <h2>
            Review draft · {display(p.name) ?? "Unnamed patient"}{" "}
            <span className={`chip ${draft.status === "approved" ? "ok" : draft.status === "rejected" ? "missing" : "unclear"}`}>
              {STATUS_LABEL[draft.status]} · v{draft.version}
            </span>{" "}
            <ModeChip mode={mode} />
          </h2>
          <div className="sub">Click any field to see the transcript lines it came from. Red and amber need your attention.</div>
        </div>
        <button className="btn sec" onClick={onNew}>
          + New consultation
        </button>
      </div>

      <ApprovalNotice draft={draft} reviewed={ack} onInvalidated={clearAck} editing={editing} />
      <div className="rev">
        <div className="card">
          <b>Transcript</b>
          <div className="tlist">
            {lines.map((l) => (
              <div
                key={l.id}
                ref={(el) => (lineRefs.current[l.id] = el)}
                className={`tl ${l.speaker} ${hlLines.has(l.id) ? "hl" : ""}`}
                onClick={() => pickLine(l.id)}
              >
                <small>
                  {l.id} · {l.speaker}
                </small>
                {l.text}
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="pstrip">
            {fieldView("patient_details.name", p.name)}
            {fieldView("patient_details.age", p.age)}
            {fieldView("patient_details.gender", p.gender)}
          </div>
          {SECTIONS.map((s) => {
            const items: { path: string; f: Field }[] =
              s.kind === "scalar"
                ? [{ path: s.key, f: rx[s.key as ScalarKey] }]
                : rx[s.key as ListKey].map((f, i) => ({ path: `${s.key}[${i}]`, f }));
            if (items.length === 0 && !s.important) return null;
            const emptyScalar = s.kind === "scalar" && isEmpty(items[0].f) && !items[0].f.flag;
            if (emptyScalar) return null;
            return (
              <div key={s.key}>
                <h5>{s.label}</h5>
                {items.length === 0 ? (
                  <div className="fld f-missing">
                    <span className="gap">nothing stated</span> <span className="chip missing">Ask the patient</span>
                  </div>
                ) : (
                  items.map((i) => fieldView(i.path, i.f))
                )}
              </div>
            );
          })}
          <h5>Medication</h5>
          {rx.medications.length === 0 ? (
            <div className="gap">No medication prescribed.</div>
          ) : (
            rx.medications.map((m, i) => (
              <table key={i} className="meds">
                <thead>
                  <tr>
                    {MED_ATTRS.map(([k, label]) => (
                      <th key={k}>{label}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    {MED_ATTRS.map(([k]) => {
                      const f = m[k];
                      const path = `medications[${i}].${k}`;
                      return (
                        <td
                          key={k}
                          className={`${isEmpty(f) ? "empty" : f.flag === "unclear" ? "unc" : ""} ${hlPaths.has(path) ? "hl" : ""}`}
                          onClick={() => pick(path, f.evidence)}
                        >
                          {editing && !isEmpty(f) ? (
                            <input
                              className="edit"
                              value={String(f.value)}
                              onClick={(e) => e.stopPropagation()}
                              onChange={(e) => setRx((cur) => setValueAt(cur, path, e.target.value))}
                            />
                          ) : (
                            (display(f) ?? "not stated")
                          )}
                          <RepairBadge record={repairs.get(path)} field={f} lines={lines} />
                        </td>
                      );
                    })}
                  </tr>
                </tbody>
              </table>
            ))
          )}
          {editing && (
            <div className="note">
              Edits must stay supported by the transcript. A value with no evidence is rejected on save, by
              design.
            </div>
          )}
        </div>

        <div className="card side">
          <div className="tabs">
            {(["checks", "formulary", "history", "audit"] as Tab[]).map((t) => (
              <span key={t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>
                {t === "checks" ? "Checks" : t === "formulary" ? "Formulary" : t === "history" ? "History" : "Audit"}
              </span>
            ))}
          </div>
          {tab === "checks" && (
            <>
              <div className="finding ok">
                <b>Evidence grounding</b>
                <br />
                {groundCounts.supported ?? 0} supported · {groundCounts.ambiguous ?? 0} ambiguous ·{" "}
                {groundCounts.unsupported ?? 0} unsupported
              </div>
              {flagged.map((f) => (
                <div
                  key={f.path}
                  className={`finding ${f.field.flag === "unclear" ? "warn" : "bad"}`}
                  onClick={() => pick(f.path, f.field.evidence)}
                >
                  <b>{pathLabel(f.path)}</b>
                  <br />
                  {FLAG_LABEL[f.field.flag ?? "missing"]}. Not inferred from the transcript.
                </div>
              ))}
              {gaps.map((g) => (
                <div key={g.key} className="finding bad">
                  <b>{g.label}</b>
                  <br />
                  Nothing stated in the conversation. Ask the patient before signing.
                </div>
              ))}
              {attention
                .filter((a) => !flagged.some((f) => f.path === (a.field ?? a.path)))
                .map((a, i) => (
                  <div key={i} className="finding warn">
                    <b>{a.field ?? a.path}</b>
                    <br />
                    {a.reason ?? a.status}
                  </div>
                ))}
              <div className="finding ok">
                <b>{passed} rule checks passed</b>
                <br />
                Speaker rule, numbers and medication details are checked in plain code.
              </div>
              <AgentChecks pkg={pkg} lines={lines} tools={draft.data.tool_events} onAgents={onAgents} />
            </>
          )}
          {tab === "formulary" && (
            <>
              <div className="sub small">Candidates only. Nothing is ever substituted.</div>
              {pkg.medication_candidates.length === 0 && <div className="muted">No medicines to look up.</div>}
              {pkg.medication_candidates.map((m) => (
                <div key={m.medication_index} className="fi">
                  <b>{m.prescribed_name}</b>
                  {m.candidates.length === 0 && <div className="muted">No match in the formulary.</div>}
                  {m.candidates.map((c) => (
                    <div key={c.source_id}>
                      {c.name} <span className="ev">{c.source_id}</span>
                      {c.match_kind && <span className="chip neutral">{c.match_kind}</span>}
                    </div>
                  ))}
                </div>
              ))}
            </>
          )}
          {tab === "history" && (
            <>
              <div className="sub small">Context for you. Not merged into the prescription.</div>
              {pkg.patient_record ? (
                <div className="fi">
                  <b>{pkg.patient_record.patient_id}</b>
                  {Object.entries(pkg.patient_record.record)
                    .filter(([k]) => !["patient_id", "synthetic"].includes(k))
                    .map(([k, v]) => (
                      <div key={k}>
                        <span className="ev">{k.replace(/_/g, " ")}:</span>{" "}
                        {Array.isArray(v) ? (v.length ? v.join(", ") : "none recorded") : String(v)}
                      </div>
                    ))}
                  <span className="chip neutral">synthetic record</span>
                </div>
              ) : (
                <div className="muted">No record on file for this patient ID.</div>
              )}
            </>
          )}
          {tab === "audit" && (
            <div className="timeline">
              {audit.map((a) => (
                <div key={a.id}>
                  <b>{a.action.replace(/_/g, " ")}</b> <span className="ev">v{a.version}</span>
                  <br />
                  <span className="ev">
                    {new Date(a.created_at).toLocaleTimeString()} · {a.actor}
                  </span>
                  {a.details?.comments && <div className="quote">“{a.details.comments}”</div>}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="actions">
        {error && <span className="errtxt">{error}</span>}
        {!readOnly && toCheck > 0 && !editing && (
          <label className="ack">
            <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} />I have reviewed the{" "}
            {toCheck} flagged item(s)
          </label>
        )}
        <span style={{ flex: 1 }} />
        {draft.status === "rejected" && <span className="muted">This draft was rejected.</span>}
        {!readOnly && (
          <>
            <input
              className="cmt"
              placeholder="Comment (optional)"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
            <button
              className="btn red"
              disabled={busy}
              onClick={() => act(() => api.reject(draft.id, draft.version, comment || undefined))}
            >
              Reject
            </button>
            {editing ? (
              <button
                className="btn"
                disabled={busy}
                onClick={() => act(() => api.edit(draft.id, draft.version, clone(rx)))}
              >
                Save edits
              </button>
            ) : (
              <>
                <button
                  className="btn sec"
                  disabled={busy}
                  onClick={() => act(() => api.returnForEdits(draft.id, draft.version, comment || "Doctor editing"))}
                >
                  Edit
                </button>
                <button
                  className="btn"
                  disabled={busy || needsAck}
                  title={needsAck ? "Tick the review box first" : ""}
                  onClick={() => act(() => api.approve(draft.id, draft.version, draft.content_hash, comment || undefined), onApproved)}
                >
                  Approve &amp; sign
                </button>
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}
