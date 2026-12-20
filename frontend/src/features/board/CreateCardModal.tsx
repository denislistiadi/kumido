import { useId, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { Alert } from "@/components/ui/alert";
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
import { Textarea } from "@/components/ui/textarea";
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
        onSuccess: (card) => {
          toast.success(`Card ${card.code} created`);
          onClose();
        },
        onError: (mutationError) => setError(errorMessage(mutationError)),
      },
    );
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <DialogContent description="Add a new card to the project backlog.">
        <DialogHeader>
          <DialogTitle>New card</DialogTitle>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
          <DialogBody className="space-y-4">
            {error ? <Alert>{error}</Alert> : null}

            <div className="space-y-1.5">
              <Label htmlFor={titleId}>Title</Label>
              <Input
                id={titleId}
                value={title}
                autoFocus
                maxLength={200}
                onChange={(event) => setTitle(event.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor={briefId}>Brief</Label>
              <Textarea
                id={briefId}
                value={brief}
                rows={4}
                onChange={(event) => setBrief(event.target.value)}
              />
              <p className="text-xs leading-relaxed text-ink-muted">
                Context and scope for the agent run.
              </p>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor={criteriaId}>Acceptance criteria</Label>
              <Textarea
                id={criteriaId}
                value={criteria}
                rows={3}
                onChange={(event) => setCriteria(event.target.value)}
              />
              <p className="text-xs leading-relaxed text-ink-muted">One item per line.</p>
            </div>
          </DialogBody>

          <DialogFooter>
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
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
