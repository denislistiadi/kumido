import { useState, type DragEvent } from "react";

import { KanbanColumn } from "@/features/board/KanbanColumn";
import type { CardSummary, Workflow } from "@/lib/types";

interface KanbanBoardProps {
  workflow: Workflow;
  cards: CardSummary[];
  selectedCardId: string | null;
  movingCardId: string | null;
  onSelectCard: (cardId: string) => void;
  onMoveCard: (cardId: string, columnId: string) => void;
}

function groupByColumn(cards: CardSummary[]): Map<string, CardSummary[]> {
  const grouped = new Map<string, CardSummary[]>();
  for (const card of cards) {
    const bucket = grouped.get(card.column_id);
    if (bucket) {
      bucket.push(card);
    } else {
      grouped.set(card.column_id, [card]);
    }
  }
  return grouped;
}

export function KanbanBoard({
  workflow,
  cards,
  selectedCardId,
  movingCardId,
  onSelectCard,
  onMoveCard,
}: KanbanBoardProps) {
  const [draggingCardId, setDraggingCardId] = useState<string | null>(null);
  const [dropColumnId, setDropColumnId] = useState<string | null>(null);

  const draggingCard =
    draggingCardId === null
      ? null
      : (cards.find((card) => card.id === draggingCardId) ?? null);
  const sourceColumn =
    draggingCard === null
      ? null
      : (workflow.columns.find((column) => column.id === draggingCard.column_id) ?? null);
  const allowedTargets = new Set<string>(sourceColumn?.transitions.manual ?? []);
  const cardsByColumn = groupByColumn(cards);

  function handleDragStart(event: DragEvent<HTMLElement>, cardId: string) {
    setDraggingCardId(cardId);
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", cardId);
  }

  function handleDragEnd() {
    setDraggingCardId(null);
    setDropColumnId(null);
  }

  function handleColumnDragOver(event: DragEvent<HTMLElement>, columnId: string) {
    if (!allowedTargets.has(columnId)) {
      if (dropColumnId !== null) {
        setDropColumnId(null);
      }
      return;
    }
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    setDropColumnId(columnId);
  }

  function handleColumnDrop(event: DragEvent<HTMLElement>, columnId: string) {
    event.preventDefault();
    const cardId = draggingCardId ?? event.dataTransfer.getData("text/plain");
    const card = cardId.length > 0 ? (cards.find((item) => item.id === cardId) ?? null) : null;
    const column =
      card === null
        ? null
        : (workflow.columns.find((item) => item.id === card.column_id) ?? null);
    const allowed = column?.transitions.manual.includes(columnId) ?? false;

    handleDragEnd();
    if (card !== null && allowed) {
      onMoveCard(card.id, columnId);
    }
  }

  return (
    <div className="scroll-slim flex h-full gap-3 overflow-x-auto px-4 py-4">
      {workflow.columns.map((column) => {
        const targetColumns = column.transitions.manual.flatMap((targetId) => {
          const target = workflow.columns.find((candidate) => candidate.id === targetId);
          return target ? [target] : [];
        });
        return (
          <KanbanColumn
            key={column.id}
            column={column}
            cards={cardsByColumn.get(column.id) ?? []}
            targetColumns={targetColumns}
            selectedCardId={selectedCardId}
            draggingCardId={draggingCardId}
            movingCardId={movingCardId}
            dropAllowed={allowedTargets.has(column.id)}
            isDropTarget={dropColumnId === column.id}
            onSelectCard={onSelectCard}
            onMoveCard={onMoveCard}
            onDragStart={handleDragStart}
            onDragEnd={handleDragEnd}
            onDragOver={handleColumnDragOver}
            onDrop={handleColumnDrop}
          />
        );
      })}
    </div>
  );
}
