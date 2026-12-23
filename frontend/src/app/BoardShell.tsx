import { Plus } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { CreateProjectModal } from "@/app/CreateProjectModal";
import { ErrorPane, LoadingPane } from "@/app/StatusPane";
import { TopBar } from "@/app/TopBar";
import { useProjects } from "@/app/useProjects";
import { useSearchParam } from "@/app/useSearchParam";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useLogout } from "@/features/auth/useAuth";
import { BoardView } from "@/features/board/BoardView";
import { CreateCardModal } from "@/features/board/CreateCardModal";
import { PlannerWorkspace } from "@/features/planner/PlannerWorkspace";
import { errorMessage } from "@/lib/apiClient";
import type { Project } from "@/lib/types";

export function BoardShell() {
  const projectsQuery = useProjects();
  const logout = useLogout();
  const [projectParam, setProjectParam] = useSearchParam("project");
  const [cardParam, setCardParam] = useSearchParam("card");
  const [planParam, setPlanParam] = useSearchParam("plan");
  const [createCardOpen, setCreateCardOpen] = useState(false);
  const [createProjectOpen, setCreateProjectOpen] = useState(false);
  const [plannerOpen, setPlannerOpen] = useState(false);
  const autoOpenedProjectModal = useRef(false);

  const projects = projectsQuery.data ?? [];
  const activeProject = projects.find((project) => project.id === projectParam) ?? projects[0] ?? null;

  useEffect(() => {
    if (activeProject !== null && projectParam !== activeProject.id) {
      setProjectParam(activeProject.id);
    }
  }, [activeProject, projectParam, setProjectParam]);

  useEffect(() => {
    if (projectsQuery.isSuccess && projects.length === 0 && !autoOpenedProjectModal.current) {
      autoOpenedProjectModal.current = true;
      setCreateProjectOpen(true);
    }
  }, [projects.length, projectsQuery.isSuccess]);

  function handleProjectChange(projectId: string) {
    setProjectParam(projectId);
    setCardParam(null);
    setPlanParam(null);
    setPlannerOpen(false);
    setCreateCardOpen(false);
  }

  function handleProjectCreated(project: Project) {
    setProjectParam(project.id);
    setCardParam(null);
    setPlanParam(null);
    setPlannerOpen(false);
    setCreateProjectOpen(false);
  }

  function handleClosePlanner() {
    setPlannerOpen(false);
    setPlanParam(null);
  }

  const plannerVisible = plannerOpen || planParam !== null;

  const handleCloseCard = useCallback(() => {
    setCardParam(null);
  }, [setCardParam]);

  return (
    <div className="flex h-full flex-col overflow-hidden bg-canvas">
      <TopBar
        projects={projects}
        activeProjectId={activeProject?.id ?? null}
        logoutPending={logout.isPending}
        onProjectChange={handleProjectChange}
        onNewProject={() => setCreateProjectOpen(true)}
        onNewCard={() => setCreateCardOpen(true)}
        onPlanFeature={() => setPlannerOpen(true)}
        onLogout={() => logout.mutate()}
      />

      {logout.isError ? (
        <div className="px-4 pt-3">
          <Alert onDismiss={() => logout.reset()}>{errorMessage(logout.error)}</Alert>
        </div>
      ) : null}

      <main className="flex min-h-0 flex-1 flex-col">
        {projectsQuery.isPending ? <LoadingPane label="Loading projects" /> : null}

        {projectsQuery.isError ? (
          <ErrorPane
            message={errorMessage(projectsQuery.error)}
            onRetry={() => {
              void projectsQuery.refetch();
            }}
          />
        ) : null}

        {projectsQuery.isSuccess && activeProject === null ? (
          <div className="flex h-full items-center justify-center px-6">
            <div className="max-w-sm text-center">
              <p className="text-sm font-medium text-ink">No projects registered</p>
              <p className="mt-1 text-xs leading-relaxed text-ink-secondary">
                Register a repository to start the board. New cards enter the workflow initial
                column.
              </p>
              <Button
                size="sm"
                className="mt-4"
                onClick={() => setCreateProjectOpen(true)}
              >
                <Plus size={14} strokeWidth={1.75} aria-hidden="true" />
                Create project
              </Button>
            </div>
          </div>
        ) : null}

        {activeProject !== null ? (
          <div className="min-h-0 flex-1">
            <BoardView
              key={activeProject.id}
              projectId={activeProject.id}
              selectedCardId={cardParam}
              onSelectCard={(cardId) => setCardParam(cardId)}
              onCloseCard={handleCloseCard}
            />
          </div>
        ) : null}
      </main>

      {createCardOpen && activeProject !== null ? (
        <CreateCardModal
          projectId={activeProject.id}
          onClose={() => setCreateCardOpen(false)}
        />
      ) : null}

      {activeProject !== null && plannerVisible ? (
        <PlannerWorkspace
          key={activeProject.id}
          projectId={activeProject.id}
          open={plannerVisible}
          selectedPlanId={planParam}
          onSelectPlan={setPlanParam}
          onClose={handleClosePlanner}
        />
      ) : null}

      {createProjectOpen ? (
        <CreateProjectModal
          onClose={() => setCreateProjectOpen(false)}
          onCreated={handleProjectCreated}
        />
      ) : null}
    </div>
  );
}
