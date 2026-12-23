import { GitBranch, GitMerge, Loader2, Square, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SheetTitle } from "@/components/ui/sheet";
import { BranchCopyButton } from "@/features/drawer/BranchCopyButton";
import { deriveCardStatus, type CardStatus } from "@/features/board/cardStatus";
import type { AgentRun, ApproveMode, CardDetail, WorkflowColumn } from "@/lib/types";

interface DrawerHeaderProps {
  card: CardDetail;
  column: WorkflowColumn | null;
  activeRun: AgentRun | null;
  canApprove: boolean;
  cancelPending: boolean;
  approvePending: boolean;
  approvingMode: ApproveMode | null;
  onCancelRun: () => void;
  onApprove: (mode: ApproveMode) => void;
  onClose: () => void;
}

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
  approvingMode,
  onCancelRun,
  onApprove,
  onClose,
}: DrawerHeaderProps) {
  const status = deriveCardStatus(card, column);
  const branchName = card.branch_name;

  const statusLabel = status ?? column?.label.toUpperCase() ?? "CARD";
  const statusVariant = status !== null ? statusVariants[status] : "neutral";

  return (
    <header className="sticky top-0 z-10 shrink-0 bg-card px-5 pb-3 pt-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <span className="font-mono text-xs font-medium tabular-nums text-ink-secondary">
            {card.code}
          </span>
          <Badge variant={statusVariant}>{statusLabel}</Badge>

          {branchName !== null && branchName.length > 0 ? (
            <BranchCopyButton branchName={branchName} />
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
          <div className="flex shrink-0 flex-wrap items-center justify-end gap-1.5">
            <Button
              size="sm"
              variant="secondary"
              onClick={() => onApprove("keep_branch")}
              disabled={approvePending}
            >
              {approvingMode === "keep_branch" ? (
                <Loader2 size={12} strokeWidth={1.75} className="animate-spin" aria-hidden="true" />
              ) : (
                <GitBranch size={12} strokeWidth={1.75} aria-hidden="true" />
              )}
              {approvingMode === "keep_branch" ? "Approving" : "Approve (Keep Branch)"}
            </Button>
            <Button
              size="sm"
              onClick={() => onApprove("merge")}
              disabled={approvePending}
            >
              {approvingMode === "merge" ? (
                <Loader2 size={12} strokeWidth={1.75} className="animate-spin" aria-hidden="true" />
              ) : (
                <GitMerge size={14} strokeWidth={1.75} aria-hidden="true" />
              )}
              {approvingMode === "merge" ? "Approving" : "Approve & Merge"}
            </Button>
          </div>
        ) : null}
      </div>
    </header>
  );
}
