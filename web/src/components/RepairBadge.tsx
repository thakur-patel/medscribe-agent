import "../agents/agents.css";
import { stillRepaired } from "../agents/repair";
import type { Field, Line, RepairRecord } from "../types";

interface Props {
  record: RepairRecord | undefined;
  field: Field;
  lines: Line[];
}

/** Marks a field the repair agent filled, with the doctor line that supports it. */
export default function RepairBadge({ record, field, lines }: Props) {
  if (!stillRepaired(record, field)) return null;
  const by = new Map(lines.map((l) => [l.id, l]));
  return (
    <details className="repairbadge" onClick={(e) => e.stopPropagation()}>
      <summary>Filled by repair agent</summary>
      <div className="repairwhy">
        {record.evidence.map((id) => (
          <div key={id}>
            <span className="ev">
              {id} · {by.get(id)?.speaker ?? "line"}
            </span>{" "}
            {by.get(id)?.text}
          </div>
        ))}
        {field.quote && <div>Quoted: “{field.quote}”</div>}
        <div className="muted">Proposed by a model, accepted by code. You still decide.</div>
      </div>
    </details>
  );
}
