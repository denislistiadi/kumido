import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  defaultKeyboardCoordinateGetter,
  pointerWithin,
  rectIntersection,
  useSensor,
  useSensors,
  type Announcements,
  type ClientRect,
  type CollisionDetection,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
  type KeyboardCoordinateGetter,
} from "@dnd-kit/core";
import { useState } from "react";

import { CardDragPreview } from "@/features/board/CardTile";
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
  const [overColumnId, setOverColumnId] = useState<string | null>(null);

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

  function findCard(cardId: string): CardSummary | null {
    return cards.find((card) => card.id === cardId) ?? null;
  }

  const collisionDetection: CollisionDetection = (args) => {
    const activeCard = findCard(String(args.active.id));
    const activeColumn =
      activeCard === null
        ? null
        : (workflow.columns.find((column) => column.id === activeCard.column_id) ?? null);
    const allowed = new Set<string>(activeColumn?.transitions.manual ?? []);
    const droppableContainers = args.droppableContainers.filter((container) =>
      allowed.has(String(container.id)),
    );
    if (droppableContainers.length === 0) {
      return [];
    }
    const pointerCollisions = pointerWithin({ ...args, droppableContainers });
    if (pointerCollisions.length > 0) {
      return pointerCollisions;
    }
    return rectIntersection({ ...args, droppableContainers });
  };

  const columnKeyboardCoordinateGetter: KeyboardCoordinateGetter = (
    event,
    { active, currentCoordinates, context },
  ) => {
    if (event.code !== "ArrowRight" && event.code !== "ArrowLeft") {
      return defaultKeyboardCoordinateGetter(event, { active, currentCoordinates, context });
    }
    const activeCard = findCard(String(active));
    if (activeCard === null) {
      return undefined;
    }
    const activeColumn = workflow.columns.find((column) => column.id === activeCard.column_id);
    if (activeColumn === undefined) {
      return undefined;
    }
    const collisionRect = context.collisionRect;
    if (collisionRect === null) {
      return undefined;
    }
    const allowed = new Set<string>(activeColumn.transitions.manual);
    const direction = event.code === "ArrowRight" ? 1 : -1;
    const currentCenterX = currentCoordinates.x + collisionRect.width / 2;
    const candidates: Array<{ rect: ClientRect; delta: number }> = [];

    for (const column of workflow.columns) {
      if (!allowed.has(column.id)) {
        continue;
      }
      const rect = context.droppableRects.get(column.id);
      if (rect === undefined) {
        continue;
      }
      const delta = rect.left + rect.width / 2 - currentCenterX;
      if (direction === 1 ? delta <= 8 : delta >= -8) {
        continue;
      }
      candidates.push({ rect, delta });
    }

    candidates.sort((a, b) => Math.abs(a.delta) - Math.abs(b.delta));
    const next = candidates[0];
    if (next === undefined) {
      return undefined;
    }
    return {
      x: next.rect.left + (next.rect.width - collisionRect.width) / 2,
      y: currentCoordinates.y,
    };
  };

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: columnKeyboardCoordinateGetter }),
  );

  const announcements: Announcements = {
    onDragStart({ active }) {
      const card = findCard(String(active.id));
      if (card === null) {
        return undefined;
      }
      return `Picked up card ${card.code}. Use left and right arrow keys to choose a valid column, Space or Enter to drop, or Escape to cancel.`;
    },
    onDragOver({ active, over }) {
      if (over === null) {
        return undefined;
      }
      const card = findCard(String(active.id));
      const column = workflow.columns.find((candidate) => candidate.id === String(over.id));
      if (card === null || column === undefined) {
        return undefined;
      }
      return `Card ${card.code} is over column ${column.label}.`;
    },
    onDragEnd({ active, over }) {
      const card = findCard(String(active.id));
      if (card === null) {
        return undefined;
      }
      if (over === null) {
        return `Dropped card ${card.code}.`;
      }
      const column = workflow.columns.find((candidate) => candidate.id === String(over.id));
      return column === undefined
        ? `Dropped card ${card.code}.`
        : `Dropped card ${card.code} into column ${column.label}.`;
    },
    onDragCancel({ active }) {
      const card = findCard(String(active.id));
      return card === null ? "Cancelled drag." : `Cancelled dragging card ${card.code}.`;
    },
  };

  function handleDragStart(event: DragStartEvent) {
    setDraggingCardId(String(event.active.id));
    setOverColumnId(null);
  }

  function handleDragOver(event: DragOverEvent) {
    setOverColumnId(event.over === null ? null : String(event.over.id));
  }

  function handleDragEnd(event: DragEndEvent) {
    const cardId = String(event.active.id);
    const targetColumnId = event.over === null ? null : String(event.over.id);
    setDraggingCardId(null);
    setOverColumnId(null);
    if (targetColumnId === null) {
      return;
    }
    const card = findCard(cardId);
    if (card === null) {
      return;
    }
    const column = workflow.columns.find((candidate) => candidate.id === card.column_id);
    if (column === undefined || !column.transitions.manual.includes(targetColumnId)) {
      return;
    }
    if (targetColumnId === card.column_id) {
      return;
    }
    onMoveCard(cardId, targetColumnId);
  }

  function handleDragCancel() {
    setDraggingCardId(null);
    setOverColumnId(null);
  }

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={collisionDetection}
      accessibility={{
        announcements,
        screenReaderInstructions: {
          draggable:
            "To pick up a card, press Space or Enter. While dragging, use the left and right arrow keys to move between valid columns. Press Space or Enter to drop, or Escape to cancel.",
        },
      }}
      onDragStart={handleDragStart}
      onDragOver={handleDragOver}
      onDragEnd={handleDragEnd}
      onDragCancel={handleDragCancel}
    >
      <div className="scroll-slim flex h-full gap-3 overflow-x-auto px-4 py-4">
        {workflow.columns.map((column) => {
          const targetColumns = column.transitions.manual.flatMap((targetId) => {
            const target = workflow.columns.find((candidate) => candidate.id === targetId);
            return target ? [target] : [];
          });
          const isDropTarget =
            draggingCardId !== null &&
            overColumnId === column.id &&
            allowedTargets.has(column.id);
          return (
            <KanbanColumn
              key={column.id}
              column={column}
              cards={cardsByColumn.get(column.id) ?? []}
              targetColumns={targetColumns}
              selectedCardId={selectedCardId}
              movingCardId={movingCardId}
              isDropTarget={isDropTarget}
              onSelectCard={onSelectCard}
              onMoveCard={onMoveCard}
            />
          );
        })}
      </div>

      <DragOverlay
        dropAnimation={{ duration: 140, easing: "ease-out" }}
        className="cursor-grabbing"
      >
        {draggingCard !== null && sourceColumn !== null ? (
          <CardDragPreview card={draggingCard} column={sourceColumn} />
        ) : null}
      </DragOverlay>
    </DndContext>
  );
}
