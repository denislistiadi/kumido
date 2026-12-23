import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/apiClient";
import type { Card, Plan, PlanDraftCardPayload } from "@/lib/types";

export function plansKey(projectId: string) {
  return ["plans", projectId] as const;
}

export function planKey(planId: string) {
  return ["plan", planId] as const;
}

export function usePlans(projectId: string) {
  return useQuery<Plan[]>({
    queryKey: plansKey(projectId),
    queryFn: () => api.get<Plan[]>(`/api/projects/${projectId}/plans`),
    refetchInterval: (query) =>
      query.state.data?.some((plan) => plan.status === "DRAFTING") ? 2000 : false,
  });
}

export function usePlan(planId: string | null) {
  return useQuery<Plan>({
    queryKey: planKey(planId ?? "none"),
    queryFn: () => api.get<Plan>(`/api/plans/${planId}`),
    enabled: planId !== null,
    refetchOnWindowFocus: false,
    refetchInterval: (query) =>
      query.state.data?.status === "DRAFTING" ? 3000 : false,
  });
}

export function useCreatePlan(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation<Plan, Error, string>({
    mutationFn: (prompt) =>
      api.post<Plan>(`/api/projects/${projectId}/plans`, { prompt }),
    onSuccess: (plan) => {
      queryClient.setQueryData(planKey(plan.id), plan);
      void queryClient.invalidateQueries({ queryKey: plansKey(projectId) });
    },
  });
}

export function useUpdatePlanDraft(projectId: string, planId: string) {
  const queryClient = useQueryClient();
  return useMutation<Plan, Error, PlanDraftCardPayload[]>({
    mutationFn: (draftCards) =>
      api.patch<Plan>(`/api/plans/${planId}`, { draft_cards: draftCards }),
    onSuccess: (plan) => {
      queryClient.setQueryData(planKey(planId), plan);
      void queryClient.invalidateQueries({ queryKey: plansKey(projectId) });
    },
  });
}

export function useRevisePlan(projectId: string, planId: string) {
  const queryClient = useQueryClient();
  return useMutation<Plan, Error, string | undefined>({
    mutationFn: (feedback) =>
      api.post<Plan>(`/api/plans/${planId}/revise`, {
        feedback: feedback ?? null,
      }),
    onSuccess: (plan) => {
      queryClient.setQueryData(planKey(planId), plan);
      void queryClient.invalidateQueries({ queryKey: plansKey(projectId) });
    },
  });
}

export function useApprovePlan(projectId: string, planId: string) {
  const queryClient = useQueryClient();
  return useMutation<Card[], Error, void>({
    mutationFn: () => api.post<Card[]>(`/api/plans/${planId}/approve`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["cards", projectId] });
      void queryClient.invalidateQueries({ queryKey: plansKey(projectId) });
      void queryClient.invalidateQueries({ queryKey: planKey(planId) });
    },
  });
}

export function useDiscardPlan(projectId: string, planId: string) {
  const queryClient = useQueryClient();
  return useMutation<Plan, Error, void>({
    mutationFn: () => api.post<Plan>(`/api/plans/${planId}/discard`),
    onSuccess: (plan) => {
      queryClient.setQueryData(planKey(planId), plan);
      void queryClient.invalidateQueries({ queryKey: plansKey(projectId) });
    },
  });
}
