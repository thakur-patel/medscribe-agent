import type { Field, RepairRecord, RepairReport } from "../types";

/**
 * Repairs that are still in the draft: applied, and never reverted for the same path.
 * A rejected or reverted proposal leaves no trace on the field itself.
 */
export function appliedRepairs(report: RepairReport | undefined): Map<string, RepairRecord> {
  const out = new Map<string, RepairRecord>();
  if (!report) return out;
  const reverted = new Set(report.records.filter((r) => r.status === "reverted").map((r) => r.path));
  for (const r of report.records) if (r.status === "applied" && !reverted.has(r.path)) out.set(r.path, r);
  return out;
}

/** True when the field still holds exactly what the repair agent put there. A doctor edit clears it. */
export function stillRepaired(record: RepairRecord | undefined, field: Field): record is RepairRecord {
  return !!record && field.value !== null && String(field.value) === record.value;
}
