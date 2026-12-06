import { GuardrailBlock, RepairRecords, ToolCalls } from "../agents/details";
import type { Line, ReviewPackage, ToolEvent } from "../types";

interface Props {
  pkg: ReviewPackage;
  lines: Line[];
  tools: ToolEvent[] | undefined;
  onAgents: () => void;
}

/** "Checks and agents": what the repair agent, the guardrails and the tool hooks did. Collapsed by default. */
export default function AgentChecks({ pkg, lines, tools, onAgents }: Props) {
  const repair = pkg.repair_report;
  const count = (s: string) => repair?.records.filter((r) => r.status === s).length ?? 0;
  const guard = pkg.guardrail_report;
  const denied = tools?.filter((t) => t.outcome !== "allowed").length ?? 0;
  return (
    <div className="agentchecks">
      <h5>Checks and agents</h5>
      <details>
        <summary>
          Repair:{" "}
          {repair
            ? `${repair.applied} applied, ${count("rejected")} rejected, ${count("reverted")} reverted`
            : "did not run on this draft"}
        </summary>
        {repair ? (
          <RepairRecords records={repair.records} lines={lines} />
        ) : (
          <div className="muted">Nothing needed repair, or the repair loop was off.</div>
        )}
      </details>
      <details>
        <summary>
          Guardrails:{" "}
          {guard
            ? `${guard.flags.length} input flag(s), ${guard.output_actions?.length ?? 0} output drop(s)`
            : "no report on this draft"}
        </summary>
        <GuardrailBlock report={guard ? { enabled: true, ...guard } : undefined} />
      </details>
      <details>
        <summary>
          Tools:{" "}
          {tools ? `${tools.length - denied} allowed, ${denied} denied` : "calls are not stored for this draft"}
        </summary>
        {tools ? <ToolCalls tools={tools} /> : <div className="muted">Tool calls are recorded for drafts made in this session.</div>}
      </details>
      <button className="link" onClick={onAgents}>
        How the agents worked on this draft
      </button>
    </div>
  );
}
