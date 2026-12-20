import type { DragEvent } from "react";

import { CardTile } from "@/features/board/CardTile";
import { cn } from "@/lib/utils";
import type { CardSummary, WorkflowColumn } from "@/lib/types";

interface KanbanColumnProps {
  column: WorkflowColumn;
  cards: CardSummary[];
  targetColumns: WorkflowColumn[];
  selectedCardId: string | null;
  draggingCardId: string | null;
  movingCardId: string | null;
  dropAllowed: boolean;
  isDropTarget: boolean;
  onSelectCard: (cardId: string) => void;
  onMoveCard: (cardId: string, columnId: string) => void;
  onDragStart: (event: DragEvent<HTMLElement>, cardId: string) => void;
  onDragEnd: () => void;
  onDragOver: (event: DragEvent<HTMLElement>, columnId: string) => void;
  onDrop: (event: DragEvent<HTMLElement>, columnId: string) => void;
}

export function KanbanColumn({
  column,
  cards,
  targetColumns,
  selectedCardId,
  draggingCardId,
  movingCardId,
  dropAllowed,
  isDropTarget,
  onSelectCard,
  onMoveCard,
  onDragStart,
  onDragEnd,
  onDragOver,
  onDrop,
}: KanbanColumnProps) {
  const highlighted = dropAllowed && isDropTarget;
  const modeLabel = column.mode === "agent" ? `@${column.agent ?? "agent"}` : "manual";

  return (
    <section
      aria-label={column.label}
      onDragOver={(event) => onDragOver(event, column.id)}
      onDrop={(event) => onDrop(event, column.id)}
      className={cn(
        "flex h-full w-[312px] shrink-0 flex-col rounded-lg border transition-colors duration-150 ease-out",
        highlighted ? "border-primary bg-accent" : "border-border bg-column",
      )}
    >
      <header className="flex items-start justify-between gap-2 px-3 pb-2 pt-2.5">
        <div className="min-w-0">
          <h2 className="truncate text-[13px] font-semibold uppercase tracking-[0.04em] text-ink-secondary">
            {column.label}
          </h2>
          <p className="mt-0.5 truncate font-mono text-[11px] text-ink-muted">{modeLabel}</p>
        </div>
        <span className="rounded border border-border bg-card px-1.5 py-0.5 font-mono text-xs tabular-nums leading-none text-ink-secondary">
          {cards.length}
        </span>
      </header>

      <div className="scroll-slim min-h-0 flex-1 space-y-2 overflow-y-auto px-2 pb-2">
        {cards.map((card) => (
          <CardTile
            key={card.id}
            card={card}
            column={column}
            targetColumns={targetColumns}
            selected={selectedCardId === card.id}
            dragging={draggingCardId === card.id}
            moving={movingCardId === card.id}
            onSelect={onSelectCard}
            onMove={onMoveCard}
            onDragStart={onDragStart}
            onDragEnd={onDragEnd}
          />
        ))}
        {cards.length === 0 ? (
          <p className="px-2 py-7 text-center text-xs text-ink-muted">No cards in this column</p>
        ) : null}
      </div>
    </section>
  );
}
