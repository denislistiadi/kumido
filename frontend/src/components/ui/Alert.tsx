import { X } from "lucide-react";
import type { ReactNode } from "react";

import { cx } from "@/lib/cx";

type AlertTone = "fail" | "neutral";

interface AlertProps {
  tone?: AlertTone;
  children: ReactNode;
  onDismiss?: () => void;
}

const tones: Record<AlertTone, string> = {
  fail: "bg-status-fail-bg text-status-fail-fg",
  neutral: "bg-column text-ink-secondary",
};

export function Alert({ tone = "fail", children, onDismiss }: AlertProps) {
  return (
    <div
      role="alert"
      className={cx(
        "flex items-start gap-2 rounded-md border border-hairline px-3 py-2 text-xs leading-relaxed",
        tones[tone],
      )}
    >
      <div className="min-w-0 flex-1">{children}</div>
      {onDismiss ? (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss message"
          className="mt-px rounded p-0.5 text-current transition-colors duration-150 ease-out hover:bg-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <X size={14} strokeWidth={1.75} aria-hidden="true" />
        </button>
      ) : null}
    </div>
  );
}
