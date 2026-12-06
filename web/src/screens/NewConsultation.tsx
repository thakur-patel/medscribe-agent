import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../api";
import { decodeAudio, sliceWithLevel } from "../components/audio";
import Info from "../components/Info";
import { buildSegments } from "../components/segments";
import { useRecorder } from "../components/useRecorder";
import { FOLLOWUP, SAMPLE, fingerprintLines, visibleWords, type TimedLine } from "../samples";
import type { DemoConfig, Line, Speaker } from "../types";

type Mode = "auto" | "live" | "replay" | "followup" | "upload" | "paste";

interface Props {
  config: DemoConfig | null;
  lines: Line[];
  setLines: (fn: (prev: Line[]) => Line[]) => void;
  onGenerate: (label: string, patientId: string) => void;
}

const MODES: { id: Mode; label: string; hint: string; needsAI: boolean; info: string }[] = [
  {
    id: "auto",
    label: "Record conversation",
    hint: "The AI works out who is speaking",
    needsAI: true,
    info: "Records the whole consultation. When you stop, the AI writes the transcript and decides which lines are the doctor and which are the patient, from their voices. Works best when the two voices sound different. You can fix any label afterwards.",
  },
  {
    id: "live",
    label: "Record with spacebar",
    hint: "You mark when the doctor speaks",
    needsAI: true,
    info: "Hold the spacebar while the doctor is talking. Anything else is counted as the patient. The speaker labels are exactly what you pressed, so they are the most dependable. The AI still writes the words after you stop.",
  },
  {
    id: "replay",
    label: "Play sample conversation",
    hint: "A calm voice recording, about 3 min",
    needsAI: false,
    info: "Plays a ready-made doctor and patient conversation (The Price of Development) as a calm voice recording and writes it out line by line as it is spoken. No microphone and no AI needed to play it. Turn your sound on.",
  },
  {
    id: "followup",
    label: "Follow-up visit (text only)",
    hint: "The same story a week later, no audio",
    needsAI: false,
    info: "Loads a short text conversation (no audio): the same student a week later, after an examination, where the doctor prescribes two medicines. It is written to show the repair step, because one medicine detail is said a few lines after the medicine is named. Synthetic, not medical advice, not reviewed by a clinician.",
  },
  {
    id: "upload",
    label: "Upload a recording",
    hint: "An audio file from your device",
    needsAI: true,
    info: "Choose an audio file (mp3, m4a, wav, ogg or opus). The AI writes the transcript and decides who is the doctor and who is the patient from the voices.",
  },
  {
    id: "paste",
    label: "Type or paste text",
    hint: "Doctor: and Patient: lines",
    needsAI: false,
    info: "Paste a conversation as text. Start each line with Doctor: or Patient:, or paste JSON. No AI is used to read it.",
  },
];

function parsePasted(text: string): Line[] {
  const trimmed = text.trim();
  if (!trimmed) return [];
  try {
    const data = JSON.parse(trimmed);
    const arr: Line[] = Array.isArray(data) ? data : data.lines;
    return arr.map((l, i) => ({
      id: l.id || `u${String(i + 1).padStart(2, "0")}`,
      speaker: l.speaker ?? "unclear",
      text: l.text,
    }));
  } catch {
    return trimmed
      .split("\n")
      .filter((l) => l.trim())
      .map((raw, i) => {
        const m = raw.match(/^\s*(doctor|dr|patient)\s*[:\-]\s*(.*)$/i);
        const speaker: Speaker = !m ? "unclear" : m[1].toLowerCase() === "patient" ? "patient" : "doctor";
        return { id: `u${String(i + 1).padStart(2, "0")}`, speaker, text: (m ? m[2] : raw).trim() };
      });
  }
}

const MIN_SPEECH_RMS = 0.008;
const NEXT: Record<Speaker, Speaker> = { unclear: "doctor", doctor: "patient", patient: "doctor" };

export default function NewConsultation({ config, lines, setLines, onGenerate }: Props) {
  const [mode, setMode] = useState<Mode>("replay");
  const [label, setLabel] = useState("Walk-in consultation");
  const [patientId, setPatientId] = useState(config?.default_patient_id ?? "synthetic-demo-001");
  const [pasted, setPasted] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [typing, setTyping] = useState<{ speaker: Speaker; text: string } | null>(null);
  const [playing, setPlaying] = useState(false);
  const cancel = useRef(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const listRef = useRef<HTMLDivElement>(null);

  const [note, setNote] = useState<string | null>(null);
  const rec = useRecorder();

  useEffect(() => {
    if (config) setPatientId(config.default_patient_id);
  }, [config]);
  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [lines.length, typing?.text, rec.preview]);
  useEffect(
    () => () => {
      cancel.current = true;
      audioRef.current?.pause();
    },
    [],
  );

  /** Loads a sample's lines at once, with no audio. */
  const loadText = async (url: string) => {
    setErr(null);
    try {
      const res = await fetch(url);
      if (!res.ok) throw new Error(String(res.status));
      const data: TimedLine[] = await res.json();
      setLines(() => data.map(({ id, speaker, text }) => ({ id, speaker, text })));
    } catch {
      setErr("Could not load the sample. Rebuild the web app (npm run build) and try again.");
    }
  };

  /** Demo mode: does this text have a scripted result? null = not known yet or the browser cannot hash. */
  const [scripted, setScripted] = useState<boolean | null>(null);
  useEffect(() => {
    if (config?.mode !== "offline" || lines.length === 0) return setScripted(null);
    let live = true;
    void fingerprintLines(lines).then((fp) => {
      if (live) setScripted(fp === null ? null : !!config.scenarios?.some((s) => s.fingerprint === fp));
    });
    return () => {
      live = false;
    };
  }, [config, lines]);

  /** Plays the recording and writes each line out as it is spoken. */
  const replay = async () => {
    setErr(null);
    let timed: TimedLine[];
    try {
      const res = await fetch(SAMPLE.linesUrl);
      if (!res.ok) throw new Error(String(res.status));
      timed = await res.json();
    } catch {
      setErr("Could not load the sample. Rebuild the web app (npm run build) and try again.");
      return;
    }
    cancel.current = false;
    setPlaying(true);
    setLines(() => []);
    const audio = new Audio(SAMPLE.audioUrl);
    audioRef.current = audio;
    const plain = ({ start: _s, end: _e, ...line }: TimedLine): Line => line;
    let done = 0;
    let shownWords = 0;
    await new Promise<void>((resolve) => {
      const finish = () => {
        if (!cancel.current && done < timed.length) {
          const rest = timed.slice(done).map(plain);
          setLines((prev) => [...prev, ...rest]);
        }
        resolve();
      };
      const tick = () => {
        if (cancel.current) return resolve();
        if (audio.ended) return finish();
        const t = audio.currentTime;
        while (done < timed.length && t >= timed[done].end) {
          const line = plain(timed[done]);
          setLines((prev) => [...prev, line]);
          done += 1;
          shownWords = 0;
          setTyping(null);
        }
        const cur = timed[done];
        if (cur && t >= cur.start) {
          const n = visibleWords(cur, t);
          if (n !== shownWords) {
            shownWords = n;
            setTyping({ speaker: cur.speaker, text: cur.text.split(" ").slice(0, n).join(" ") });
          }
        }
        requestAnimationFrame(tick);
      };
      audio.onerror = () => {
        setErr("Could not play the sample audio.");
        resolve();
      };
      audio.play().then(() => requestAnimationFrame(tick), () => {
        setErr("The browser blocked audio playback. Click Play again.");
        resolve();
      });
    });
    setTyping(null);
    setPlaying(false);
  };

  const stopReplay = () => {
    cancel.current = true;
    audioRef.current?.pause();
    setPlaying(false);
    setTyping(null);
  };

  /** Whole recording or uploaded file: the model identifies speakers from the voices. */
  const transcribeUpload = async (file: Blob) => {
    setErr(null);
    setNote(null);
    setBusy("Transcribing and identifying who is speaking…");
    try {
      const decoded = await decodeAudio(file);
      const whole = await sliceWithLevel(decoded, 0, decoded.duration);
      // Never send near-silent audio: a model asked to transcribe silence may make words up.
      if (whole.rms < MIN_SPEECH_RMS) throw new Error("No speech was detected. Check the microphone and try again.");
      const t = await api.transcribe(new File([whole.blob], "consultation.wav", { type: "audio/wav" }));
      setLines(() => t.lines);
      setNote("Speakers were identified from the voices by an AI model. Check each line before generating.");
    } catch (e) {
      setErr((e as Error).message || "Could not transcribe this audio.");
    } finally {
      setBusy(null);
    }
  };

  const finishAuto = async () => {
    const r = await rec.stop();
    if (r) await transcribeUpload(r.blob);
  };

  /** Recording: speakers come from the spacebar presses; the model only supplies the words. */
  const finishRecording = async () => {
    const r = await rec.stop();
    if (!r) return;
    setErr(null);
    setNote(null);
    setBusy("Transcribing…");
    try {
      if (!config?.audio_upload) {
        // Demo mode has no transcription model: use the rough live captions with their speakers.
        setLines(() =>
          r.captions.map((c, i) => ({ id: `u${String(i + 1).padStart(2, "0")}`, speaker: c.speaker, text: c.text })),
        );
        setNote("Demo mode: these are rough captions from your browser, with speakers from your spacebar presses.");
        return;
      }
      const decoded = await decodeAudio(r.blob);
      const segs = buildSegments(r.marks, decoded.duration);
      const cut = await Promise.all(
        segs.map(async (s) => ({
          ...(await sliceWithLevel(decoded, s.start, Math.min(s.end, decoded.duration))),
          speaker: s.speaker,
        })),
      );
      // Never send near-silent pieces: a model asked to transcribe silence may make words up.
      const pieces = cut.filter((c) => c.rms >= MIN_SPEECH_RMS);
      if (pieces.length === 0) throw new Error("No speech was detected. Check the microphone and try again.");
      const t = await api.transcribeTurns(pieces);
      setLines(() => t.lines);
      const usedKey = r.marks.some((m) => m.speaker === "doctor");
      setNote(
        usedKey
          ? "Speakers come from your spacebar presses, the words from the audio. Check each line before generating."
          : "The spacebar was never pressed, so every line is marked as patient. Click a label to fix it.",
      );
    } catch (e) {
      setErr((e as Error).message || "Could not transcribe this recording.");
    } finally {
      setBusy(null);
    }
  };
  const startRecording = () => {
    setLines(() => []);
    setNote(null);
    (document.activeElement as HTMLElement | null)?.blur(); // so the spacebar cannot click a button
    void rec.start({ captions: mode === "live" });
  };

  // Doctor speaks while the spacebar is held. Anything else is the patient.
  useEffect(() => {
    if (mode !== "live" || !rec.recording) return;
    const typing = (t: EventTarget | null) => ["INPUT", "TEXTAREA"].includes((t as HTMLElement)?.tagName);
    const down = (e: KeyboardEvent) => {
      if (e.code !== "Space" || typing(e.target)) return;
      e.preventDefault();
      rec.setSpeaker("doctor");
    };
    const up = (e: KeyboardEvent) => {
      if (e.code !== "Space" || typing(e.target)) return;
      e.preventDefault();
      rec.setSpeaker("patient");
    };
    const release = () => rec.setSpeaker("patient");
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    window.addEventListener("blur", release);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
      window.removeEventListener("blur", release);
    };
  }, [mode, rec.recording, rec.setSpeaker]);

  const switchMode = (m: Mode) => {
    if (rec.recording) void rec.stop();
    stopReplay();
    setMode(m);
  };

  const unclear = lines.filter((l) => l.speaker === "unclear").length;
  const active = rec.recording || playing || !!busy;
  const level = rec.recording ? rec.level : playing ? 0.7 : 0;
  const ghost = typing;
  const mmss = `${Math.floor(rec.seconds / 60)}:${String(rec.seconds % 60).padStart(2, "0")}`;

  return (
    <div className="page">
      <h2>New consultation</h2>
      <div className="sub">
        Capture the conversation. MedScribe drafts the prescription; you review and approve it.
      </div>
      <div className="capture">
        <div className="card">
          <div className="modes">
            {MODES.map((m) => {
              const locked = m.needsAI && !config?.audio_upload;
              return (
                <div key={m.id} className="modewrap">
                  <button
                    className={`mode ${mode === m.id ? "on" : ""}`}
                    onClick={() => switchMode(m.id)}
                    disabled={locked}
                  >
                    <b>{m.label}</b>
                    <span>{locked ? "Needs AI connected (not in demo mode)" : m.hint}</span>
                  </button>
                  <Info title={m.label}>{m.info}</Info>
                </div>
              );
            })}
          </div>

          <div className="stagebox">
            <Wave active={active} level={level} />
            {mode === "auto" && (
              <>
                <button
                  className={`btn big ${rec.recording ? "rec" : ""}`}
                  disabled={!!busy}
                  onClick={rec.recording ? () => void finishAuto() : startRecording}
                >
                  {rec.recording ? `■ Stop and transcribe · ${mmss}` : "● Start recording"}
                </button>
                {busy && <div className="note">{busy}</div>}
                {rec.error && <div className="warn">{rec.error}</div>}
                <div className="note">
                  Just talk, no keys needed. The audio is recorded only; when you stop, it is transcribed and the
                  speakers (doctor or patient) are identified from the voices on the server. Use synthetic data only.
                </div>
              </>
            )}
            {mode === "live" && (
              <>
                <button
                  className={`btn big ${rec.recording ? "rec" : ""}`}
                  disabled={!!busy}
                  onClick={rec.recording ? () => void finishRecording() : startRecording}
                >
                  {rec.recording ? `■ Stop and transcribe · ${mmss}` : "● Start recording"}
                </button>
                {rec.recording && (
                  <div
                    className={`speakbar ${rec.speaker}`}
                    onPointerDown={() => rec.setSpeaker("doctor")}
                    onPointerUp={() => rec.setSpeaker("patient")}
                    onPointerLeave={() => rec.setSpeaker("patient")}
                  >
                    <b>{rec.speaker === "doctor" ? "Doctor speaking" : "Patient speaking"}</b>
                    <span>{rec.speaker === "doctor" ? "Release the spacebar when you finish" : "Hold the spacebar while the doctor talks"}</span>
                  </div>
                )}
                {busy && <div className="note">{busy}</div>}
                {rec.error && <div className="warn">{rec.error}</div>}
                <div className="note">
                  <b>Hold the spacebar while the doctor speaks.</b> Anything else is the patient. Press it just
                  before you start. You can also hold the bar above with the mouse. Use synthetic data only.
                </div>
              </>
            )}
            {mode === "replay" && (
              <>
                <button className={`btn big ${playing ? "rec" : ""}`} onClick={playing ? stopReplay : replay}>
                  {playing ? "■ Stop" : `▶ Play ${SAMPLE.label}`}
                </button>
                <div className="note">
                  A calm voice recording of a doctor and a student patient. The transcript is written out as it is spoken. Turn your sound on.
                </div>
                {!playing && (
                  <button className="link" onClick={() => void loadText(SAMPLE.linesUrl)}>
                    Or load the same lines without audio
                  </button>
                )}
              </>
            )}
            {mode === "followup" && (
              <>
                <button className="btn big" onClick={() => void loadText(FOLLOWUP.linesUrl)}>
                  Load {FOLLOWUP.label.toLowerCase()}
                </button>
                <div className="note">
                  A short text conversation, no audio. Synthetic, not medical advice, not reviewed by a clinician.
                </div>
              </>
            )}
            {mode === "upload" && (
              <>
                <label className="btn big sec filebtn">
                  Choose audio file
                  <input
                    type="file"
                    accept="audio/*,.opus,.m4a"
                    hidden
                    onChange={(e) => e.target.files?.[0] && void transcribeUpload(e.target.files[0])}
                  />
                </label>
                {busy && <div className="note">{busy}</div>}
                <div className="note">
                  Any audio your browser can play (mp3, m4a, wav, ogg, opus). Speakers are identified from
                  the voices.
                </div>
              </>
            )}
            {mode === "paste" && (
              <>
                <textarea
                  className="paste"
                  rows={6}
                  placeholder={'Doctor: Good morning...\nPatient: I have a fever...\n\nor a JSON list of {id, speaker, text}'}
                  value={pasted}
                  onChange={(e) => setPasted(e.target.value)}
                />
                <button className="btn sec" onClick={() => setLines(() => parsePasted(pasted))}>
                  Load into transcript
                </button>
              </>
            )}
            {err && <div className="warn">{err}</div>}
          </div>
        </div>

        <div className="card transcript-card">
          <div className="row between">
            <b>Transcript {lines.length > 0 && <span className="muted">· {lines.length} lines</span>}</b>
            {lines.length > 0 && !active && (
              <button className="link" onClick={() => setLines(() => [])}>
                Clear
              </button>
            )}
          </div>
          <div className="lines" ref={listRef}>
            {lines.length === 0 && !ghost && !rec.recording && (
              <div className="empty">
                Nothing captured yet.
                <br />
                Record a conversation, play the sample, upload a recording or paste text.
              </div>
            )}
            {lines.map((l, i) => (
              <div key={l.id + i} className={`msg ${l.speaker}`}>
                <div className="meta">
                  <button
                    className={`pill ${l.speaker}`}
                    title="Click to change speaker"
                    onClick={() =>
                      setLines((prev) => prev.map((x, j) => (j === i ? { ...x, speaker: NEXT[x.speaker] } : x)))
                    }
                  >
                    {SPEAKER_LABEL[l.speaker]}
                  </button>
                  <span className="ev">{l.id}</span>
                </div>
                <div className="bubble">
                  <AutoText
                    value={l.text}
                    onChange={(text) => setLines((prev) => prev.map((x, j) => (j === i ? { ...x, text } : x)))}
                  />
                  <button className="x" title="Remove line" onClick={() => setLines((p) => p.filter((_, j) => j !== i))}>
                    ×
                  </button>
                </div>
              </div>
            ))}
            {rec.recording && mode === "auto" && (
              <div className="msg ghost patient">
                <div className="bubble">
                  <span className="gtext">Recording audio… the transcript appears when you stop.</span>
                </div>
              </div>
            )}
            {rec.recording && mode === "live" && (
              <div className={`msg ghost ${rec.speaker}`}>
                <div className="meta">
                  <span className={`pill ${rec.speaker}`}>{SPEAKER_LABEL[rec.speaker]} · live preview</span>
                </div>
                <div className="bubble">
                  <span className="gtext">
                    {rec.preview || "Listening…"}
                    <i className="caret" />
                  </span>
                </div>
              </div>
            )}
            {ghost && (
              <div className={`msg ghost ${ghost.speaker}`}>
                <div className="meta">
                  <span className={`pill ${ghost.speaker}`}>{SPEAKER_LABEL[ghost.speaker]}</span>
                </div>
                <div className="bubble">
                  <span className="gtext">
                    {ghost.text}
                    <i className="caret" />
                  </span>
                </div>
              </div>
            )}
          </div>
          <div className="footer">
            {note && <div className="note okn">{note}</div>}
            {config?.mode === "offline" && lines.length > 0 && scripted !== true && (
              <div className="warn">
                Demo mode has scripted results for the two built-in samples only. Other text gets a fixed fever
                sample, not a draft of this conversation. Set OPENROUTER_API_KEY in .env and restart to draft it.
              </div>
            )}
            {unclear > 0 && (
              <div className="warn">{unclear} line(s) have no speaker. Click "Who?" to set Doctor or Patient.</div>
            )}
            <div className="fields">
              <label>
                Consultation label
                <input value={label} onChange={(e) => setLabel(e.target.value)} />
              </label>
              <label title="Used to look up the patient's history">
                Patient ID
                <input value={patientId} onChange={(e) => setPatientId(e.target.value)} />
              </label>
            </div>
            <button
              className="btn block"
              disabled={lines.length === 0 || active}
              onClick={() => onGenerate(label, patientId)}
            >
              Generate prescription →
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

const SPEAKER_LABEL: Record<Speaker, string> = { doctor: "Doctor", patient: "Patient", unclear: "Who?" };

/** A text box that grows with its content, so long turns wrap instead of being cut off. */
function AutoText({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [value]);
  return <textarea ref={ref} rows={1} value={value} onChange={(e) => onChange(e.target.value)} />;
}

function Wave({ active, level }: { active: boolean; level: number }) {
  return (
    <div className={`wave ${active ? "on" : ""}`} style={{ ["--lvl" as string]: 0.25 + level * 0.75 }}>
      {Array.from({ length: 36 }, (_, i) => (
        <i key={i} style={{ animationDelay: `${(i % 9) * 0.09}s` }} />
      ))}
    </div>
  );
}
