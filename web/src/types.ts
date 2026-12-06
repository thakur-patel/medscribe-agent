export type Speaker = "doctor" | "patient" | "unclear";
export interface Line {
  id: string;
  speaker: Speaker;
  text: string;
}

export type Flag = "missing" | "unclear" | "needs_doctor_check" | null;
export interface Field {
  value: string | number | null;
  evidence: string[];
  quote: string | null;
  flag: Flag;
  /** "doctor" = typed by the doctor, no transcript evidence. Missing means "ai". */
  source?: "ai" | "doctor";
}
export interface Medication {
  medicine_name: Field;
  strength: Field;
  dose: Field;
  frequency: Field;
  duration: Field;
  route: Field;
  instructions: Field;
}
export interface Prescription {
  patient_details: { name: Field; age: Field; gender: Field };
  chief_complaints: Field[];
  history_of_present_illness: Field;
  duration: Field;
  associated_symptoms: Field[];
  past_medical_history: Field[];
  family_history: Field[];
  personal_history: Field[];
  medication_history: Field[];
  allergies: Field[];
  examination_findings: Field[];
  diagnosis: Field[];
  medications: Medication[];
  investigations: Field[];
  advice: Field[];
  follow_up: Field;
}

export interface Finding {
  stage?: string;
  field?: string;
  path?: string;
  value?: unknown;
  status: string;
  reason?: string;
  quote?: string | null;
}
export interface MedicationCandidates {
  medication_index: number;
  prescribed_name: string;
  candidates: { name: string; source_id: string; score?: number; match_kind?: string }[];
}
export interface ReviewPackage {
  draft_id: string;
  status: string;
  version: number;
  prescription: Prescription;
  raw_prescription: Prescription | null;
  patient_record: { patient_id: string; record: Record<string, unknown> } | null;
  medication_candidates: MedicationCandidates[];
  rule_findings: Finding[];
  grounding_report: Finding[];
  validation_report: Finding[];
}
export type DraftStatus = "pending_review" | "approved" | "rejected" | "returned_for_edits";
export interface Draft {
  id: string;
  version: number;
  status: DraftStatus;
  approved_by: string | null;
  data: { transcript: { lines: Line[] }; review_package: ReviewPackage };
}
export interface DraftListItem {
  id: string;
  label: string;
  patient: string;
  created: string;
  status: DraftStatus;
  version: number;
  total_ms: number;
}
export interface AuditEvent {
  id: string;
  actor: string;
  action: string;
  version: number;
  details: { comments?: string | null };
  created_at: string;
}
export interface DemoConfig {
  mode: "live" | "offline";
  model: string;
  audio_upload: boolean;
  audio_model: string | null;
  default_patient_id: string;
  doctor: string;
}

export type NodeId =
  | "extract"
  | "get_patient_history"
  | "find_medications"
  | "validate_rules"
  | "assemble_review_package"
  | "doctor_approval_gate";
export type NodeStatus = "pending" | "running" | "done" | "failed" | "waiting";
export interface NodeSummary {
  headline: string;
  ok?: boolean;
  errors?: string[];
  cost_usd?: number | null;
  model_latency_s?: number;
  input_tokens?: number;
  output_tokens?: number;
  fields?: { total: number; filled: number; flagged: number; gaps?: number };
  dropped?: number;
  substeps?: { name: string; detail: string }[];
}
export interface NodeState {
  status: NodeStatus;
  ms?: number;
  startedAt?: number;
  summary?: NodeSummary;
}
export type StreamEvent =
  | { type: "start"; draft_id: string; nodes: NodeId[] }
  | { type: "node"; node: NodeId; status: NodeStatus; ms?: number; summary?: NodeSummary }
  | { type: "draft"; draft: Draft; total_ms: number }
  | { type: "error"; errors: string[] };
