import { useEffect, useRef, useState } from "react";
import type { Draft } from "../types";

interface Props {
  draft: Draft;
  /** True when the doctor has ticked "I have reviewed the flagged items". */
  reviewed: boolean;
  /** Called when the draft changed after that tick, so the tick can be cleared. */
  onInvalidated: () => void;
  editing: boolean;
}

/**
 * Approval is bound to the exact draft content (its hash). This shows what that means on screen:
 * saving an edit makes a new version, and an earlier review of the old one no longer applies.
 */
export default function ApprovalNotice({ draft, reviewed, onInvalidated, editing }: Props) {
  const seen = useRef<{ version: number; hash: string } | null>(null);
  const [stale, setStale] = useState<{ from: number; to: number } | null>(null);

  useEffect(() => {
    if (reviewed && !seen.current) seen.current = { version: draft.version, hash: draft.content_hash };
    if (!reviewed) seen.current = null;
  }, [reviewed, draft.version, draft.content_hash]);

  useEffect(() => {
    const s = seen.current;
    if (s && s.hash !== draft.content_hash) {
      setStale({ from: s.version, to: draft.version });
      seen.current = null;
      onInvalidated();
    }
  }, [draft.content_hash, draft.version, onInvalidated]);

  return (
    <>
      {editing && (
        <div className="warn" role="status">
          You are editing. Saving creates a new version, and the doctor must approve that version again. An approval
          covers only the exact content it was given for.
        </div>
      )}
      {stale && !editing && (
        <div className="warn invalid" role="status">
          You changed the draft after you reviewed it (version {stale.from} to {stale.to}). Your earlier review no
          longer applies. It needs a new approval.
        </div>
      )}
    </>
  );
}
