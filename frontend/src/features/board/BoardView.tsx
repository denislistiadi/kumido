import { useState } from "react";
import { toast } from "sonner";

import { Alert } from "@/components/ui/alert";
import { KanbanBoard } from "@/features/board/KanbanBoard";
import { useBoardData } from "@/features/board/useBoardData";
import { CardDrawer } from "@/features/drawer/CardDrawer";
import { errorMessage } from "@/lib/apiClient";
import { ErrorPane, LoadingPane } from "@/app/StatusPane";

interface BoardViewProps {
  projectId: string;
  selectedCardId: string | null;
  onSelectCard: (cardId: string) => void;
  onCloseCard: () => void;
}

export function BoardView({
  projectId,
  selectedCardId,
  onSelectCard,
  onCloseCard,
}: BoardViewProps) {
  const { workflowQuery, cardsQuery, moveMutation } = useBoardData(projectId);
  const [moveError, setMoveError] = useState<string | null>(null);

  const workflow = workflowQuery.data;
  const cards = cardsQuery.data;

  if (workflow === undefined || cards === undefined) {
    if (workflowQuery.isError) {
      return (
        <ErrorPane
          message={errorMessage(workflowQuery.error)}
          onRetry={() => {
            void workflowQuery.refetch();
          }}
        />
      );
    }
    if (cardsQuery.isError) {
      return (
        <ErrorPane
          message={errorMessage(cardsQuery.error)}
          onRetry={() => {
            void cardsQuery.refetch();
          }}
        />
      );
    }
    return <LoadingPane label="Loading board" />;
  }

  function handleMoveCard(cardId: string, columnId: string) {
    setMoveError(null);
    moveMutation.mutate(
      { cardId, columnId },
      {
        onError: (error) => {
          const message = errorMessage(error);
          setMoveError(message);
          toast.error(message);
        },
      },
    );
  }

  const movingCardId = moveMutation.isPending ? (moveMutation.variables?.cardId ?? null) : null;

  return (
    <div className="flex h-full flex-col">
      {moveError ? (
        <div className="px-4 pt-3">
          <Alert onDismiss={() => setMoveError(null)}>{moveError}</Alert>
        </div>
      ) : null}
      <div className="min-h-0 flex-1">
        <KanbanBoard
          workflow={workflow}
          cards={cards}
          selectedCardId={selectedCardId}
          movingCardId={movingCardId}
          onSelectCard={onSelectCard}
          onMoveCard={handleMoveCard}
        />
      </div>

      {selectedCardId !== null ? (
        <CardDrawer
          key={selectedCardId}
          cardId={selectedCardId}
          workflow={workflow}
          onClose={onCloseCard}
        />
      ) : null}
    </div>
  );
}
