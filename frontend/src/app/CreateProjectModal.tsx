import { useId, useState, type FormEvent } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { useCreateProject } from "@/app/useProjects";
import { errorMessage } from "@/lib/apiClient";
import { slugify } from "@/lib/formatters";
import type { Project } from "@/lib/types";

interface CreateProjectModalProps {
  onClose: () => void;
  onCreated: (project: Project) => void;
}

export function CreateProjectModal({ onClose, onCreated }: CreateProjectModalProps) {
  const createProject = useCreateProject();
  const nameId = useId();
  const slugId = useId();
  const repoUrlId = useId();
  const prefixId = useId();
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugEdited, setSlugEdited] = useState(false);
  const [repoUrl, setRepoUrl] = useState("");
  const [cardPrefix, setCardPrefix] = useState("KMD");
  const [error, setError] = useState<string | null>(null);

  function handleNameChange(value: string) {
    setName(value);
    if (!slugEdited) {
      setSlug(slugify(value));
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalizedName = name.trim();
    const normalizedSlug = slug.trim();
    const normalizedRepoUrl = repoUrl.trim();
    if (
      normalizedName.length === 0 ||
      normalizedSlug.length === 0 ||
      normalizedRepoUrl.length === 0
    ) {
      setError("Name, slug, and repository URL are required.");
      return;
    }

    setError(null);
    createProject.mutate(
      {
        name: normalizedName,
        slug: normalizedSlug,
        repo_url: normalizedRepoUrl,
        card_prefix: cardPrefix.trim().length > 0 ? cardPrefix.trim() : "KMD",
        default_branch: "main",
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
    name.trim().length > 0 &&
    slug.trim().length > 0 &&
    repoUrl.trim().length > 0;

  return (
    <Modal title="New project" onClose={onClose}>
      <form onSubmit={handleSubmit} className="space-y-4">
        {error ? <Alert>{error}</Alert> : null}

        <Field label="Name" htmlFor={nameId}>
          <Input
            id={nameId}
            value={name}
            autoFocus
            maxLength={120}
            onChange={(event) => handleNameChange(event.target.value)}
          />
        </Field>

        <Field label="Slug" htmlFor={slugId} hint="Lowercase letters, numbers, and hyphens.">
          <Input
            id={slugId}
            value={slug}
            maxLength={64}
            onChange={(event) => {
              setSlugEdited(true);
              setSlug(event.target.value);
            }}
          />
        </Field>

        <Field label="Repository URL" htmlFor={repoUrlId}>
          <Input
            id={repoUrlId}
            value={repoUrl}
            placeholder="https://github.com/org/repo.git"
            onChange={(event) => setRepoUrl(event.target.value)}
          />
        </Field>

        <Field
          label="Card prefix"
          htmlFor={prefixId}
          hint="Cards use the engineering workflow on branch main."
        >
          <Input
            id={prefixId}
            value={cardPrefix}
            maxLength={12}
            onChange={(event) => setCardPrefix(event.target.value)}
          />
        </Field>

        <div className="flex justify-end gap-2 pt-1">
          <Button variant="secondary" onClick={onClose} disabled={createProject.isPending}>
            Cancel
          </Button>
          <Button type="submit" disabled={!canSubmit}>
            {createProject.isPending ? "Creating" : "Create project"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
