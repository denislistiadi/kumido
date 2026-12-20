import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api } from "@/lib/apiClient";
import type { AdminUser } from "@/lib/types";

const meKey = ["auth", "me"] as const;

interface LoginPayload {
  email: string;
  password: string;
}

export function useAuth() {
  return useQuery<AdminUser | null>({
    queryKey: meKey,
    queryFn: async () => {
      try {
        return await api.get<AdminUser>("/api/auth/me");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          return null;
        }
        throw error;
      }
    },
    retry: false,
    staleTime: 60_000,
  });
}

export function useLogin() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: LoginPayload) => api.post<AdminUser>("/api/auth/login", payload),
    onSuccess: (admin) => {
      queryClient.setQueryData<AdminUser | null>(meKey, admin);
    },
  });
}

export function useLogout() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => api.postNoContent("/api/auth/logout"),
    onSuccess: () => {
      queryClient.setQueryData<AdminUser | null>(meKey, null);
      queryClient.removeQueries({ queryKey: ["cards"] });
      queryClient.removeQueries({ queryKey: ["workflow"] });
      queryClient.removeQueries({ queryKey: ["projects"] });
    },
  });
}
