import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/apiClient";
import type { Card, CardSummary, CreateCardPayload, Workflow } from "@/lib/types";

function cardsKey(projectId: string | null) {
  return ["cards", projectId] as const;
}

interface MoveVariables {
  cardId: string;
  columnId: string;
}

interface MoveContext {
  previous: CardSummary[] | undefined;
}

export function useBoardData(projectId: string) {
  const queryClient = useQueryClient();

  const workflowQuery = useQuery<Workflow>({
    queryKey: ["workflow", projectId],
    queryFn: () => api.get<Workflow>(`/api/projects/${projectId}/workflow`),
  });

  const workflow = workflowQuery.data;

  const cardsQuery = useQuery<CardSummary[]>({
    queryKey: cardsKey(projectId),
    queryFn: () => api.get<CardSummary[]>(`/api/cards?project_id=${encodeURIComponent(projectId)}`),
    refetchInterval: (query) => {
      const cards = query.state.data;
      if (cards === undefined || workflow === undefined) {
        return false;
      }
      const agentColumns = new Set(
        workflow.columns.filter((column) => column.mode === "agent").map((column) => column.id),
      );
      const active = cards.some((card) => {
        const runStatus = card.latest_run?.status;
        return (
          runStatus === "RUNNING" ||
          runStatus === "PENDING" ||
          agentColumns.has(card.column_id)
        );
      });
      return active ? 3000 : false;
    },
  });

  const moveMutation = useMutation<Card, Error, MoveVariables, MoveContext>({
    mutationFn: ({ cardId, columnId }) =>
      api.post<Card>(`/api/cards/${cardId}/move`, { column_id: columnId }),
    onMutate: async ({ cardId, columnId }) => {
      await queryClient.cancelQueries({ queryKey: cardsKey(projectId) });
      const previous = queryClient.getQueryData<CardSummary[]>(cardsKey(projectId));
      queryClient.setQueryData<CardSummary[]>(cardsKey(projectId), (current) =>
        current?.map((card) =>
          card.id === cardId ? { ...card, column_id: columnId } : card,
        ),
      );
      return { previous };
    },
    onError: (_error, _variables, context) => {
      if (context?.previous !== undefined) {
        queryClient.setQueryData<CardSummary[]>(cardsKey(projectId), context.previous);
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: cardsKey(projectId) });
    },
  });

  return { workflowQuery, cardsQuery, moveMutation };
}

export function useCreateCard(projectId: string) {
  const queryClient = useQueryClient();

  return useMutation<Card, Error, CreateCardPayload>({
    mutationFn: (payload) => api.post<Card>("/api/cards", payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: cardsKey(projectId) });
    },
  });
}
