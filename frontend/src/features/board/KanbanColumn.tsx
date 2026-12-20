import type { DragEvent } from "react";

import { CardTile } from "@/features/board/CardTile";
import { cx } from "@/lib/cx";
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

  return (
    <section
      aria-label={column.label}
      onDragOver={(event) => onDragOver(event, column.id)}
      onDrop={(event) => onDrop(event, column.id)}
      className={cx(
        "flex h-full w-[280px] shrink-0 flex-col rounded-lg border bg-column transition-colors duration-150 ease-out",
        highlighted ? "border-accent" : "border-hairline",
      )}
    >
      <header className="flex items-center justify-between gap-2 px-3 py-2.5">
        <h2 className="truncate text-[13px] font-semibold uppercase tracking-[0.04em] text-ink-secondary">
          {column.label}
        </h2>
        <span className="font-mono text-xs tabular-nums text-ink-muted">{cards.length}</span>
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
          <p className="px-2 py-6 text-center text-xs text-ink-muted">No cards</p>
        ) : null}
      </div>
    </section>
  );
}
