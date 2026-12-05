import type { Line } from "./types";

/** A line with its position in the sample audio, in seconds. */
export interface TimedLine extends Line {
  start: number;
  end: number;
}

export interface Sample {
  id: "fever" | "price";
  label: string;
  hint: string;
  /** Present for samples that come with a voice recording. Files live in web/public/samples. */
  audioUrl?: string;
  linesUrl?: string;
  /** True when the conversation has no matching offline result, so demo mode cannot draft it. */
  needsAI: boolean;
}

export const SAMPLES: Sample[] = [
  { id: "fever", label: "Fever visit", hint: "Typed out, no sound", needsAI: false },
  {
    id: "price",
    label: "The Price of Development",
    hint: "With voices, about 3½ min",
    audioUrl: "/samples/price-of-development.mp3",
    linesUrl: "/samples/price-of-development.json",
    needsAI: true,
  },
];

/** Words of `text` that should be visible at time `t`, spread evenly over the line's duration. */
export function visibleWords(line: TimedLine, t: number): number {
  const words = line.text.split(" ").length;
  const span = Math.max(line.end - line.start, 0.1);
  return Math.min(words, Math.max(1, Math.ceil(((t - line.start) / span) * words)));
}
