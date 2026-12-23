import { Badge, type BadgeProps } from "@/components/ui/badge";
import type { PlanStatus } from "@/lib/types";

const statusVariant: Record<PlanStatus, BadgeProps["variant"]> = {
  DRAFTING: "running",
  READY_FOR_REVIEW: "review",
  APPROVED: "ready",
  FAILED: "blocked",
  DISCARDED: "neutral",
};

const statusLabel: Record<PlanStatus, string> = {
  DRAFTING: "Drafting",
  READY_FOR_REVIEW: "Ready for review",
  APPROVED: "Approved",
  FAILED: "Failed",
  DISCARDED: "Discarded",
};

export function PlanStatusBadge({ status }: { status: PlanStatus }) {
  return <Badge variant={statusVariant[status]}>{statusLabel[status]}</Badge>;
}
