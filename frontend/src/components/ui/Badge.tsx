import type { ReactNode } from "react";

import { cx } from "@/lib/cx";

type BadgeTone = "running" | "blocked" | "ready" | "review" | "neutral";

interface BadgeProps {
  tone: BadgeTone;
  children: ReactNode;
}

const tones: Record<BadgeTone, string> = {
  running: "bg-status-running-bg text-status-running-fg",
  blocked: "bg-status-fail-bg text-status-fail-fg",
  ready: "bg-status-pass-bg text-status-pass-fg",
  review: "bg-status-running-bg text-status-running-fg",
  neutral: "bg-status-idle-bg text-status-idle-fg",
};

export function Badge({ tone, children }: BadgeProps) {
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-medium leading-none",
        tones[tone],
      )}
    >
      {tone === "running" ? (
        <span
          className="h-1.5 w-1.5 rounded-full bg-status-running-fg motion-safe:animate-pulse-soft"
          aria-hidden="true"
        />
      ) : null}
      {children}
    </span>
  );
}
