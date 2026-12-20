import { useId, useState, type FormEvent } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { Textarea } from "@/components/ui/Textarea";
import { useCreateCard } from "@/features/board/useBoardData";
import { errorMessage } from "@/lib/apiClient";
import { parseLineList } from "@/lib/formatters";

interface CreateCardModalProps {
  projectId: string;
  onClose: () => void;
}

export function CreateCardModal({ projectId, onClose }: CreateCardModalProps) {
  const createCard = useCreateCard(projectId);
  const titleId = useId();
  const briefId = useId();
  const criteriaId = useId();
  const [title, setTitle] = useState("");
  const [brief, setBrief] = useState("");
  const [criteria, setCriteria] = useState("");
  const [error, setError] = useState<string | null>(null);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalizedTitle = title.trim();
    const normalizedBrief = brief.trim();
    if (normalizedTitle.length === 0 || normalizedBrief.length === 0) {
      setError("Title and brief are required.");
      return;
    }

    setError(null);
    createCard.mutate(
      {
        project_id: projectId,
        title: normalizedTitle,
        brief: normalizedBrief,
        acceptance_criteria: parseLineList(criteria),
      },
      {
        onSuccess: onClose,
        onError: (mutationError) => setError(errorMessage(mutationError)),
      },
    );
  }

  return (
    <Modal title="New card" onClose={onClose}>
      <form onSubmit={handleSubmit} className="space-y-4">
        {error ? <Alert>{error}</Alert> : null}

        <Field label="Title" htmlFor={titleId}>
          <Input
            id={titleId}
            value={title}
            autoFocus
            maxLength={200}
            onChange={(event) => setTitle(event.target.value)}
          />
        </Field>

        <Field label="Brief" htmlFor={briefId} hint="Context and scope for the agent run.">
          <Textarea
            id={briefId}
            value={brief}
            rows={4}
            onChange={(event) => setBrief(event.target.value)}
          />
        </Field>

        <Field label="Acceptance criteria" htmlFor={criteriaId} hint="One item per line.">
          <Textarea
            id={criteriaId}
            value={criteria}
            rows={3}
            onChange={(event) => setCriteria(event.target.value)}
          />
        </Field>

        <div className="flex justify-end gap-2 pt-1">
          <Button variant="secondary" onClick={onClose} disabled={createCard.isPending}>
            Cancel
          </Button>
          <Button
            type="submit"
            disabled={
              createCard.isPending || title.trim().length === 0 || brief.trim().length === 0
            }
          >
            {createCard.isPending ? "Creating" : "Create card"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
