import type { CardSummary, WorkflowColumn } from "@/lib/types";

export type CardStatus = "RUNNING" | "BLOCKED" | "READY";

export function deriveCardStatus(
  card: CardSummary,
  column: WorkflowColumn | null,
): CardStatus | null {
  const runStatus = card.latest_run?.status;
  const deadEndManualColumn =
    column !== null &&
    column.mode === "manual" &&
    !column.initial &&
    !column.terminal &&
    column.transitions.manual.length === 0;

  if (card.is_blocked || deadEndManualColumn) {
    return "BLOCKED";
  }

  if (runStatus === "RUNNING" || runStatus === "PENDING") {
    return "RUNNING";
  }

  if (
    column !== null &&
    column.mode === "manual" &&
    !column.initial &&
    !column.terminal &&
    column.transitions.manual.length > 0
  ) {
    return "READY";
  }

  return null;
}

export function activeRole(card: CardSummary, column: WorkflowColumn | null): string | null {
  const run = card.latest_run;
  if (run && (run.status === "RUNNING" || run.status === "PENDING")) {
    return run.role_id;
  }
  if (column?.agent) {
    return column.agent;
  }
  return run?.role_id ?? null;
}
