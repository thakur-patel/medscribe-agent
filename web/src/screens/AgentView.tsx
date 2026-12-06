import "../agents/agents.css";
import { type ComponentType, useState } from "react";
import DevView, { type ViewProps } from "../agents/DevView";
import { GuardrailBlock, StepDetail } from "../agents/details";
import { type Trace, finished, lastRun } from "../agents/useRunTrace";
import { BackIcon, WorkflowIcon } from "../components/icons";
import ModeChip from "../components/ModeChip";
import type { Line } from "../types";

/**
 * The views of the agent workflow. All of them read the same run store, share the selected step
 * and use the same side panel. To add a view (the Clinic view comes later), add one entry here.
 * The switcher appears only when there is more than one entry.
 */
export const VIEWS: { id: string; label: string; component: ComponentType<ViewProps> }[] = [
  { id: "developer", label: "Developer view", component: DevView },
];

const STORAGE_KEY = "medscribe.agentview";

function savedView(): string {
  try {
    const id = localStorage.getItem(STORAGE_KEY);
    return VIEWS.some((v) => v.id === id) ? (id as string) : VIEWS[0].id;
  } catch {
    return VIEWS[0].id;
  }
}

interface Props {
  trace: Trace;
  lines: Line[];
  mode: string;
  onBack: () => void;
}

export default function AgentView({ trace, lines, mode, onBack }: Props) {
  const [viewId, setViewId] = useState(savedView);
  const [picked, setPicked] = useState<string | null>(null);
  const View = (VIEWS.find((v) => v.id === viewId) ?? VIEWS[0]).component;

  // The side panel follows the workflow until the user picks a step.
  const live = trace.nodeIds.find((id) => lastRun(trace, id)?.status === "running");
  const lastActive = [...trace.nodeIds].reverse().find((id) => (trace.runs[id]?.length ?? 0) > 0);
  const current = picked ?? live ?? lastActive ?? trace.nodeIds[0];

  const choose = (id: string) => {
    setViewId(id);
    try {
      localStorage.setItem(STORAGE_KEY, id);
    } catch {
      /* the choice is simply not remembered */
    }
  };
  const status = trace.live
    ? finished(trace)
      ? trace.error
        ? "Stopped"
        : "Finished"
      : "Running"
    : "Opened from the list";

  return (
    <div className="page wide agentview">
      <div className="row between">
        <div>
          <h2>How the agents work</h2>
          <div className="sub">
            {trace.label} · {status}. Each box is a step of the real workflow. Click one to see its data.
          </div>
        </div>
        <div className="titleside">
          <ModeChip mode={mode} scenario={trace.scenario} />
          {VIEWS.length > 1 && (
            <div className="seg" role="tablist" aria-label="View">
              {VIEWS.map((v) => (
                <button key={v.id} role="tab" aria-selected={v.id === viewId} className={v.id === viewId ? "on" : ""} onClick={() => choose(v.id)}>
                  {v.label}
                </button>
              ))}
            </div>
          )}
          <button className="btn sec" onClick={onBack}>
            <BackIcon /> Back to the pipeline
          </button>
        </div>
      </div>

      {!trace.live && (
        <div className="warn">Live trace is not available for this draft. The final state below comes from the reports stored with it.</div>
      )}
      {trace.scenario && !trace.scenario.matched && (
        <div className="warn">
          Demo mode had no scripted result for this conversation, so it used a fixed fever sample. Nothing here was drafted from your text.
        </div>
      )}

      <div className="guardstrip card">
        <b>
          <WorkflowIcon size={14} /> Guardrails
        </b>
        {lastRun(trace, "extract")?.summary || !trace.live ? (
          <GuardrailBlock report={lastRun(trace, "extract")?.summary?.guardrails} />
        ) : (
          <div className="muted">Waiting for the input scan.</div>
        )}
      </div>

      <div className="agentgrid">
        <div className="card diagram">
          <View trace={trace} selected={current} onSelect={setPicked} />
          <div className="muted small legendline">
            Solid arrows were taken in this run. Dashed arrows were not. A step shows “Pass 2” when the loop ran it again.
          </div>
        </div>
        <div className="card sidepanel">
          <StepDetail trace={trace} id={current} lines={lines} full />
        </div>
      </div>
    </div>
  );
}
