import { ListPlus, LogOut, Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import type { Project } from "@/lib/types";

interface TopBarProps {
  projects: Project[];
  activeProjectId: string | null;
  logoutPending: boolean;
  onProjectChange: (projectId: string) => void;
  onNewProject: () => void;
  onNewCard: () => void;
  onPlanFeature: () => void;
  onLogout: () => void;
}

export function TopBar({
  projects,
  activeProjectId,
  logoutPending,
  onProjectChange,
  onNewProject,
  onNewCard,
  onPlanFeature,
  onLogout,
}: TopBarProps) {
  return (
    <header className="flex h-14 shrink-0 items-center gap-3 border-b border-border bg-card px-4">
      <span className="text-[15px] font-semibold tracking-[-0.015em] text-ink">Kumido</span>
      <Separator orientation="vertical" className="h-4" />

      <Select
        value={activeProjectId ?? undefined}
        onValueChange={(value) => {
          if (value === "__new__") {
            onNewProject();
            return;
          }
          onProjectChange(value);
        }}
      >
        <SelectTrigger aria-label="Project" className="h-8 w-56 text-[13px]">
          <SelectValue placeholder="No projects" />
        </SelectTrigger>
        <SelectContent className="w-56">
          {projects.length > 0 ? (
            <SelectGroup>
              <SelectLabel>Projects</SelectLabel>
              {projects.map((project) => (
                <SelectItem key={project.id} value={project.id}>
                  {project.name}
                </SelectItem>
              ))}
            </SelectGroup>
          ) : null}
          {projects.length > 0 ? <SelectSeparator /> : null}
          <SelectItem value="__new__" className="text-ink-secondary">
            New project…
          </SelectItem>
        </SelectContent>
      </Select>

      <div className="ml-auto flex items-center gap-2">
        <Button
          size="sm"
          variant="secondary"
          onClick={onPlanFeature}
          disabled={activeProjectId === null}
        >
          <ListPlus size={14} strokeWidth={1.75} aria-hidden="true" />
          Plan Feature
        </Button>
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
