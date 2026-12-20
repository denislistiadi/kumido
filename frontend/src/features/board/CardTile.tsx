import type { DragEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { activeRole, deriveCardStatus, type CardStatus } from "@/features/board/cardStatus";
import { MoveMenu } from "@/features/board/MoveMenu";
import { cn } from "@/lib/utils";
import type { CardSummary, WorkflowColumn } from "@/lib/types";

interface CardTileProps {
  card: CardSummary;
  column: WorkflowColumn;
  targetColumns: WorkflowColumn[];
  selected: boolean;
  dragging: boolean;
  moving: boolean;
  onSelect: (cardId: string) => void;
  onMove: (cardId: string, columnId: string) => void;
  onDragStart: (event: DragEvent<HTMLElement>, cardId: string) => void;
  onDragEnd: () => void;
}

const statusVariants: Record<CardStatus, "running" | "blocked" | "ready"> = {
  RUNNING: "running",
  BLOCKED: "blocked",
  READY: "ready",
};

export function CardTile({
  card,
  column,
  targetColumns,
  selected,
  dragging,
  moving,
  onSelect,
  onMove,
  onDragStart,
  onDragEnd,
}: CardTileProps) {
  const status = deriveCardStatus(card, column);
  const role = activeRole(card, column);
  const canMove = targetColumns.length > 0 && !card.is_blocked;

  return (
    <article
      draggable={!moving}
      onDragStart={(event) => onDragStart(event, card.id)}
      onDragEnd={onDragEnd}
      className={cn(
        "group rounded-lg border bg-card transition-colors duration-150 ease-out",
        selected ? "border-primary" : "border-border hover:border-strong",
        dragging ? "opacity-60 shadow-quiet" : null,
        moving ? "opacity-70" : null,
      )}
    >
      <button
        type="button"
        aria-current={selected ? "true" : undefined}
        onClick={() => onSelect(card.id)}
        className="block w-full rounded-t-lg px-3 pb-1.5 pt-2.5 text-left focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
      >
        <span className="flex items-center justify-between gap-2">
          <span className="font-mono text-xs font-medium tabular-nums text-ink-secondary">
            {card.code}
          </span>
          {status ? <Badge variant={statusVariants[status]}>{status}</Badge> : null}
        </span>
        <span className="mt-1.5 line-clamp-2 block text-sm font-medium leading-snug text-ink">
          {card.title}
        </span>
      </button>

      <div className="flex min-h-5 items-center justify-between gap-2 px-3 pb-2">
        <span className="flex min-w-0 items-center gap-2">
          {role ? (
            <span className="truncate font-mono text-xs text-ink-muted">{role}</span>
          ) : null}
          {card.retry_count > 0 ? (
            <span className="font-mono text-xs tabular-nums text-status-running-fg">
              retry {card.retry_count}
            </span>
          ) : null}
        </span>
        {canMove ? (
          <MoveMenu targets={targetColumns} onMove={(columnId) => onMove(card.id, columnId)} />
        ) : null}
      </div>
    </article>
  );
}
