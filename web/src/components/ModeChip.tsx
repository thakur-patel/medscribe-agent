import type { ScenarioInfo } from "../types";

interface Props {
  mode: string;
  scenario?: ScenarioInfo | null;
}

/** Says which mode produced the draft. Demo output is always labelled as scripted. */
export default function ModeChip({ mode, scenario }: Props) {
  if (mode === "live") return <span className="chip ok">AI connected</span>;
  return (
    <span className="modechip">
      <span className="chip unclear">Demo mode · scripted sample</span>
      {scenario && !scenario.matched && (
        <span className="modenote">
          This is a fixed sample for a different conversation (a fever case). It was not drafted from your text.
        </span>
      )}
    </span>
  );
}
