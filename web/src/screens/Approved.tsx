import { useEffect, useState } from "react";
import { api } from "../api";
import { MED_ATTRS, SECTIONS, display, isEmpty } from "../rx";
import type { ListKey, ScalarKey } from "../rx";
import type { AuditEvent, Draft, Field } from "../types";

interface Props {
  draft: Draft;
  onNew: () => void;
  onList: () => void;
}

/** Final, read-only prescription styled like the sample PDF, plus the audit trail. */
export default function Approved({ draft, onNew, onList }: Props) {
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [pdfNote, setPdfNote] = useState<string | null>(null);
  const rx = draft.data.review_package.prescription;
  const p = rx.patient_details;

  useEffect(() => {
    void api.audit(draft.id).then(setAudit).catch(() => undefined);
  }, [draft.id]);

  const pdf = async () => {
    const res = await fetch(api.pdfUrl(draft.id));
    if (res.ok) {
      window.open(URL.createObjectURL(await res.blob()), "_blank");
      setPdfNote(null);
    } else {
      setPdfNote("PDF export needs Pango on the server. Opening the printable page instead; use Print, then Save as PDF.");
      window.open(api.htmlUrl(draft.id), "_blank");
    }
  };

  const rows = (items: Field[]) => items.filter((f) => !isEmpty(f)).map((f, i) => <div key={i}>{display(f)}</div>);

  return (
    <div className="page wide">
      <div className="row between">
        <div>
          <h2>
            ✓ Approved <span className="chip ok">v{draft.version} · {draft.approved_by}</span>
          </h2>
          <div className="sub">The prescription is final. Every step is in the audit trail.</div>
          <div className="sub small">
            This approval covers exactly this content (fingerprint {draft.content_hash.slice(0, 12)}). Approved drafts are
            locked. Any change would need a new draft and a new approval.
          </div>
        </div>
        <div className="row gap10">
          <button className="btn sec" onClick={onList}>
            All consultations
          </button>
          <button className="btn sec" onClick={onNew}>
            + New consultation
          </button>
        </div>
      </div>
      <div className="grid2">
        <div className="paper">
          <div className="stampok">APPROVED</div>
          <h3>SUNRISE FAMILY CLINIC</h3>
          <div className="cl">24 Lake View Road, Mumbai · demo clinic, synthetic data</div>
          <div className="pstrip2">
            <span>
              <b>Patient:</b> {display(p.name) ?? "-"}
            </span>
            <span>
              <b>Age:</b> {display(p.age) ?? "-"}
            </span>
            <span>
              <b>Sex:</b> {display(p.gender) ?? "-"}
            </span>
            <span>
              <b>Date:</b> {new Date().toLocaleDateString()}
            </span>
            <span>
              <b>Doctor:</b> {draft.approved_by}
            </span>
            <span>
              <b>Draft:</b> {draft.id.slice(0, 8)}
            </span>
          </div>
          {SECTIONS.map((s) => {
            const items =
              s.kind === "scalar" ? [rx[s.key as ScalarKey]] : (rx[s.key as ListKey] as Field[]);
            const shown = rows(items);
            if (shown.length === 0) return null;
            return (
              <div key={s.key}>
                <h5>{s.label}</h5>
                {shown}
              </div>
            );
          })}
          {rx.medications.length > 0 && (
            <>
              <h5>Medication order</h5>
              <table className="meds">
                <thead>
                  <tr>
                    {MED_ATTRS.map(([k, label]) => (
                      <th key={k}>{label}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rx.medications.map((m, i) => (
                    <tr key={i}>
                      {MED_ATTRS.map(([k]) => (
                        <td key={k}>{display(m[k]) ?? "-"}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
          <div className="sig">
            <div>
              {draft.approved_by}
              <br />
              <i>digitally approved</i>
            </div>
            <div className="muted">Synthetic data. Not for clinical use.</div>
          </div>
        </div>
        <div>
          <div className="card">
            <b>Audit trail</b>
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
          </div>
          <div className="card" style={{ marginTop: 12 }}>
            <b>Export</b>
            <div className="row gap10" style={{ marginTop: 10 }}>
              <button className="btn" onClick={() => void pdf()}>
                Download PDF
              </button>
              <a className="btn sec" href={api.htmlUrl(draft.id)} target="_blank" rel="noreferrer">
                Printable page
              </a>
            </div>
            {pdfNote && <div className="note">{pdfNote}</div>}
          </div>
        </div>
      </div>
    </div>
  );
}
