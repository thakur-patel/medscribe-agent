import { useCallback, useReducer } from "react";
import type {
  Draft,
  GraphEdge,
  NodeStatus,
  NodeSummary,
  ScenarioInfo,
  StreamEvent,
  ToolEvent,
} from "../types";
import { DEFAULT_ORDER, MANIFEST } from "./manifest";

/** One pass of one step. validate_rules has two passes when the repair loop runs. */
export interface NodeRun {
  iteration: number;
  status: NodeStatus;
  startedAt?: number;
  ms?: number;
  summary?: NodeSummary;
}

export interface TimedEvent {
  /** Milliseconds since the run started. */
  at: number;
  kind: "start" | "node" | "tool" | "draft" | "error";
  node?: string;
  status?: NodeStatus;
  iteration?: number;
  text: string;
}

export interface Trace {
  label: string;
  startedAt: number;
  /** False for a draft opened from the list: there is no live trace, only the final reports. */
  live: boolean;
  nodeIds: string[];
  edges: GraphEdge[];
  runs: Record<string, NodeRun[]>;
  /** Steps in the order they started, one entry per pass. Used to tell which arrows were taken. */
  sequence: { node: string; iteration: number }[];
  tools: (ToolEvent & { at: number })[];
  events: TimedEvent[];
  scenario: ScenarioInfo | null;
  agentic: { repair_loop: boolean; guardrails: boolean } | null;
  draft: Draft | null;
  error: string | null;
  totalMs: number;
}

/** The edges the manifest alone describes. Used until (or unless) the stream sends its own. */
export function manifestEdges(): GraphEdge[] {
  const edges: GraphEdge[] = [{ from: "start", to: DEFAULT_ORDER[0] }];
  for (const spec of MANIFEST) {
    for (const e of spec.edges) edges.push({ from: spec.id, to: e.to, conditional: spec.edges.length > 1 });
  }
  return edges;
}

export function newTrace(label: string, live = true): Trace {
  return {
    label,
    startedAt: Date.now(),
    live,
    nodeIds: DEFAULT_ORDER,
    edges: manifestEdges(),
    runs: {},
    sequence: [],
    tools: [],
    events: [],
    scenario: null,
    agentic: null,
    draft: null,
    error: null,
    totalMs: 0,
  };
}

export const finished = (t: Trace) => t.draft !== null || t.error !== null;

/** The pass of a step that is running or last ran. */
export const lastRun = (t: Trace, id: string): NodeRun | undefined => {
  const runs = t.runs[id];
  return runs?.[runs.length - 1];
};

/** Overall status of a step across its passes. */
export function statusOf(t: Trace, id: string): NodeStatus {
  return lastRun(t, id)?.status ?? "pending";
}

export function reduceTrace(t: Trace, e: StreamEvent, now = Date.now()): Trace {
  const at = now - t.startedAt;
  switch (e.type) {
    case "start":
      return {
        ...t,
        nodeIds: e.nodes.length ? e.nodes : t.nodeIds,
        edges: e.edges?.length ? e.edges : t.edges,
        scenario: e.scenario ?? null,
        agentic: e.agentic ?? null,
        events: [...t.events, { at, kind: "start", text: "Workflow started" }],
      };
    case "node": {
      const iteration = e.iteration ?? 1;
      const runs = [...(t.runs[e.node] ?? [])];
      const i = runs.findIndex((r) => r.iteration === iteration);
      const prev: NodeRun = i >= 0 ? runs[i] : { iteration, status: "pending" };
      const next: NodeRun = {
        ...prev,
        status: e.status,
        ms: e.ms ?? prev.ms,
        summary: e.summary ?? prev.summary,
        startedAt: e.status === "running" ? now : prev.startedAt,
      };
      if (i >= 0) runs[i] = next;
      else runs.push(next);
      const started = e.status === "running" || (e.status === "waiting" && i < 0);
      return {
        ...t,
        runs: { ...t.runs, [e.node]: runs },
        nodeIds: t.nodeIds.includes(e.node) ? t.nodeIds : [...t.nodeIds, e.node],
        sequence: started ? [...t.sequence, { node: e.node, iteration }] : t.sequence,
        events: [
          ...t.events,
          {
            at,
            kind: "node",
            node: e.node,
            status: e.status,
            iteration,
            text: e.summary?.headline ?? e.status,
          },
        ],
      };
    }
    case "tool": {
      const { type: _type, ...tool } = e;
      return {
        ...t,
        tools: [...t.tools, { ...tool, at }],
        events: [...t.events, { at, kind: "tool", node: e.node, text: `${e.tool}: ${e.outcome}` }],
      };
    }
    case "draft":
      return {
        ...t,
        draft: e.draft,
        totalMs: e.total_ms,
        events: [...t.events, { at, kind: "draft", text: "Draft ready for the doctor" }],
      };
    case "error": {
      const text = e.errors.join("; ");
      return { ...t, error: text, events: [...t.events, { at, kind: "error", text }] };
    }
  }
}

type Action = { type: "begin"; label: string } | { type: "event"; event: StreamEvent } | { type: "clear" } | { type: "set"; trace: Trace };

function reducer(state: Trace | null, a: Action): Trace | null {
  if (a.type === "begin") return newTrace(a.label);
  if (a.type === "clear") return null;
  if (a.type === "set") return a.trace;
  return state ? reduceTrace(state, a.event) : state;
}

/**
 * The one run store. App owns it. The compact flow, the Agent view and later views read from the
 * same trace, so nothing else parses the stream.
 */
export function useRunTrace() {
  const [trace, dispatch] = useReducer(reducer, null);
  const begin = useCallback((label: string) => dispatch({ type: "begin", label }), []);
  const apply = useCallback((event: StreamEvent) => dispatch({ type: "event", event }), []);
  const clear = useCallback(() => dispatch({ type: "clear" }), []);
  const setTrace = useCallback((t: Trace) => dispatch({ type: "set", trace: t }), []);
  const fail = useCallback((message: string) => dispatch({ type: "event", event: { type: "error", errors: [message] } }), []);
  return { trace, begin, apply, clear, setTrace, fail };
}

/**
 * A trace rebuilt from a stored draft, for drafts opened from the list. Only what the draft's own
 * reports prove is shown. Timing and tool calls are not stored, so they are left out.
 */
export function traceFromDraft(draft: Draft, label: string): Trace {
  const t = newTrace(label, false);
  const pkg = draft.data.review_package;
  const runs: Trace["runs"] = {};
  const done = (summary?: NodeSummary): NodeRun[] => [{ iteration: 1, status: "done", summary }];
  for (const id of t.nodeIds) runs[id] = done();
  if (pkg.repair_report) {
    const r = pkg.repair_report;
    const count = (s: string) => r.records.filter((x) => x.status === s).length;
    runs.repair = done({
      headline: `${r.applied} detail(s) filled from doctor lines`,
      attempts_used: r.attempts_used,
      applied: r.applied,
      rejected: count("rejected"),
      reverted: count("reverted"),
      not_stated: count("not_stated"),
      calls: r.calls,
      cost_usd: r.cost_usd,
      latency_s: r.latency_s,
      records: r.records,
    });
    runs.validate_rules = [
      { iteration: 1, status: "done" },
      { iteration: 2, status: "done" },
    ];
  } else {
    runs.repair = [{ iteration: 1, status: "skipped", summary: { headline: "No repair report is stored with this draft" } }];
  }
  runs.doctor_approval_gate = [{ iteration: 1, status: draft.status === "pending_review" ? "waiting" : "done" }];
  if (pkg.guardrail_report) {
    runs.extract = done({ headline: "", guardrails: { enabled: true, ...pkg.guardrail_report } });
  }
  const tools = (draft.data.tool_events ?? []).map((e) => ({ ...e, at: 0 }));
  return { ...t, runs, draft, tools };
}
