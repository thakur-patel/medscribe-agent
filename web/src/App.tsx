import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { traceFromDraft, useRunTrace } from "./agents/useRunTrace";
import { api, streamDraft } from "./api";
import Info from "./components/Info";
import AgentView from "./screens/AgentView";
import Approved from "./screens/Approved";
import Consultations from "./screens/Consultations";
import NewConsultation from "./screens/NewConsultation";
import Pipeline from "./screens/Pipeline";
import Review from "./screens/Review";
import type { DemoConfig, Draft, DraftListItem, Line, StreamEvent } from "./types";

type View = "new" | "run" | "review" | "done" | "list" | "agents";

export default function App() {
  const [view, setView] = useState<View>("new");
  const [config, setConfig] = useState<DemoConfig | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const { trace, begin, apply, clear, fail } = useRunTrace();
  const [agentBack, setAgentBack] = useState<View>("run");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [items, setItems] = useState<DraftListItem[]>([]);
  const [fatal, setFatal] = useState<string | null>(null);
  // True once the current transcript has produced a draft, so coming back starts a fresh consultation.
  const [used, setUsed] = useState(false);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    api.config().then(setConfig).catch(() => setFatal("Cannot reach the MedScribe server. Is it running on port 8000?"));
  }, []);

  const refreshList = useCallback(() => api.drafts().then(setItems).catch(() => undefined), []);
  useEffect(() => {
    if (view === "list") void refreshList();
  }, [view, refreshList]);

  const onEvent = (e: StreamEvent) => {
    if (e.type === "draft") setDraft(e.draft);
    apply(e);
  };

  const generate = (label: string, patientId: string) => {
    abort.current?.abort();
    const ctl = new AbortController();
    abort.current = ctl;
    setDraft(null);
    setUsed(true);
    begin(label);
    setView("run");
    streamDraft({ transcript: { lines }, patient_id: patientId, label }, onEvent, ctl.signal).catch((err: Error) => {
      if (err.name !== "AbortError") fail(err.message);
    });
  };

  const newConsult = () => {
    abort.current?.abort();
    setLines([]);
    clear();
    setDraft(null);
    setUsed(false);
    setView("new");
  };

  /** Cancel or error: go back to capture and keep the text, so the doctor can retry. */
  const backToCapture = () => {
    abort.current?.abort();
    clear();
    setUsed(false);
    setView("new");
  };

  const goConsultation = () => (used ? newConsult() : setView("new"));

  const openDraft = async (id: string) => {
    const d = await api.draft(id);
    setDraft(d);
    setView(d.status === "approved" ? "done" : "review");
  };

  const openAgents = (from: View) => {
    setAgentBack(from);
    setView("agents");
  };
  // After a live run the Agent view reads the live trace. A draft opened from the list has none.
  const draftTrace = useMemo(() => (draft ? traceFromDraft(draft, "Saved draft") : null), [draft?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const agentTrace = trace && (agentBack === "run" || trace.draft?.id === draft?.id) ? trace : draftTrace;

  const nav = (v: View, label: string) => (
    <div className={`nav ${view === v || (v === "new" && ["run", "review", "done", "agents"].includes(view)) ? "on" : ""}`} onClick={() => (v === "new" ? goConsultation() : setView(v))}>
      {label}
    </div>
  );

  return (
    <div className="app">
      <aside>
        <div className="logo">
          <i />
          MedScribe
        </div>
        {nav("new", "Consultation")}
        {nav("list", "All consultations")}
        <div className="me">
          <div className="modebadge">
            <span className={`dot ${config?.mode === "live" ? "live" : "off"}`} />
            <span style={{ flex: 1 }}>
              {config ? (config.mode === "live" ? `AI connected · ${config.model}` : "Demo mode · scripted sample") : "Connecting…"}
            </span>
            {config && (
              <Info
                up
                align="left"
                title={config.mode === "live" ? "AI connected" : "Demo mode"}
              >
                {config.mode === "live"
                  ? "The app is talking to the AI model. Transcripts are turned into real draft prescriptions, and recordings can be transcribed."
                  : "No AI key is set, so nothing is sent to an AI. The app answers from scripted samples (the two built-in conversations) and uses a fixed fever sample for anything else. Every check after the scripted text still runs. Recording and uploading are switched off because they need the AI to write the transcript. Sample conversation and pasted text still work."}
              </Info>
            )}
          </div>
          <div className="who2">
            <div className="av">RS</div>
            <div>
              {config?.doctor ?? "Doctor"}
              <br />
              <span style={{ opacity: 0.6 }}>Synthetic data only</span>
            </div>
          </div>
        </div>
      </aside>
      <main>
        {fatal && <div className="warn">{fatal}</div>}
        {view === "new" && <NewConsultation config={config} lines={lines} setLines={(fn) => setLines(fn)} onGenerate={generate} />}
        {view === "run" && trace && (
          <Pipeline
            lines={lines}
            trace={trace}
            mode={config?.mode ?? "live"}
            onBack={backToCapture}
            onOpen={() => trace.draft && (setDraft(trace.draft), setView("review"))}
            onAgents={() => openAgents("run")}
          />
        )}
        {view === "agents" && agentTrace && (
          <AgentView
            trace={agentTrace}
            lines={agentTrace.draft?.data.transcript.lines ?? lines}
            mode={config?.mode ?? "live"}
            onBack={() => setView(agentBack)}
          />
        )}
        {view === "review" && draft && (
          <Review draft={draft} setDraft={setDraft} onApproved={(d) => (setDraft(d), setView("done"))} onNew={newConsult} mode={config?.mode ?? "live"} onAgents={() => openAgents("review")} />
        )}
        {view === "done" && draft && <Approved draft={draft} onNew={newConsult} onList={() => setView("list")} />}
        {view === "list" && <Consultations items={items} onOpen={(id) => void openDraft(id)} onNew={newConsult} />}
      </main>
    </div>
  );
}
