import type { Line } from "./types";

/** A line with its position in the sample audio, in seconds. */
export interface TimedLine extends Line {
  start: number;
  end: number;
}

/** The built-in sample. Files live in web/public/samples. */
export const SAMPLE = {
  label: "The Price of Development",
  audioUrl: "/samples/price-of-development.mp3",
  linesUrl: "/samples/price-of-development.json",
};

/** The text-only follow-up visit (same story, a week later; the doctor prescribes). */
export const FOLLOWUP = {
  label: "Follow-up visit",
  linesUrl: "/samples/price-of-development-followup.json",
};

/** SHA-256 of the ordered line texts, the same fingerprint the demo server uses. Null if the browser cannot hash. */
export async function fingerprintLines(lines: { text: string }[]): Promise<string | null> {
  if (!globalThis.crypto?.subtle) return null;
  const joined = lines.map((l) => l.text.split(/\s+/).filter(Boolean).join(" ")).join("\n");
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(joined));
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

/** Words of `text` that should be visible at time `t`, spread evenly over the line's duration. */
export function visibleWords(line: TimedLine, t: number): number {
  const words = line.text.split(" ").length;
  const span = Math.max(line.end - line.start, 0.1);
  return Math.min(words, Math.max(1, Math.ceil(((t - line.start) / span) * words)));
}
