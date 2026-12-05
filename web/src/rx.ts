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

/** Set a value at a path (used by edit mode). Existing evidence and quote are kept. */
export function setValueAt(rx: Prescription, path: string, value: string | null): Prescription {
  const next = clone(rx);
  const field = allFields(next).find((p) => p.path === path)?.field;
  if (!field) return next;
  field.value = value === "" ? null : value;
  if (field.value === null) {
    field.flag = field.flag ?? "needs_doctor_check";
    field.evidence = [];
    field.quote = null;
  }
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

export const DEMO_TRANSCRIPT: Line[] = [
  { id: "u01", speaker: "doctor", text: "Good morning. Please tell me your name and age." },
  { id: "u02", speaker: "patient", text: "I am Ravi Kumar, 34 years old." },
  {
    id: "u03",
    speaker: "patient",
    text: "I have had fever and body ache for two days. Can you give me azithromycin?",
  },
  {
    id: "u04",
    speaker: "doctor",
    text: "Temperature is 100.4 F. Throat is mildly red. This looks like a viral fever, you do not need an antibiotic.",
  },
  {
    id: "u05",
    speaker: "doctor",
    text: "Take paracetamol 500 mg, one tablet three times a day after food for three days.",
  },
  {
    id: "u06",
    speaker: "doctor",
    text: "Drink plenty of fluids. Come back if the fever lasts beyond three days.",
  },
];

/** Key list sections the doctor was never told about. An empty list cannot carry a flag. */
export const emptyImportant = (rx: Prescription): Section[] =>
  SECTIONS.filter((s) => s.important && s.kind === "list" && rx[s.key as ListKey].length === 0);
