import { Check, Copy, GitBranch, GitMerge, Square, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { deriveCardStatus, type CardStatus } from "@/features/board/cardStatus";
import type { AgentRun, CardDetail, WorkflowColumn } from "@/lib/types";

interface DrawerHeaderProps {
  titleId: string;
  card: CardDetail;
  column: WorkflowColumn | null;
  activeRun: AgentRun | null;
  canApprove: boolean;
  cancelPending: boolean;
  approvePending: boolean;
  onCancelRun: () => void;
  onApprove: () => void;
  onClose: () => void;
}

type CopyState = "idle" | "copied" | "failed";

const statusTones: Record<CardStatus, "running" | "blocked" | "ready"> = {
  RUNNING: "running",
  BLOCKED: "blocked",
  READY: "ready",
};

export function DrawerHeader({
  titleId,
  card,
  column,
  activeRun,
  canApprove,
  cancelPending,
  approvePending,
  onCancelRun,
  onApprove,
  onClose,
}: DrawerHeaderProps) {
  const status = deriveCardStatus(card, column);
  const [copyState, setCopyState] = useState<CopyState>("idle");
  const copyTimerRef = useRef<number | null>(null);
  const branchName = card.branch_name;

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  async function copyBranch() {
    if (branchName === null) {
      return;
    }
    try {
      if (typeof navigator.clipboard?.writeText !== "function") {
        throw new Error("Clipboard unavailable");
      }
      await navigator.clipboard.writeText(branchName);
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
    if (copyTimerRef.current !== null) {
      window.clearTimeout(copyTimerRef.current);
    }
    copyTimerRef.current = window.setTimeout(() => {
      setCopyState("idle");
      copyTimerRef.current = null;
    }, 1600);
  }

  const statusLabel = status ?? column?.label.toUpperCase() ?? "CARD";
  const statusTone = status !== null ? statusTones[status] : "neutral";
  const copyTitle =
    copyState === "copied"
      ? "Copied"
      : copyState === "failed"
        ? "Copy failed"
        : "Copy branch name";

  return (
    <header className="sticky top-0 z-10 shrink-0 border-b border-hairline bg-surface px-5 pb-4 pt-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <span className="font-mono text-xs font-medium tabular-nums text-ink-secondary">
            {card.code}
          </span>
          <Badge tone={statusTone}>{statusLabel}</Badge>

          {branchName !== null && branchName.length > 0 ? (
            <button
              type="button"
              onClick={() => void copyBranch()}
              aria-label={`Copy branch name ${branchName}`}
              title={copyTitle}
              className="-ml-1 inline-flex min-w-0 max-w-full items-center gap-1 rounded px-1 py-0.5 font-mono text-xs text-ink-secondary transition-colors duration-150 ease-out hover:bg-hover hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <GitBranch size={12} strokeWidth={1.75} aria-hidden="true" className="shrink-0" />
              <span className="truncate">{branchName}</span>
              {copyState === "copied" ? (
                <Check
                  size={12}
                  strokeWidth={1.75}
                  aria-hidden="true"
                  className="shrink-0 text-status-pass-fg"
                />
              ) : (
                <Copy size={12} strokeWidth={1.75} aria-hidden="true" className="shrink-0" />
              )}
              <span className="sr-only" aria-live="polite">
                {copyState === "copied"
                  ? "Branch name copied"
                  : copyState === "failed"
                    ? "Copy failed"
                    : ""}
              </span>
            </button>
          ) : null}
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label="Close card drawer"
          className="-mr-1 rounded p-1 text-ink-muted transition-colors duration-150 ease-out hover:bg-hover hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <X size={16} strokeWidth={1.75} aria-hidden="true" />
        </button>
      </div>

      <div className="mt-2 flex items-start justify-between gap-4">
        <h2
          id={titleId}
          className="min-w-0 flex-1 text-lg font-semibold leading-snug tracking-[-0.015em] text-ink"
        >
          {card.title}
        </h2>

        {activeRun !== null ? (
          <button
            type="button"
            onClick={onCancelRun}
            disabled={cancelPending}
            className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-md border border-status-fail-fg bg-status-fail-fg px-2.5 text-xs font-medium text-accent-ink transition-opacity duration-150 ease-out hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-status-fail-fg focus-visible:ring-offset-1 focus-visible:ring-offset-surface disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Square size={12} strokeWidth={1.75} aria-hidden="true" />
            {cancelPending ? "Stopping" : "Stop Run"}
          </button>
        ) : canApprove ? (
          <Button size="sm" onClick={onApprove} disabled={approvePending} className="shrink-0">
            <GitMerge size={14} strokeWidth={1.75} aria-hidden="true" />
            {approvePending ? "Approving" : "Approve & Merge"}
          </Button>
        ) : null}
      </div>
    </header>
  );
}
