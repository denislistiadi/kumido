import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/apiClient";
import type { AgentRun, ApproveMode, Card, CardDetail, CardDiff } from "@/lib/types";

function hasActiveRun(detail: CardDetail | undefined): boolean {
  const status = detail?.latest_run?.status;
  return status === "PENDING" || status === "RUNNING";
}

export function useCardDetail(cardId: string) {
  return useQuery<CardDetail>({
    queryKey: ["cardDetail", cardId],
    queryFn: () => api.get<CardDetail>(`/api/cards/${encodeURIComponent(cardId)}`),
    refetchInterval: (query) => (hasActiveRun(query.state.data) ? 3000 : false),
  });
}

export function useCardDiff(cardId: string, active: boolean) {
  return useQuery<CardDiff>({
    queryKey: ["cardDiff", cardId],
    queryFn: () => api.get<CardDiff>(`/api/cards/${encodeURIComponent(cardId)}/diff`),
    refetchOnMount: "always",
    refetchInterval: active ? 3000 : false,
  });
}

export function useCancelRun(cardId: string) {
  const queryClient = useQueryClient();

  return useMutation<AgentRun, Error, string>({
    mutationFn: (runId) =>
      api.post<AgentRun>(`/api/runs/${encodeURIComponent(runId)}/cancel`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["cardDetail", cardId] });
      void queryClient.invalidateQueries({ queryKey: ["cards"] });
    },
  });
}

export function useApproveCard(cardId: string) {
  const queryClient = useQueryClient();

  return useMutation<Card, Error, ApproveMode>({
    mutationFn: (mode) =>
      api.post<Card>(`/api/cards/${encodeURIComponent(cardId)}/approve`, { mode }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["cardDetail", cardId] });
      void queryClient.invalidateQueries({ queryKey: ["cards"] });
      void queryClient.invalidateQueries({ queryKey: ["cardDiff", cardId] });
    },
  });
}
