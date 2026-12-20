import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/apiClient";
import type { CreateProjectPayload, Project } from "@/lib/types";

const projectsKey = ["projects"] as const;

export function useProjects() {
  return useQuery({
    queryKey: projectsKey,
    queryFn: () => api.get<Project[]>("/api/projects"),
  });
}

export function useCreateProject() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CreateProjectPayload) => api.post<Project>("/api/projects", payload),
    onSuccess: (project) => {
      queryClient.setQueryData<Project[]>(projectsKey, (current) =>
        current ? [...current, project] : [project],
      );
      void queryClient.invalidateQueries({ queryKey: projectsKey });
    },
  });
}
