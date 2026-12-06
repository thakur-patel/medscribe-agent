import type { GraphEdge } from "../types";
import { conditionFor, specFor } from "./manifest";
import type { Trace } from "./useRunTrace";

/** Node sizes in the Developer view. Placement is computed from the graph, never hand-set per node. */
export const NODE_W = 200;
export const NODE_H = 66;
export const PILL_W = 96;
export const PILL_H = 28;
const COL_W = 250;
const PAD_X = 200;
const PAD_RIGHT = 70;
const PAD_Y = 10;

export interface PlacedNode {
  id: string;
  x: number; // centre
  y: number; // centre
  w: number;
  h: number;
  layer: number;
  pill: boolean;
}

export interface PlacedEdge {
  key: string;
  from: string;
  to: string;
  path: string;
  back: boolean;
  /** Where the plain-words label sits, and which way it grows from that point. */
  label?: { text: string; x: number; y: number; side: "left" | "right" | "center" };
}

export interface Layout {
  width: number;
  height: number;
  nodes: PlacedNode[];
  edges: PlacedEdge[];
}

export const edgeKey = (from: string, to: string) => `${from}>${to}`;

/** Arrows that were really taken in this run, read from the order the steps started. */
export function takenEdges(t: Trace): Set<string> {
  const taken = new Set<string>();
  let prev = "start";
  for (const s of t.sequence) {
    taken.add(edgeKey(prev, s.node));
    prev = s.node;
  }
  // A skipped repair means the graph went straight from the rules to the review package.
  if (t.error && t.runs.extract?.some((r) => r.status === "failed")) taken.add(edgeKey("extract", "end"));
  return taken;
}

/** Layer the nodes: back edges removed (found by depth-first search), then longest path from start. */
export function layoutGraph(nodeIds: string[], edges: GraphEdge[]): Layout {
  const ids = ["start", ...nodeIds, "end"];
  const out = new Map<string, string[]>(ids.map((id) => [id, []]));
  for (const e of edges) if (out.has(e.from) && out.has(e.to)) out.get(e.from)!.push(e.to);

  const back = new Set<string>();
  const state = new Map<string, 1 | 2>(); // 1 = on the stack, 2 = finished
  const visit = (id: string) => {
    state.set(id, 1);
    for (const to of out.get(id) ?? []) {
      if (state.get(to) === 1) back.add(edgeKey(id, to));
      else if (!state.has(to)) visit(to);
    }
    state.set(id, 2);
  };
  visit("start");
  for (const id of ids) if (!state.has(id)) visit(id); // steps the graph does not reach still get drawn

  const layer = new Map<string, number>(ids.map((id) => [id, 0]));
  for (let pass = 0; pass < ids.length; pass++) {
    let changed = false;
    for (const e of edges) {
      if (!out.has(e.from) || !out.has(e.to) || back.has(edgeKey(e.from, e.to))) continue;
      if (layer.get(e.to)! < layer.get(e.from)! + 1) {
        layer.set(e.to, layer.get(e.from)! + 1);
        changed = true;
      }
    }
    if (!changed) break;
  }
  // Hints from the manifest win. The end pill goes below everything else.
  for (const id of nodeIds) {
    const hint = specFor(id).layout?.layer;
    if (hint !== undefined) layer.set(id, hint);
  }
  const deepest = Math.max(...nodeIds.map((id) => layer.get(id) ?? 0), 0);
  layer.set("end", Math.max(layer.get("end") ?? 0, deepest + 1));

  const maxLayer = Math.max(...ids.map((id) => layer.get(id)!));
  const rows: string[][] = Array.from({ length: maxLayer + 1 }, () => []);
  for (const id of ids) rows[layer.get(id)!].push(id); // stream order keeps siblings stable
  const widest = Math.max(...rows.map((r) => r.length));
  const width = PAD_X + widest * COL_W + PAD_RIGHT;
  const cx = PAD_X + (widest * COL_W) / 2;

  const labelled = (from: string) =>
    edges.some((e) => e.from === from && labelText(e) !== undefined && !back.has(edgeKey(e.from, e.to)));
  const nodes: PlacedNode[] = [];
  let y = PAD_Y;
  rows.forEach((row, li) => {
    const pill = row.every((id) => id === "start" || id === "end");
    const h = pill ? PILL_H : NODE_H;
    row.forEach((id, i) => {
      const isPill = id === "start" || id === "end";
      nodes.push({
        id,
        x: cx + (i - (row.length - 1) / 2) * COL_W,
        y: y + h / 2,
        w: isPill ? PILL_W : NODE_W,
        h: isPill ? PILL_H : NODE_H,
        layer: li,
        pill: isPill,
      });
    });
    const gap = row.some(labelled) ? 64 : 34;
    y += h + gap;
  });
  const height = y - 34 + PAD_Y;

  const at = new Map(nodes.map((n) => [n.id, n]));
  let spill = 0;
  const placed: PlacedEdge[] = [];
  for (const e of edges) {
    const a = at.get(e.from);
    const b = at.get(e.to);
    if (!a || !b) continue;
    const key = edgeKey(e.from, e.to);
    const text = labelText(e);
    const isBack = back.has(key);
    if (isBack) {
      // Loop back: leave the left side of the lower step, come in on the left side of the upper one.
      const sx = a.x - a.w / 2;
      const tx = b.x - b.w / 2;
      const bulge = 70;
      placed.push({
        key,
        from: e.from,
        to: e.to,
        back: true,
        path: `M ${sx} ${a.y} C ${sx - bulge} ${a.y}, ${tx - bulge} ${b.y}, ${tx} ${b.y}`,
        label: text
          ? { text, x: Math.min(sx, tx) - bulge * 0.75 - 6, y: (a.y + b.y) / 2, side: "left" }
          : undefined,
      });
    } else if (b.layer - a.layer > 1) {
      // Skips layers (the failure branch to the end): go round the right-hand side.
      const rx = width - PAD_RIGHT + 26 + spill * 14;
      spill += 1;
      const sx = a.x + a.w / 2;
      const ex = b.x + b.w / 2;
      placed.push({
        key,
        from: e.from,
        to: e.to,
        back: false,
        path: `M ${sx} ${a.y} C ${rx} ${a.y}, ${rx} ${b.y}, ${ex} ${b.y}`,
        label: text ? { text, x: rx + 4, y: (a.y + b.y) / 2, side: "center" } : undefined,
      });
    } else {
      const sy = a.y + a.h / 2;
      const ey = b.y - b.h / 2;
      const v = (ey - sy) * 0.5;
      const sideways = Math.abs(a.x - b.x) > 5;
      placed.push({
        key,
        from: e.from,
        to: e.to,
        back: false,
        path: `M ${a.x} ${sy} C ${a.x} ${sy + v}, ${b.x} ${ey - v}, ${b.x} ${ey}`,
        label: text
          ? {
              text,
              x: a.x + (b.x - a.x) * 0.72,
              y: sy + (ey - sy) * 0.5,
              side: sideways ? (b.x < a.x ? "left" : "right") : "center",
            }
          : undefined,
      });
    }
  }
  return { width, height, nodes, edges: placed };
}

/** Plain-words text for an arrow: the manifest's wording, only where the arrow is a real choice. */
function labelText(e: GraphEdge): string | undefined {
  return conditionFor(e.from, e.to) && (e.conditional || specFor(e.from).edges.some((x) => x.loopBack && x.to === e.to))
    ? conditionFor(e.from, e.to)
    : undefined;
}
