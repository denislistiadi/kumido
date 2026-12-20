import { Check, Copy, GitBranch, GitMerge, Square, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SheetTitle } from "@/components/ui/sheet";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { deriveCardStatus, type CardStatus } from "@/features/board/cardStatus";
import type { AgentRun, CardDetail, WorkflowColumn } from "@/lib/types";

interface DrawerHeaderProps {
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

const statusVariants: Record<CardStatus, "running" | "blocked" | "ready"> = {
  RUNNING: "running",
  BLOCKED: "blocked",
  READY: "ready",
};

export function DrawerHeader({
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
      toast.success("Branch copied", { description: branchName });
    } catch {
      setCopyState("failed");
      toast.error("Copy failed");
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
  const statusVariant = status !== null ? statusVariants[status] : "neutral";
  const copyTitle =
    copyState === "copied"
      ? "Copied"
      : copyState === "failed"
        ? "Copy failed"
        : "Copy branch name";

  return (
    <header className="sticky top-0 z-10 shrink-0 bg-card px-5 pb-3 pt-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <span className="font-mono text-xs font-medium tabular-nums text-ink-secondary">
            {card.code}
          </span>
          <Badge variant={statusVariant}>{statusLabel}</Badge>

          {branchName !== null && branchName.length > 0 ? (
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => void copyBranch()}
                  aria-label={`Copy branch name ${branchName}`}
                  title={copyTitle}
                  className="h-6 max-w-full min-w-0 justify-start gap-1 px-1.5 font-mono text-xs font-normal text-ink-secondary hover:text-foreground"
                >
                  <GitBranch
                    size={12}
                    strokeWidth={1.75}
                    aria-hidden="true"
                    className="shrink-0"
                  />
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
                </Button>
              </TooltipTrigger>
              <TooltipContent>{copyTitle}</TooltipContent>
            </Tooltip>
          ) : null}
        </div>

        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          onClick={onClose}
          aria-label="Close card drawer"
          className="-mr-1 shrink-0"
        >
          <X size={16} strokeWidth={1.75} aria-hidden="true" />
        </Button>
      </div>

      <div className="mt-2 flex items-start justify-between gap-4">
        <SheetTitle className="min-w-0 flex-1 text-lg font-semibold leading-snug tracking-[-0.015em] text-foreground">
          {card.title}
        </SheetTitle>

        {activeRun !== null ? (
          <Button
            size="sm"
            variant="destructive"
            onClick={onCancelRun}
            disabled={cancelPending}
            className="shrink-0"
          >
            <Square size={12} strokeWidth={1.75} aria-hidden="true" />
            {cancelPending ? "Stopping" : "Stop Run"}
          </Button>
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
