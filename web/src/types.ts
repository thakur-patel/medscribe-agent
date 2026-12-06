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
  /** Present when the repair agent ran on this draft. */
  repair_report?: RepairReport;
  /** Present when the guardrails were on for this draft. */
  guardrail_report?: GuardrailReport;
}
export type DraftStatus = "pending_review" | "approved" | "rejected" | "returned_for_edits";
export interface Draft {
  id: string;
  version: number;
  status: DraftStatus;
  content_hash: string;
  approved_by: string | null;
  data: { transcript: { lines: Line[] }; review_package: ReviewPackage; tool_events?: ToolEvent[] };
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
export interface RepairRecord {
  path: string;
  attempt: number;
  status: "applied" | "rejected" | "not_stated" | "reverted";
  reason: string;
  value: string | null;
  evidence: string[];
}
export interface RepairReport {
  attempts_used: number;
  records: RepairRecord[];
  applied: number;
  calls: number;
  cost_usd: number;
  latency_s: number;
}
export interface GuardrailFlag {
  line_id: string;
  speaker: string;
  rule: string;
  excerpt: string;
}
export interface GuardrailReport {
  /** False in the stream summary when the guardrails are switched off. */
  enabled?: boolean;
  injection_flagged: boolean;
  flags: GuardrailFlag[];
  masked_tokens?: number;
  output_actions?: Record<string, unknown>[];
}
export interface DemoConfig {
  mode: "live" | "offline";
  agentic?: { repair_loop: boolean; guardrails: boolean };
  /** Demo mode only: the conversations that have a scripted result. */
  scenarios?: { id: string; title: string; fingerprint: string }[];
  model: string;
  audio_upload: boolean;
  audio_model: string | null;
  default_patient_id: string;
  doctor: string;
}

/** Nodes the app knows about. The stream may send others; they render as generic boxes. */
export type NodeId =
  | "extract"
  | "get_patient_history"
  | "find_medications"
  | "validate_rules"
  | "repair"
  | "assemble_review_package"
  | "doctor_approval_gate";
export type NodeStatus = "pending" | "running" | "done" | "failed" | "waiting" | "skipped";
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
  /** extract: what the guardrails did. */
  guardrails?: GuardrailReport;
  /** repair, when skipped: why the branch was not taken. */
  reason?: string;
  /** repair, when it ran. */
  attempts_used?: number;
  applied?: number;
  rejected?: number;
  reverted?: number;
  not_stated?: number;
  calls?: number;
  latency_s?: number;
  records?: RepairRecord[];
}
export interface GraphEdge {
  from: string;
  to: string;
  conditional?: boolean;
  /** The key the graph routes on, for example "repair" or "finish". */
  condition?: string;
}
export interface ScenarioInfo {
  id: string;
  title: string;
  /** False when demo mode had no scripted result for this conversation and used the fever sample. */
  matched: boolean;
}
export interface ToolEvent {
  node: string;
  agent: string;
  tool: string;
  outcome: string;
  latency_s: number | null;
  scrubbed: number;
  input_hash?: string;
}
export type StreamEvent =
  | {
      type: "start";
      draft_id: string;
      nodes: string[];
      edges?: GraphEdge[];
      agentic?: { repair_loop: boolean; guardrails: boolean };
      scenario?: ScenarioInfo | null;
    }
  | { type: "node"; node: string; status: NodeStatus; iteration?: number; ms?: number; summary?: NodeSummary }
  | ({ type: "tool" } & ToolEvent)
  | { type: "draft"; draft: Draft; total_ms: number }
  | { type: "error"; errors: string[] };
