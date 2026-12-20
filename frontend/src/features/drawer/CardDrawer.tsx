import { X } from "lucide-react";
import { useEffect, useId, useState } from "react";

import { LoadingPane } from "@/app/StatusPane";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { BriefTab } from "@/features/drawer/BriefTab";
import { DiffTab } from "@/features/drawer/DiffTab";
import { DrawerHeader } from "@/features/drawer/DrawerHeader";
import { DrawerTabs, type DrawerTabId } from "@/features/drawer/DrawerTabs";
import { HandoffTab } from "@/features/drawer/HandoffTab";
import { LiveLogTab } from "@/features/drawer/LiveLogTab";
import {
  useApproveCard,
  useCancelRun,
  useCardDetail,
} from "@/features/drawer/useCardDrawerData";
import { errorMessage } from "@/lib/apiClient";
import type { AgentRun, Workflow, WorkflowColumn } from "@/lib/types";

interface CardDrawerProps {
  cardId: string;
  workflow: Workflow;
  onClose: () => void;
}

function PendingHeader({ label, onClose }: { label: string; onClose: () => void }) {
  return (
    <header className="flex shrink-0 items-center justify-between border-b border-hairline bg-surface px-5 py-4">
      <span className="text-[13px] font-medium text-ink-secondary">{label}</span>
      <button
        type="button"
        onClick={onClose}
        aria-label="Close card drawer"
        className="-mr-1 rounded p-1 text-ink-muted transition-colors duration-150 ease-out hover:bg-hover hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        <X size={16} strokeWidth={1.75} aria-hidden="true" />
      </button>
    </header>
  );
}

function findActiveRun(runs: AgentRun[]): AgentRun | null {
  for (let index = runs.length - 1; index >= 0; index -= 1) {
    const run = runs[index];
    if (run !== undefined && (run.status === "PENDING" || run.status === "RUNNING")) {
      return run;
    }
  }
  return null;
}

function isApprovalColumn(column: WorkflowColumn | null, workflow: Workflow): boolean {
  if (column === null) {
    return false;
  }
  if (column.mode !== "manual" || column.initial || column.terminal) {
    return false;
  }
  const doneColumn = workflow.columns.find(
    (candidate) => candidate.id === "done" && candidate.terminal,
  );
  if (doneColumn === undefined) {
    return false;
  }
  return column.transitions.manual.includes(doneColumn.id);
}

export function CardDrawer({ cardId, workflow, onClose }: CardDrawerProps) {
  const titleId = useId();
  const detailQuery = useCardDetail(cardId);
  const cancelRun = useCancelRun(cardId);
  const approveCard = useApproveCard(cardId);
  const [activeTab, setActiveTab] = useState<DrawerTabId>("brief");
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  const card = detailQuery.data;
  const column =
    card !== undefined
      ? (workflow.columns.find((candidate) => candidate.id === card.column_id) ?? null)
      : null;
  const activeRun = card !== undefined ? findActiveRun(card.runs) : null;
  const canApprove =
    card !== undefined &&
    activeRun === null &&
    !card.is_blocked &&
    isApprovalColumn(column, workflow);

  function handleCancelRun() {
    if (activeRun === null) {
      return;
    }
    setActionError(null);
    cancelRun.mutate(activeRun.id, {
      onError: (error) => setActionError(errorMessage(error)),
    });
  }

  function handleApprove() {
    setActionError(null);
    approveCard.mutate(undefined, {
      onError: (error) => setActionError(errorMessage(error)),
    });
  }

  return (
    <>
      <button
        type="button"
        tabIndex={-1}
        aria-label="Close card drawer"
        onClick={onClose}
        className="fixed inset-0 z-40 cursor-default bg-[rgba(26,25,22,0.30)]"
      />

      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby={card !== undefined ? titleId : undefined}
        aria-label={card === undefined ? "Card details" : undefined}
        className="fixed inset-y-0 right-0 z-50 flex w-full flex-col border-l border-hairline bg-surface shadow-drawer sm:w-[min(720px,calc(100vw-32px))] lg:w-[760px]"
      >
        {card !== undefined ? (
          <>
            <DrawerHeader
              titleId={titleId}
              card={card}
              column={column}
              activeRun={activeRun}
              canApprove={canApprove}
              cancelPending={cancelRun.isPending}
              approvePending={approveCard.isPending}
              onCancelRun={handleCancelRun}
              onApprove={handleApprove}
              onClose={onClose}
            />

            {actionError !== null ? (
              <div className="shrink-0 px-5 pt-3">
                <Alert onDismiss={() => setActionError(null)}>{actionError}</Alert>
              </div>
            ) : null}

            <DrawerTabs activeTab={activeTab} onChange={setActiveTab} />

            <div className="min-h-0 flex-1 overflow-hidden">
              {activeTab === "brief" ? (
                <div
                  role="tabpanel"
                  id="drawer-panel-brief"
                  aria-labelledby="drawer-tab-brief"
                  className="h-full"
                >
                  <BriefTab card={card} column={column} workflow={workflow} />
                </div>
              ) : null}

              {activeTab === "live-log" ? (
                <div
                  role="tabpanel"
                  id="drawer-panel-live-log"
                  aria-labelledby="drawer-tab-live-log"
                  className="h-full"
                >
                  <LiveLogTab cardId={cardId} runs={card.runs} />
                </div>
              ) : null}

              {activeTab === "diff" ? (
                <div
                  role="tabpanel"
                  id="drawer-panel-diff"
                  aria-labelledby="drawer-tab-diff"
                  className="h-full"
                >
                  <DiffTab cardId={cardId} active={activeRun !== null} />
                </div>
              ) : null}

              {activeTab === "handoff" ? (
                <div
                  role="tabpanel"
                  id="drawer-panel-handoff"
                  aria-labelledby="drawer-tab-handoff"
                  className="h-full"
                >
                  <HandoffTab handoffs={card.handoffs} />
                </div>
              ) : null}
            </div>
          </>
        ) : detailQuery.isError ? (
          <>
            <PendingHeader label="Card detail" onClose={onClose} />
            <div className="space-y-3 px-5 py-4">
              <Alert>{errorMessage(detailQuery.error)}</Alert>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  void detailQuery.refetch();
                }}
              >
                Retry
              </Button>
            </div>
          </>
        ) : (
          <>
            <PendingHeader label="Loading card" onClose={onClose} />
            <div className="min-h-0 flex-1">
              <LoadingPane label="Loading card detail" />
            </div>
          </>
        )}
      </aside>
    </>
  );
}
