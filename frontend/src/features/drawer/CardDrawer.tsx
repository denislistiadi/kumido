import { X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { LoadingPane } from "@/app/StatusPane";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BriefTab } from "@/features/drawer/BriefTab";
import { DiffTab } from "@/features/drawer/DiffTab";
import { DrawerHeader } from "@/features/drawer/DrawerHeader";
import { HandoffTab } from "@/features/drawer/HandoffTab";
import { LiveLogTab } from "@/features/drawer/LiveLogTab";
import {
  useApproveCard,
  useCancelRun,
  useCardDetail,
} from "@/features/drawer/useCardDrawerData";
import { errorMessage } from "@/lib/apiClient";
import type { AgentRun, ApproveMode, Workflow, WorkflowColumn } from "@/lib/types";

interface CardDrawerProps {
  cardId: string;
  workflow: Workflow;
  onClose: () => void;
}

type DrawerTabId = "brief" | "live-log" | "diff" | "handoff";

const drawerTabs: ReadonlyArray<{ id: DrawerTabId; label: string }> = [
  { id: "brief", label: "Brief" },
  { id: "live-log", label: "Live Log" },
  { id: "diff", label: "Git Diff" },
  { id: "handoff", label: "Handoff" },
];

function isDrawerTabId(value: string): value is DrawerTabId {
  return drawerTabs.some((tab) => tab.id === value);
}

function PendingHeader({ label, onClose }: { label: string; onClose: () => void }) {
  return (
    <header className="flex shrink-0 items-center justify-between bg-card px-5 pb-3 pt-4">
      <SheetTitle className="text-[13px] font-medium text-ink-secondary">{label}</SheetTitle>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        onClick={onClose}
        aria-label="Close card drawer"
        className="-mr-1"
      >
        <X size={16} strokeWidth={1.75} aria-hidden="true" />
      </Button>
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
  const detailQuery = useCardDetail(cardId);
  const cancelRun = useCancelRun(cardId);
  const approveCard = useApproveCard(cardId);
  const [activeTab, setActiveTab] = useState<DrawerTabId>("brief");
  const [actionError, setActionError] = useState<string | null>(null);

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
      onSuccess: () => toast.success("Run stop requested"),
      onError: (error) => {
        const message = errorMessage(error);
        setActionError(message);
        toast.error(message);
      },
    });
  }

  function handleApprove(mode: ApproveMode) {
    setActionError(null);
    approveCard.mutate(mode, {
      onSuccess: () => {
        toast.success(
          mode === "merge"
            ? "Card approved and merged into default branch"
            : "Card approved with branch kept",
        );
      },
      onError: (error) => {
        const message = errorMessage(error);
        setActionError(message);
        toast.error(message);
      },
    });
  }

  return (
    <Sheet
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <SheetContent side="right" className="gap-0 p-0 sm:max-w-[740px]">
        <SheetDescription className="sr-only">
          Card brief, live run log, git diff, and handoff history.
        </SheetDescription>

        {card !== undefined ? (
          <>
            <DrawerHeader
              card={card}
              column={column}
              activeRun={activeRun}
              canApprove={canApprove}
              cancelPending={cancelRun.isPending}
              approvePending={approveCard.isPending}
              approvingMode={approveCard.isPending ? approveCard.variables : null}
              onCancelRun={handleCancelRun}
              onApprove={handleApprove}
              onClose={onClose}
            />
            <Separator />

            {actionError !== null ? (
              <div className="shrink-0 px-5 pt-3">
                <Alert onDismiss={() => setActionError(null)}>{actionError}</Alert>
              </div>
            ) : null}

            <Tabs
              value={activeTab}
              onValueChange={(value) => {
                if (isDrawerTabId(value)) {
                  setActiveTab(value);
                }
              }}
              className="flex min-h-0 flex-1 flex-col"
            >
              <TabsList
                aria-label="Card sections"
                className="w-full shrink-0 justify-start border-b border-border px-5"
              >
                {drawerTabs.map((tab) => (
                  <TabsTrigger key={tab.id} value={tab.id}>
                    {tab.label}
                  </TabsTrigger>
                ))}
              </TabsList>

              <div className="min-h-0 flex-1 overflow-hidden">
                <TabsContent value="brief" className="h-full">
                  <BriefTab card={card} column={column} workflow={workflow} />
                </TabsContent>
                <TabsContent value="live-log" className="h-full">
                  <LiveLogTab cardId={cardId} runs={card.runs} />
                </TabsContent>
                <TabsContent value="diff" className="h-full">
                  <DiffTab
                    cardId={cardId}
                    branchName={card.branch_name}
                    active={activeRun !== null}
                  />
                </TabsContent>
                <TabsContent value="handoff" className="h-full">
                  <HandoffTab handoffs={card.handoffs} />
                </TabsContent>
              </div>
            </Tabs>
          </>
        ) : detailQuery.isError ? (
          <>
            <PendingHeader label="Card detail" onClose={onClose} />
            <Separator />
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
            <Separator />
            <div className="min-h-0 flex-1">
              <LoadingPane label="Loading card detail" />
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}
