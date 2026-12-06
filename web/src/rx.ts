import type { Field, Finding, Line, Prescription } from "./types";

export type ListKey =
  | "chief_complaints"
  | "associated_symptoms"
  | "allergies"
  | "past_medical_history"
  | "family_history"
  | "personal_history"
  | "medication_history"
  | "examination_findings"
  | "diagnosis"
  | "investigations"
  | "advice";
export type ScalarKey = "history_of_present_illness" | "duration" | "follow_up";

export interface Section {
  key: ListKey | ScalarKey;
  label: string;
  kind: "list" | "scalar";
  /** Shown even when empty, because a gap here matters to the doctor. */
  important?: boolean;
}

// Order follows the sample prescription PDF.
export const SECTIONS: Section[] = [
  { key: "chief_complaints", label: "Chief complaints", kind: "list" },
  { key: "history_of_present_illness", label: "History of presenting illness", kind: "scalar" },
  { key: "duration", label: "Duration", kind: "scalar" },
  { key: "associated_symptoms", label: "Associated symptoms", kind: "list" },
  { key: "allergies", label: "Allergies", kind: "list", important: true },
  { key: "past_medical_history", label: "Past medical history", kind: "list", important: true },
  { key: "family_history", label: "Family history", kind: "list" },
  { key: "personal_history", label: "Personal history", kind: "list" },
  { key: "medication_history", label: "Medication history", kind: "list" },
  { key: "examination_findings", label: "Examination", kind: "list" },
  { key: "diagnosis", label: "Diagnosis", kind: "list", important: true },
  { key: "investigations", label: "Investigations", kind: "list" },
  { key: "advice", label: "Advice", kind: "list" },
  { key: "follow_up", label: "Follow-up", kind: "scalar" },
];

export const MED_ATTRS = [
  ["medicine_name", "Medicine"],
  ["strength", "Strength"],
  ["dose", "Dose"],
  ["frequency", "Frequency"],
  ["duration", "Duration"],
  ["route", "Route"],
  ["instructions", "Instructions"],
] as const;

export const FLAG_LABEL: Record<string, string> = {
  missing: "Not stated",
  unclear: "Unclear",
  needs_doctor_check: "Doctor to check",
};

export interface PathField {
  path: string;
  field: Field;
}

/** Every leaf with its path, e.g. "medications[0].dose" (same convention as the backend). */
export function allFields(rx: Prescription): PathField[] {
  const out: PathField[] = [];
  (["name", "age", "gender"] as const).forEach((k) =>
    out.push({ path: `patient_details.${k}`, field: rx.patient_details[k] }),
  );
  for (const s of SECTIONS) {
    if (s.kind === "scalar") out.push({ path: s.key, field: rx[s.key as ScalarKey] });
    else rx[s.key as ListKey].forEach((f, i) => out.push({ path: `${s.key}[${i}]`, field: f }));
  }
  rx.medications.forEach((m, i) =>
    MED_ATTRS.forEach(([k]) => out.push({ path: `medications[${i}].${k}`, field: m[k] })),
  );
  return out;
}

export const flaggedFields = (rx: Prescription) => allFields(rx).filter((p) => p.field.flag);

export function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

/** Set a value typed by the doctor. It carries no transcript evidence and is marked source "doctor". */
export function setValueAt(rx: Prescription, path: string, value: string | null): Prescription {
  const next = clone(rx);
  const field = allFields(next).find((p) => p.path === path)?.field;
  if (!field) return next;
  const text = value === null ? "" : value.trim() === "" ? "" : value;
  field.evidence = [];
  field.quote = null;
  if (text === "") {
    field.value = null;
    field.source = "ai";
    field.flag = "needs_doctor_check";
  } else {
    field.value = path.endsWith(".age") && /^\d+$/.test(text.trim()) ? Number(text) : text;
    field.source = "doctor";
    field.flag = null;
  }
  return next;
}

/** Put a copy of `field` back at `path` (used to revert one edit). */
export function replaceFieldAt(rx: Prescription, path: string, field: Field): Prescription {
  const next = clone(rx);
  const target = allFields(next).find((p) => p.path === path)?.field;
  if (target) Object.assign(target, clone(field));
  return next;
}

/** Append a doctor-entered item to a list section such as allergies. */
export function addListItem(rx: Prescription, key: ListKey, value: string): Prescription {
  const next = clone(rx);
  next[key].push({ value, evidence: [], quote: null, flag: null, source: "doctor" });
  return next;
}

/** Remove a list item by path, e.g. "allergies[1]". */
export function removeListItem(rx: Prescription, path: string): Prescription {
  const m = path.match(/^(\w+)\[(\d+)\]$/);
  if (!m) return rx;
  const next = clone(rx);
  (next[m[1] as ListKey] as Field[]).splice(Number(m[2]), 1);
  return next;
}

export const isEmpty = (f: Field) => f.value === null || f.value === "";

export const display = (f: Field) => (isEmpty(f) ? null : String(f.value));

/** Rule findings that need attention vs. ones that passed (the API returns both). */
export function splitFindings(findings: Finding[]) {
  const seen = new Set<string>();
  const attention: Finding[] = [];
  let passed = 0;
  for (const f of findings) {
    const key = `${f.field ?? f.path}|${f.status}|${f.reason}`;
    if (seen.has(key)) continue;
    seen.add(key);
    if (f.status === "supported") passed += 1;
    else attention.push(f);
  }
  return { attention, passed };
}

export function lineText(lines: Line[], id: string) {
  return lines.find((l) => l.id === id)?.text ?? "";
}

export function msFmt(ms?: number) {
  if (ms === undefined) return "";
  return ms < 950 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function nextLineId(lines: Line[]) {
  const max = lines.reduce((m, l) => Math.max(m, Number(l.id.replace(/\D/g, "")) || 0), 0);
  return `u${String(max + 1).padStart(2, "0")}`;
}

/** Key list sections the doctor was never told about. An empty list cannot carry a flag. */
export const emptyImportant = (rx: Prescription): Section[] =>
  SECTIONS.filter((s) => s.important && s.kind === "list" && rx[s.key as ListKey].length === 0);
