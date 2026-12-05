export type Who = "doctor" | "patient";
export interface Mark {
  /** Seconds since the recording started. */
  t: number;
  speaker: Who;
}
export interface Segment {
  start: number;
  end: number;
  speaker: Who;
}

const MIN_SECONDS = 0.25; // shorter pieces are key bounce or a stray syllable
const DOCTOR_LEAD_IN = 0.2; // people press the key a moment after they start talking

/**
 * Turn "who was marked when" into audio pieces. Marks are the moments the speaker changed:
 * the doctor holds the spacebar while talking, and everything else is the patient.
 */
export function buildSegments(marks: Mark[], duration: number): Segment[] {
  const raw: Segment[] = marks.map((m, i) => ({
    speaker: m.speaker,
    start: m.t,
    end: i + 1 < marks.length ? marks[i + 1].t : duration,
  }));
  const merged: Segment[] = [];
  for (const seg of raw.filter((s) => s.end - s.start >= MIN_SECONDS)) {
    const last = merged[merged.length - 1];
    if (last && last.speaker === seg.speaker) last.end = seg.end;
    else merged.push({ ...seg });
  }
  return merged.map((s) =>
    s.speaker === "doctor" ? { ...s, start: Math.max(0, s.start - DOCTOR_LEAD_IN) } : s,
  );
}
