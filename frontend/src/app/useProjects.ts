import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/apiClient";
import type { CreateProjectPayload, Project, ProjectDirectory } from "@/lib/types";

const projectsKey = ["projects"] as const;
const projectDirectoriesKey = ["projectDirectories"] as const;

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

export function useProjectDirectories() {
  return useQuery({
    queryKey: projectDirectoriesKey,
    queryFn: () => api.get<ProjectDirectory[]>("/api/projects/directories"),
  });
}

export function useInitProjectGit() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (path: string) =>
      api.post<ProjectDirectory>("/api/projects/directories/init-git", { path }),
    onSuccess: (updated) => {
      queryClient.setQueryData<ProjectDirectory[]>(projectDirectoriesKey, (current) =>
        current
          ? current.map((directory) => (directory.path === updated.path ? updated : directory))
          : [updated],
      );
      void queryClient.invalidateQueries({ queryKey: projectDirectoriesKey });
    },
  });
}
