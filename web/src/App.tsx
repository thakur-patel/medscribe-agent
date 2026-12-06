import { useCallback, useEffect, useRef, useState } from "react";
import { api, streamDraft } from "./api";
import Info from "./components/Info";
import Approved from "./screens/Approved";
import Consultations from "./screens/Consultations";
import NewConsultation from "./screens/NewConsultation";
import Pipeline, { type RunState, emptyNodes } from "./screens/Pipeline";
import Review from "./screens/Review";
import type { DemoConfig, Draft, DraftListItem, Line, StreamEvent } from "./types";

type View = "new" | "run" | "review" | "done" | "list";

export default function App() {
  const [view, setView] = useState<View>("new");
  const [config, setConfig] = useState<DemoConfig | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [run, setRun] = useState<RunState | null>(null);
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

  const onEvent = (e: StreamEvent) =>
    setRun((cur) => {
      if (!cur) return cur;
      if (e.type === "node") {
        const prev = cur.nodes[e.node];
        return {
          ...cur,
          nodes: {
            ...cur.nodes,
            [e.node]: {
              status: e.status,
              ms: e.ms ?? prev.ms,
              summary: e.summary ?? prev.summary,
              startedAt: e.status === "running" ? Date.now() : prev.startedAt,
            },
          },
        };
      }
      if (e.type === "draft") {
        setDraft(e.draft);
        return { ...cur, draft: e.draft, totalMs: e.total_ms };
      }
      if (e.type === "error") return { ...cur, error: e.errors.join("; ") };
      return cur;
    });

  const generate = (label: string, patientId: string) => {
    abort.current?.abort();
    const ctl = new AbortController();
    abort.current = ctl;
    setDraft(null);
    setUsed(true);
    setRun({ nodes: emptyNodes(), draft: null, error: null, totalMs: 0, startedAt: Date.now(), label });
    setView("run");
    streamDraft({ transcript: { lines }, patient_id: patientId, label }, onEvent, ctl.signal).catch((err: Error) => {
      if (err.name !== "AbortError") setRun((cur) => (cur ? { ...cur, error: err.message } : cur));
    });
  };

  const newConsult = () => {
    abort.current?.abort();
    setLines([]);
    setRun(null);
    setDraft(null);
    setUsed(false);
    setView("new");
  };

  /** Cancel or error: go back to capture and keep the text, so the doctor can retry. */
  const backToCapture = () => {
    abort.current?.abort();
    setRun(null);
    setUsed(false);
    setView("new");
  };

  const goConsultation = () => (used ? newConsult() : setView("new"));

  const openDraft = async (id: string) => {
    const d = await api.draft(id);
    setDraft(d);
    setView(d.status === "approved" ? "done" : "review");
  };

  // Browser back/forward: each screen gets a history entry, so the back button walks the screens.
  const stateNow = () => ({
    view,
    draftId: view === "review" || view === "done" ? draft?.id : undefined,
  });
  useEffect(() => {
    const st = stateNow();
    const cur = window.history.state as { view: View; draftId?: string } | null;
    if (!cur) window.history.replaceState(st, "", `#/${st.view}`);
    else if (cur.view !== st.view || cur.draftId !== st.draftId) {
      window.history.pushState(st, "", `#/${st.view}${st.draftId ? "/" + st.draftId : ""}`);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, draft?.id]);
  useEffect(() => {
    const onPop = (e: PopStateEvent) => {
      const s = e.state as { view: View; draftId?: string } | null;
      if (!s) return;
      if (s.view === "review" || s.view === "done") {
        if (draft && draft.id === s.draftId) setView(s.view);
        else if (s.draftId) void api.draft(s.draftId).then((d) => (setDraft(d), setView(s.view)));
        else setView("new");
      } else if (s.view === "run") {
        setView(run ? "run" : "new");
      } else if (s.view === "new" && view === "run") {
        backToCapture();
      } else {
        setView(s.view);
      }
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  });

  const nav = (v: View, label: string) => (
    <div className={`nav ${view === v || (v === "new" && ["run", "review", "done"].includes(view)) ? "on" : ""}`} onClick={() => (v === "new" ? goConsultation() : setView(v))}>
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
              {config ? (config.mode === "live" ? `AI connected · ${config.model}` : "Demo mode · sample result") : "Connecting…"}
            </span>
            {config && (
              <Info
                up
                align="left"
                title={config.mode === "live" ? "AI connected" : "Demo mode"}
              >
                {config.mode === "live"
                  ? "The app is talking to the AI model. Transcripts are turned into real draft prescriptions, and recordings can be transcribed."
                  : "No AI key is set, so nothing is sent to an AI. The app shows a fixed sample result for the fever case instead. Recording and uploading are switched off because they need the AI to write the transcript. Sample conversation and pasted text still work."}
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
        {view === "run" && run && (
          <Pipeline
            lines={lines}
            run={run}
            mode={config?.mode ?? "live"}
            onBack={backToCapture}
            onOpen={() => run.draft && (setDraft(run.draft), setView("review"))}
          />
        )}
        {view === "review" && draft && (
          <Review draft={draft} setDraft={setDraft} onApproved={(d) => (setDraft(d), setView("done"))} onNew={newConsult} onBack={() => window.history.back()} />
        )}
        {view === "done" && draft && <Approved draft={draft} onNew={newConsult} onList={() => setView("list")} />}
        {view === "list" && <Consultations items={items} onOpen={(id) => void openDraft(id)} onNew={newConsult} />}
      </main>
    </div>
  );
}
