import { msFmt } from "../rx";
import type { DraftListItem } from "../types";

const LABEL: Record<string, [string, string]> = {
  pending_review: ["Pending review", "unclear"],
  approved: ["Approved", "ok"],
  rejected: ["Rejected", "missing"],
  returned_for_edits: ["Returned for edits", "unclear"],
};

interface Props {
  items: DraftListItem[];
  onOpen: (id: string) => void;
  onNew: () => void;
}

export default function Consultations({ items, onOpen, onNew }: Props) {
  return (
    <div className="page">
      <div className="row between">
        <div>
          <h2>Consultations</h2>
          <div className="sub">Drafts from this session. They are kept in memory and reset when the server restarts.</div>
        </div>
        <button className="btn" onClick={onNew}>
          + New consultation
        </button>
      </div>
      <div className="card">
        {items.length === 0 ? (
          <div className="empty">No consultations yet. Start one to see the full workflow.</div>
        ) : (
          <table className="tbl">
            <thead>
              <tr>
                <th>Patient</th>
                <th>Consultation</th>
                <th>Time</th>
                <th>Drafted in</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {items.map((d) => (
                <tr key={d.id} onClick={() => onOpen(d.id)} className="click">
                  <td>
                    <b>{d.patient}</b>
                  </td>
                  <td>{d.label}</td>
                  <td>{d.created}</td>
                  <td>{msFmt(d.total_ms)}</td>
                  <td>
                    <span className={`chip ${LABEL[d.status][1]}`}>{LABEL[d.status][0]}</span> <span className="ev">v{d.version}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
