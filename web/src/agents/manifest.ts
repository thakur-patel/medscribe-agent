import type { NodeId } from "../types";

/** Who acts in a step. Shown as a tag everywhere. */
export type Kind = "model" | "bounded_agent" | "code" | "human";

export const KIND_LABEL: Record<Kind, string> = {
  model: "AI model",
  bounded_agent: "Bounded agent",
  code: "Plain code",
  human: "Human",
};

/** One sentence per kind, used in the legend. */
export const KIND_HELP: Record<Kind, string> = {
  model: "proposes. It can be wrong.",
  bounded_agent:
    "may propose a fix to a closed list of fields. Code accepts it only if it cites a doctor line, quotes it, and passes the checks.",
  code: "checks and fetches. Same input, same output.",
  human: "decides. Nothing is final without the doctor.",
};

export interface ManifestEdge {
  /** Id of the next step, or "end". */
  to: string;
  /** Plain-words condition shown on the arrow. */
  condition?: string;
  /** True when the arrow goes back to an earlier step. */
  loopBack?: boolean;
}

export interface AgentSpec {
  /** The graph node id, exactly as the stream sends it. */
  id: string;
  title: string;
  /** Short name of the thing that does the work. */
  actor: string;
  kind: Kind;
  /** One plain sentence. */
  description: string;
  reads: readonly string[];
  writes: readonly string[];
  edges: readonly ManifestEdge[];
  /** Optional placement hints for the Developer view. Normally left out: placement comes from the graph. */
  layout?: { layer?: number; lane?: number };
  /** For the later Clinic view: which person in the back office stands for this step. Unused for now. */
  role?: string;
}

/**
 * The one description of the workflow. The graph shape comes from the stream (start.nodes and
 * start.edges). This file adds the plain-language parts. To show a new backend step, add one
 * entry here. A step that is not listed still renders, as a generic box.
 */
export const MANIFEST = [
  {
    id: "extract",
    title: "Extract and ground",
    actor: "C1 pipeline",
    kind: "model",
    description:
      "The model proposes every field. Code then requires each value to cite transcript lines, or drops it.",
    reads: ["transcript"],
    writes: ["draft prescription", "evidence report", "guardrail report"],
    edges: [
      { to: "get_patient_history", condition: "extraction worked" },
      { to: "end", condition: "extraction failed: stop, no draft" },
    ],
  },
  {
    id: "get_patient_history",
    title: "Patient history",
    actor: "Patient-records tool",
    kind: "code",
    description: "Looks up prior records as context for the doctor. Never merged into the prescription.",
    reads: ["patient ID"],
    writes: ["patient record (context only)"],
    edges: [{ to: "find_medications" }],
  },
  {
    id: "find_medications",
    title: "Formulary check",
    actor: "Formulary search",
    kind: "code",
    description: "Finds formulary candidates for each prescribed medicine. Never substitutes one.",
    reads: ["medication names"],
    writes: ["formulary candidates"],
    edges: [{ to: "validate_rules" }],
  },
  {
    id: "validate_rules",
    title: "Safety rules",
    actor: "Deterministic rules",
    kind: "code",
    description: "Plain-code checks on numbers, medication details and evidence. No model involved.",
    reads: ["draft prescription", "transcript"],
    writes: ["rule findings"],
    edges: [
      { to: "repair", condition: "a medication detail is missing and a doctor line hints at it" },
      { to: "assemble_review_package", condition: "nothing to repair, or repair already ran" },
    ],
  },
  {
    id: "repair",
    title: "Repair",
    actor: "Repair agent",
    kind: "bounded_agent",
    description:
      "May fill a missing medication detail (strength, dose, frequency, duration, route) from a nearby doctor line. Code checks every proposal and reverts any that fails.",
    reads: ["one medication", "its nearby transcript lines"],
    writes: ["repaired fields with evidence", "repair report"],
    edges: [{ to: "validate_rules", condition: "check the repaired draft again", loopBack: true }],
  },
  {
    id: "assemble_review_package",
    title: "Review package",
    actor: "Assembly agent",
    kind: "code",
    description: "Bundles the draft, raw model output, checks and context for the doctor.",
    reads: ["draft", "findings", "reports"],
    writes: ["review package"],
    edges: [{ to: "doctor_approval_gate" }],
  },
  {
    id: "doctor_approval_gate",
    title: "Doctor approval",
    actor: "Human in the loop",
    kind: "human",
    description: "The workflow pauses here. No agent can approve a prescription.",
    reads: ["review package"],
    writes: ["the doctor's decision"],
    edges: [{ to: "end", condition: "the doctor approves, rejects or returns it" }],
  },
] as const satisfies readonly AgentSpec[];

// Compile-time check: every NodeId the app knows has a manifest entry. If you add a NodeId in
// types.ts and forget the entry here, `npm run build` fails on the next line.
type Listed = (typeof MANIFEST)[number]["id"];
const _everyNodeIsListed: NodeId extends Listed ? true : never = true;
void _everyNodeIsListed;

const specs: readonly AgentSpec[] = MANIFEST;
export const DEFAULT_ORDER: string[] = specs.map((m) => m.id);

const byId = new Map(specs.map((m) => [m.id, m]));

const titleCase = (id: string) => id.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

/** The spec for a node. An unknown id gets a generic one, so a new backend step never breaks the UI. */
export function specFor(id: string): AgentSpec {
  return (
    byId.get(id) ?? {
      id,
      title: titleCase(id),
      actor: "Workflow step",
      kind: "code",
      description: "A workflow step this app has no description for yet. The data shown comes straight from the server.",
      reads: [],
      writes: [],
      edges: [],
    }
  );
}

export const isKnown = (id: string) => byId.has(id);

/** Plain-words condition for an arrow, from the manifest. */
export function conditionFor(from: string, to: string): string | undefined {
  return byId.get(from)?.edges.find((e) => e.to === to)?.condition;
}
