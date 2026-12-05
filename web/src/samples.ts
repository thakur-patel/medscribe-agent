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

/** Words of `text` that should be visible at time `t`, spread evenly over the line's duration. */
export function visibleWords(line: TimedLine, t: number): number {
  const words = line.text.split(" ").length;
  const span = Math.max(line.end - line.start, 0.1);
  return Math.min(words, Math.max(1, Math.ceil(((t - line.start) / span) * words)));
}
