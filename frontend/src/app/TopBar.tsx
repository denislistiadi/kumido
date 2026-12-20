import { LogOut, Plus } from "lucide-react";

import { Button } from "@/components/ui/Button";
import type { Project } from "@/lib/types";

interface TopBarProps {
  projects: Project[];
  activeProjectId: string | null;
  logoutPending: boolean;
  onProjectChange: (projectId: string) => void;
  onNewProject: () => void;
  onNewCard: () => void;
  onLogout: () => void;
}

export function TopBar({
  projects,
  activeProjectId,
  logoutPending,
  onProjectChange,
  onNewProject,
  onNewCard,
  onLogout,
}: TopBarProps) {
  return (
    <header className="flex h-[52px] shrink-0 items-center gap-3 border-b border-hairline bg-surface px-4">
      <span className="text-[15px] font-semibold tracking-[-0.015em] text-ink">Kumido</span>
      <span className="h-4 w-px bg-hairline" aria-hidden="true" />

      <select
        aria-label="Project"
        value={activeProjectId ?? ""}
        onChange={(event) => {
          const value = event.target.value;
          if (value === "__new__") {
            onNewProject();
          } else if (value.length > 0) {
            onProjectChange(value);
          }
        }}
        className="h-8 w-52 rounded-md border border-hairline bg-surface px-2 text-[13px] text-ink transition-colors duration-150 ease-out focus:border-accent focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        {projects.length === 0 ? <option value="">No projects</option> : null}
        {projects.map((project) => (
          <option key={project.id} value={project.id}>
            {project.name}
          </option>
        ))}
        <option value="__new__">New project…</option>
      </select>

      <div className="ml-auto flex items-center gap-2">
        <Button size="sm" onClick={onNewCard} disabled={activeProjectId === null}>
          <Plus size={14} strokeWidth={1.75} aria-hidden="true" />
          New Card
        </Button>
        <Button size="sm" variant="ghost" onClick={onLogout} disabled={logoutPending}>
          <LogOut size={14} strokeWidth={1.75} aria-hidden="true" />
          Log out
        </Button>
      </div>
    </header>
  );
}
