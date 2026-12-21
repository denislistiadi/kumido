import { useDraggable } from "@dnd-kit/core";
import { useCallback, useEffect, useRef } from "react";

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
  moving: boolean;
  onSelect: (cardId: string) => void;
  onMove: (cardId: string, columnId: string) => void;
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
  moving,
  onSelect,
  onMove,
}: CardTileProps) {
  const status = deriveCardStatus(card, column);
  const role = activeRole(card, column);
  // Blocked cards stay movable as long as their column exposes manual
  // recovery transitions (e.g. blocked -> backlog/coding/qa_review).
  const canMove = targetColumns.length > 0;

  const { attributes, listeners, setNodeRef, setActivatorNodeRef, isDragging } = useDraggable({
    id: card.id,
    data: { cardId: card.id, columnId: card.column_id },
    disabled: !canMove || moving,
  });

  const setCardRef = useCallback(
    (node: HTMLElement | null) => {
      setNodeRef(node);
      setActivatorNodeRef(node);
    },
    [setNodeRef, setActivatorNodeRef],
  );

  const wasDraggingRef = useRef(false);

  useEffect(() => {
    if (isDragging) {
      wasDraggingRef.current = true;
      return;
    }
    if (!wasDraggingRef.current) {
      return;
    }
    const timeout = window.setTimeout(() => {
      wasDraggingRef.current = false;
    }, 80);
    return () => window.clearTimeout(timeout);
  }, [isDragging]);

  function handleSelect() {
    if (isDragging || wasDraggingRef.current) {
      return;
    }
    onSelect(card.id);
  }

  return (
    <article
      ref={setCardRef}
      {...attributes}
      {...(canMove && !moving ? listeners : {})}
      className={cn(
        "group rounded-lg border bg-card transition-colors duration-150 ease-out focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring",
        selected ? "border-primary" : "border-border hover:border-strong",
        canMove && !moving ? "touch-none" : null,
        isDragging ? "opacity-40" : null,
        moving ? "opacity-70" : null,
      )}
    >
      <button
        type="button"
        aria-current={selected ? "true" : undefined}
        onClick={handleSelect}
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

export function CardDragPreview({
  card,
  column,
}: {
  card: CardSummary;
  column: WorkflowColumn;
}) {
  const status = deriveCardStatus(card, column);
  const role = activeRole(card, column);

  return (
    <article className="w-[296px] cursor-grabbing rounded-lg border border-primary bg-card px-3 py-2.5 shadow-drag">
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-xs font-medium tabular-nums text-ink-secondary">
          {card.code}
        </span>
        {status ? <Badge variant={statusVariants[status]}>{status}</Badge> : null}
      </div>
      <p className="mt-1.5 line-clamp-2 text-sm font-medium leading-snug text-ink">{card.title}</p>
      <div className="mt-2 flex min-h-5 items-center gap-2">
        {role ? <span className="truncate font-mono text-xs text-ink-muted">{role}</span> : null}
        {card.retry_count > 0 ? (
          <span className="font-mono text-xs tabular-nums text-status-running-fg">
            retry {card.retry_count}
          </span>
        ) : null}
      </div>
    </article>
  );
}
