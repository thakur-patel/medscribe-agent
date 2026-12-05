import { useCallback, useEffect, useRef, useState } from "react";
import type { Mark, Who } from "./segments";

// Minimal typings for the Web Speech API (Chrome, Edge and Safari ship it behind a prefix).
interface RecognitionResult {
  isFinal: boolean;
  0: { transcript: string };
}
interface RecognitionEvent {
  resultIndex: number;
  results: ArrayLike<RecognitionResult>;
}
interface Recognition {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((e: RecognitionEvent) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
}
type RecognitionCtor = new () => Recognition;

function recognitionCtor(): RecognitionCtor | undefined {
  const w = window as unknown as Record<string, RecognitionCtor | undefined>;
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}

export interface Recorded {
  blob: Blob;
  /** The moments the speaker changed, from the doctor's spacebar presses. */
  marks: Mark[];
  /** Rough live captions. Only a fallback when the server cannot transcribe. */
  captions: { speaker: Who; text: string }[];
}

export interface RecorderApi {
  recording: boolean;
  /** Who is speaking right now: "doctor" while the key is held, otherwise "patient". */
  speaker: Who;
  setSpeaker: (who: Who) => void;
  seconds: number;
  level: number;
  /** Live caption preview while recording (no speakers). */
  preview: string;
  error: string | null;
  start: (opts?: { captions?: boolean }) => Promise<void>;
  stop: () => Promise<Recorded | null>;
}

/**
 * Records the microphone. Speakers are identified later, from the audio, by the server.
 * Live captions (when the browser supports them) are only a preview while recording.
 */
export function useRecorder(lang = "en-IN"): RecorderApi {
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [level, setLevel] = useState(0);
  const [preview, setPreview] = useState("");
  const [error, setError] = useState<string | null>(null);
  const media = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const chunks = useRef<Blob[]>([]);
  const captions = useRef<{ speaker: Who; text: string }[]>([]);
  const marks = useRef<Mark[]>([]);
  const began = useRef(0);
  const [speaker, setSpeakerState] = useState<Who>("patient");
  const speakerRef = useRef<Who>("patient");
  const recog = useRef<Recognition | null>(null);
  const wantCaptions = useRef(false);
  const meter = useRef<{ ctx: AudioContext; raf: number; timer: number } | null>(null);

  const cleanup = useCallback(() => {
    wantCaptions.current = false;
    recog.current?.stop();
    recog.current = null;
    if (meter.current) {
      cancelAnimationFrame(meter.current.raf);
      clearInterval(meter.current.timer);
      void meter.current.ctx.close();
      meter.current = null;
    }
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    setLevel(0);
    setPreview("");
    setRecording(false);
  }, []);

  const setSpeaker = useCallback((who: Who) => {
    if (!media.current || media.current.state !== "recording" || speakerRef.current === who) return;
    speakerRef.current = who;
    setSpeakerState(who);
    marks.current.push({ t: (performance.now() - began.current) / 1000, speaker: who });
  }, []);

  const start = useCallback(async (opts?: { captions?: boolean }) => {
    setError(null);
    captions.current = [];
    speakerRef.current = "patient";
    setSpeakerState("patient");
    chunks.current = [];
    setSeconds(0);
    let s: MediaStream;
    try {
      s = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setError("Microphone permission was denied or no microphone was found.");
      return;
    }
    stream.current = s;
    const mr = new MediaRecorder(s);
    mr.ondataavailable = (e) => e.data.size > 0 && chunks.current.push(e.data);
    mr.start(1000);
    media.current = mr;
    began.current = performance.now();
    marks.current = [{ t: 0, speaker: "patient" }];

    const ctx = new AudioContext();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 256;
    ctx.createMediaStreamSource(s).connect(analyser);
    const data = new Uint8Array(analyser.frequencyBinCount);
    const tick = () => {
      analyser.getByteTimeDomainData(data);
      let peak = 0;
      for (const v of data) peak = Math.max(peak, Math.abs(v - 128));
      setLevel(Math.min(1, peak / 60));
      if (meter.current) meter.current.raf = requestAnimationFrame(tick);
    };
    const clock = Date.now();
    meter.current = {
      ctx,
      raf: requestAnimationFrame(tick),
      timer: window.setInterval(() => setSeconds(Math.floor((Date.now() - clock) / 1000)), 500),
    };

    const Ctor = recognitionCtor();
    if (Ctor && opts?.captions !== false) {
      const r = new Ctor();
      r.continuous = true;
      r.interimResults = true;
      r.lang = lang;
      r.onresult = (e) => {
        let partial = "";
        for (let i = e.resultIndex; i < e.results.length; i++) {
          const res = e.results[i];
          if (res.isFinal)
            captions.current.push({ speaker: speakerRef.current, text: res[0].transcript.trim() });
          else partial += res[0].transcript;
        }
        setPreview([...captions.current.map((c) => c.text), partial].join(" ").trim());
      };
      r.onend = () => {
        if (wantCaptions.current) {
          try {
            r.start();
          } catch {
            /* already started */
          }
        }
      };
      wantCaptions.current = true;
      recog.current = r;
      try {
        r.start();
      } catch {
        /* captions are optional */
      }
    }
    setRecording(true);
  }, [lang]);

  const stop = useCallback((): Promise<Recorded | null> => {
    const mr = media.current;
    if (!mr || mr.state === "inactive") {
      cleanup();
      return Promise.resolve(null);
    }
    return new Promise((resolve) => {
      mr.onstop = () => {
        const blob = new Blob(chunks.current, { type: mr.mimeType || "audio/webm" });
        const caps = captions.current.filter((c) => c.text);
        const recorded = { blob, marks: marks.current, captions: caps };
        cleanup();
        resolve(recorded);
      };
      mr.stop();
    });
  }, [cleanup]);

  useEffect(() => () => cleanup(), [cleanup]);

  return { recording, speaker, setSpeaker, seconds, level, preview, error, start, stop };
}
