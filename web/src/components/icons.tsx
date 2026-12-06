import type { Kind } from "../agents/manifest";
import type { NodeStatus } from "../types";

interface P {
  size?: number;
}

const base = (size: number) => ({
  width: size,
  height: size,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
  focusable: false,
});

/** Three linked boxes: the "How the agents work" button. */
export const WorkflowIcon = ({ size = 16 }: P) => (
  <svg {...base(size)}>
    <rect x="3" y="3" width="6" height="6" rx="1" />
    <rect x="15" y="3" width="6" height="6" rx="1" />
    <rect x="9" y="15" width="6" height="6" rx="1" />
    <path d="M9 6h6M6 9v3a3 3 0 0 0 3 3M18 9v3a3 3 0 0 1-3 3" />
  </svg>
);

const Spark = ({ size = 16 }: P) => (
  <svg {...base(size)}>
    <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />
  </svg>
);
const Bot = ({ size = 16 }: P) => (
  <svg {...base(size)}>
    <rect x="5" y="8" width="14" height="11" rx="2" />
    <path d="M12 4v4M9 13h.01M15 13h.01M3 13v2M21 13v2" />
  </svg>
);
const Gear = ({ size = 16 }: P) => (
  <svg {...base(size)}>
    <circle cx="12" cy="12" r="3" />
    <path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1" />
  </svg>
);
const Person = ({ size = 16 }: P) => (
  <svg {...base(size)}>
    <circle cx="12" cy="8" r="4" />
    <path d="M4 21c0-4 4-6 8-6s8 2 8 6" />
  </svg>
);

export function KindIcon({ kind, size }: { kind: Kind } & P) {
  if (kind === "model") return <Spark size={size} />;
  if (kind === "bounded_agent") return <Bot size={size} />;
  if (kind === "human") return <Person size={size} />;
  return <Gear size={size} />;
}

export const LoopIcon = ({ size = 14 }: P) => (
  <svg {...base(size)}>
    <path d="M9 14L4 9l5-5" />
    <path d="M4 9h10a6 6 0 0 1 0 12h-3" />
  </svg>
);

export const BackIcon = ({ size = 16 }: P) => (
  <svg {...base(size)}>
    <path d="M15 18l-6-6 6-6" />
  </svg>
);

const Check = ({ size = 14 }: P) => (
  <svg {...base(size)}>
    <path d="M5 12l5 5 9-10" />
  </svg>
);
const Skip = ({ size = 14 }: P) => (
  <svg {...base(size)}>
    <path d="M5 12h14" />
    <path d="M13 6l6 6-6 6" />
  </svg>
);
const Alert = ({ size = 14 }: P) => (
  <svg {...base(size)}>
    <path d="M12 4l9 16H3z" />
    <path d="M12 10v4M12 17h.01" />
  </svg>
);
const Pause = ({ size = 14 }: P) => (
  <svg {...base(size)}>
    <path d="M9 5v14M15 5v14" />
  </svg>
);
const Dot = ({ size = 14 }: P) => (
  <svg {...base(size)}>
    <circle cx="12" cy="12" r="3" />
  </svg>
);

export const STATUS_TEXT: Record<NodeStatus, string> = {
  pending: "Waiting",
  running: "Running",
  done: "Done",
  skipped: "Skipped",
  failed: "Failed",
  waiting: "Waiting for the doctor",
};

/** Status as an icon. A running step shows a spinner (a static ring when motion is reduced). */
export function StatusIcon({ status, size }: { status: NodeStatus } & P) {
  if (status === "running") return <i className="spin" aria-hidden="true" />;
  if (status === "done") return <Check size={size} />;
  if (status === "skipped") return <Skip size={size} />;
  if (status === "failed") return <Alert size={size} />;
  if (status === "waiting") return <Pause size={size} />;
  return <Dot size={size} />;
}
