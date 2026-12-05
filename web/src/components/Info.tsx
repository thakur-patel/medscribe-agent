import { useState } from "react";

interface Props {
  title?: string;
  children: React.ReactNode;
  /** Which way the popover opens from the icon. */
  align?: "left" | "right";
  /** Open above the icon instead of below (for icons near the bottom of the screen). */
  up?: boolean;
}

/** A small (i) button. The explanation opens on hover, focus or tap, and closes on Escape. */
export default function Info({ title, children, align = "right", up = false }: Props) {
  const [open, setOpen] = useState(false);
  return (
    <span
      className="info"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        className="info-btn"
        aria-label={title ? `About: ${title}` : "More information"}
        aria-expanded={open}
        onClick={(e) => {
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
      >
        i
      </button>
      {open && (
        <span role="tooltip" className={`info-tip ${align} ${up ? "up" : ""}`}>
          {title && <b>{title}</b>}
          {children}
        </span>
      )}
    </span>
  );
}
