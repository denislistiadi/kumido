import { Check, Folder, GitBranch, Loader2, RefreshCw } from "lucide-react";
import { useId, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { useCreateProject, useInitProjectGit, useProjectDirectories } from "@/app/useProjects";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ScrollArea } from "@/components/ui/scroll-area";
import { errorMessage } from "@/lib/apiClient";
import { slugify } from "@/lib/formatters";
import type { Project, ProjectDirectory } from "@/lib/types";
import { cn } from "@/lib/utils";

interface CreateProjectModalProps {
  onClose: () => void;
  onCreated: (project: Project) => void;
}

function isDirectoryReady(directory: ProjectDirectory | null): directory is ProjectDirectory {
  return directory !== null && directory.is_git_repo && directory.has_commits;
}

export function CreateProjectModal({ onClose, onCreated }: CreateProjectModalProps) {
  const createProject = useCreateProject();
  const directoriesQuery = useProjectDirectories();
  const initGit = useInitProjectGit();
  const nameId = useId();
  const slugId = useId();
  const defaultBranchId = useId();
  const prefixId = useId();
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugEdited, setSlugEdited] = useState(false);
  const [defaultBranch, setDefaultBranch] = useState("main");
  const [defaultBranchEdited, setDefaultBranchEdited] = useState(false);
  const [cardPrefix, setCardPrefix] = useState("KMD");
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const directories = directoriesQuery.data ?? [];
  const selectedDirectory =
    directories.find((directory) => directory.path === selectedPath) ?? null;
  const selectedReady = isDirectoryReady(selectedDirectory);

  function handleNameChange(value: string) {
    setName(value);
    if (!slugEdited) {
      setSlug(slugify(value));
    }
  }

  function selectDirectory(directory: ProjectDirectory) {
    setSelectedPath(directory.path);
    setName(directory.name);
    setSlug(slugify(directory.name));
    setSlugEdited(false);
    setDefaultBranch(directory.default_branch ?? "main");
    setDefaultBranchEdited(false);
    setError(null);
  }

  function handleInitGit(directory: ProjectDirectory) {
    setError(null);
    initGit.mutate(directory.path, {
      onSuccess: (updated) => {
        toast.success(
          directory.is_git_repo ? "Initial commit created" : "Git repository initialized",
          { description: updated.path },
        );
        if (selectedPath === updated.path && !defaultBranchEdited) {
          setDefaultBranch(updated.default_branch ?? "main");
        }
      },
      onError: (mutationError) => {
        const message = errorMessage(mutationError);
        setError(message);
        toast.error(message);
      },
    });
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalizedName = name.trim();
    const normalizedSlug = slug.trim();
    const normalizedBranch = defaultBranch.trim();
    if (!isDirectoryReady(selectedDirectory)) {
      setError("Select a project folder that is a Git repository with at least one commit.");
      return;
    }
    if (
      normalizedName.length === 0 ||
      normalizedSlug.length === 0 ||
      normalizedBranch.length === 0
    ) {
      setError("Name, slug, and default branch are required.");
      return;
    }

    setError(null);
    createProject.mutate(
      {
        name: normalizedName,
        slug: normalizedSlug,
        repo_url: selectedDirectory.path,
        card_prefix: cardPrefix.trim().length > 0 ? cardPrefix.trim() : "KMD",
        default_branch: normalizedBranch,
        workflow_name: "engineering",
      },
      {
        onSuccess: onCreated,
        onError: (mutationError) => setError(errorMessage(mutationError)),
      },
    );
  }

  const canSubmit =
    !createProject.isPending &&
    selectedReady &&
    name.trim().length > 0 &&
    slug.trim().length > 0 &&
    defaultBranch.trim().length > 0;

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <DialogContent description="Register a local project folder for Kumido to track.">
        <DialogHeader>
          <DialogTitle>New project</DialogTitle>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
          <DialogBody className="space-y-4">
            {error ? <Alert>{error}</Alert> : null}

            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <Label>Project folder</Label>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => {
                    void directoriesQuery.refetch();
                  }}
                  disabled={directoriesQuery.isFetching}
                  aria-label="Refresh folders"
                  title="Refresh folders"
                >
                  <RefreshCw
                    size={14}
                    strokeWidth={1.75}
                    aria-hidden="true"
                    className={cn(directoriesQuery.isFetching && "animate-spin")}
                  />
                </Button>
              </div>

              <div className="overflow-hidden rounded-md border border-border bg-surface">
                {directoriesQuery.isPending ? (
                  <p className="flex items-center gap-2 px-3 py-4 text-xs text-ink-secondary">
                    <Loader2
                      size={14}
                      strokeWidth={1.75}
                      className="animate-spin"
                      aria-hidden="true"
                    />
                    Loading folders
                  </p>
                ) : null}

                {directoriesQuery.isError ? (
                  <div className="space-y-2 p-3">
                    <Alert>{errorMessage(directoriesQuery.error)}</Alert>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={() => {
                        void directoriesQuery.refetch();
                      }}
                    >
                      Retry
                    </Button>
                  </div>
                ) : null}

                {directoriesQuery.isSuccess && directories.length === 0 ? (
                  <div className="px-4 py-5 text-center">
                    <Folder
                      size={18}
                      strokeWidth={1.75}
                      aria-hidden="true"
                      className="mx-auto text-ink-muted"
                    />
                    <p className="mt-2 text-sm font-medium text-ink">No project folders found</p>
                    <p className="mt-1 text-xs leading-relaxed text-ink-secondary">
                      Create a folder directly under PROJECTS_ROOT (mounted at /projects in
                      Docker), then refresh the list.
                    </p>
                  </div>
                ) : null}

                {directories.length > 0 ? (
                  <ScrollArea className="h-48">
                    <ul className="divide-y divide-border">
                      {directories.map((directory) => {
                        const selected = directory.path === selectedPath;
                        const needsInit = !directory.is_git_repo || !directory.has_commits;
                        const initPending =
                          initGit.isPending && initGit.variables === directory.path;
                        return (
                          <li
                            key={directory.path}
                            className={cn(
                              "flex items-center gap-1 px-1.5 py-1",
                              selected && "bg-accent",
                            )}
                          >
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              aria-pressed={selected}
                              onClick={() => selectDirectory(directory)}
                              className="h-auto min-w-0 flex-1 flex-col items-stretch justify-start gap-1 whitespace-normal px-2 py-1.5 text-left"
                            >
                              <span className="flex w-full min-w-0 items-center gap-2">
                                <Folder
                                  size={14}
                                  strokeWidth={1.75}
                                  aria-hidden="true"
                                  className="shrink-0 text-ink-muted"
                                />
                                <span className="min-w-0 flex-1 truncate text-sm font-medium text-ink">
                                  {directory.name}
                                </span>
                                {selected ? (
                                  <Check
                                    size={14}
                                    strokeWidth={1.75}
                                    aria-hidden="true"
                                    className="shrink-0 text-primary"
                                  />
                                ) : null}
                              </span>
                              <span className="flex w-full flex-wrap items-center gap-1.5 pl-6">
                                <span className="max-w-full truncate font-mono text-[11px] tabular-nums text-ink-muted">
                                  {directory.path}
                                </span>
                                {directory.is_git_repo ? (
                                  <Badge variant="ready">
                                    Git: {directory.default_branch ?? "main"}
                                  </Badge>
                                ) : null}
                                {!directory.is_git_repo ? (
                                  <Badge variant="neutral">No Git</Badge>
                                ) : null}
                                {directory.is_git_repo && !directory.has_commits ? (
                                  <Badge variant="neutral">No commits</Badge>
                                ) : null}
                                {directory.is_dirty ? <Badge variant="blocked">Dirty</Badge> : null}
                              </span>
                            </Button>

                            {needsInit ? (
                              <Button
                                type="button"
                                variant="secondary"
                                size="sm"
                                disabled={initPending}
                                onClick={() => handleInitGit(directory)}
                                aria-label={
                                  directory.is_git_repo
                                    ? `Create initial commit in ${directory.name}`
                                    : `Initialize Git in ${directory.name}`
                                }
                                className="shrink-0"
                              >
                                {initPending ? (
                                  <Loader2
                                    size={12}
                                    strokeWidth={1.75}
                                    className="animate-spin"
                                    aria-hidden="true"
                                  />
                                ) : (
                                  <GitBranch
                                    size={12}
                                    strokeWidth={1.75}
                                    aria-hidden="true"
                                  />
                                )}
                                {directory.is_git_repo ? "Init Commit" : "Init Git"}
                              </Button>
                            ) : null}
                          </li>
                        );
                      })}
                    </ul>
                  </ScrollArea>
                ) : null}
              </div>

              {selectedDirectory !== null && !selectedReady ? (
                <p className="text-xs leading-relaxed text-ink-secondary">
                  Initialize Git and create an initial commit before creating the project.
                </p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor={nameId}>Name</Label>
              <Input
                id={nameId}
                value={name}
                autoFocus
                maxLength={120}
                onChange={(event) => handleNameChange(event.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor={slugId}>Slug</Label>
              <Input
                id={slugId}
                value={slug}
                maxLength={64}
                onChange={(event) => {
                  setSlugEdited(true);
                  setSlug(event.target.value);
                }}
              />
              <p className="text-xs leading-relaxed text-ink-muted">
                Lowercase letters, numbers, and hyphens.
              </p>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor={defaultBranchId}>Default branch</Label>
              <Input
                id={defaultBranchId}
                value={defaultBranch}
                maxLength={128}
                onChange={(event) => {
                  setDefaultBranchEdited(true);
                  setDefaultBranch(event.target.value);
                }}
              />
              <p className="text-xs leading-relaxed text-ink-muted">
                Card branches are created from this branch.
              </p>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor={prefixId}>Card prefix</Label>
              <Input
                id={prefixId}
                value={cardPrefix}
                maxLength={12}
                onChange={(event) => setCardPrefix(event.target.value)}
              />
              <p className="text-xs leading-relaxed text-ink-muted">
                Cards use the engineering workflow.
              </p>
            </div>
          </DialogBody>

          <DialogFooter>
            <Button variant="secondary" onClick={onClose} disabled={createProject.isPending}>
              Cancel
            </Button>
            <Button type="submit" disabled={!canSubmit}>
              {createProject.isPending ? "Creating" : "Create project"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
