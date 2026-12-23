import {
  ArrowDown,
  ArrowUp,
  Check,
  Loader2,
  Plus,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { useEffect, useId, useState } from "react";
import { toast } from "sonner";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { PlanLiveLog, PlanLogSnapshot } from "@/features/planner/PlanLogView";
import { PlanStatusBadge } from "@/features/planner/PlanStatusBadge";
import {
  useApprovePlan,
  useDiscardPlan,
  useRevisePlan,
  useUpdatePlanDraft,
} from "@/features/planner/usePlannerData";
import { errorMessage } from "@/lib/apiClient";
import { formatTimestamp, parseLineList } from "@/lib/formatters";
import type { Plan, PlanDraftCard, PlanDraftCardPayload } from "@/lib/types";
import { cn } from "@/lib/utils";

interface PlanDetailProps {
  projectId: string;
  plan: Plan;
}

interface DraftEdit {
  key: string;
  id?: string;
  title: string;
  brief: string;
  criteriaText: string;
  filesText: string;
  selected: boolean;
}

function toDraftEdits(cards: PlanDraftCard[]): DraftEdit[] {
  return [...cards]
    .sort((left, right) => left.order - right.order)
    .map((card) => ({
      key: card.id,
      id: card.id,
      title: card.title,
      brief: card.brief,
      criteriaText: card.acceptance_criteria.join("\n"),
      filesText: card.target_files.join("\n"),
      selected: card.selected,
    }));
}

function toDraftPayload(drafts: DraftEdit[]): PlanDraftCardPayload[] {
  return drafts.map((draft, index) => ({
    ...(draft.id !== undefined ? { id: draft.id } : {}),
    title: draft.title.trim(),
    brief: draft.brief.trim(),
    acceptance_criteria: parseLineList(draft.criteriaText),
    target_files: parseLineList(draft.filesText),
    selected: draft.selected,
    order: index + 1,
  }));
}

export function PlanDetail({ projectId, plan }: PlanDetailProps) {
  const feedbackId = useId();
  const [drafts, setDrafts] = useState<DraftEdit[]>(() => toDraftEdits(plan.draft_cards));
  const [dirty, setDirty] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const updateDraft = useUpdatePlanDraft(projectId, plan.id);
  const revisePlan = useRevisePlan(projectId, plan.id);
  const approvePlan = useApprovePlan(projectId, plan.id);
  const discardPlan = useDiscardPlan(projectId, plan.id);
  const busy =
    updateDraft.isPending ||
    revisePlan.isPending ||
    approvePlan.isPending ||
    discardPlan.isPending;

  useEffect(() => {
    if (plan.status === "READY_FOR_REVIEW") {
      setDrafts(toDraftEdits(plan.draft_cards));
      setDirty(false);
    }
  }, [plan.id, plan.status, plan.updated_at]);

  function updateCard(index: number, patch: Partial<DraftEdit>) {
    setDrafts((current) =>
      current.map((draft, draftIndex) =>
        draftIndex === index ? { ...draft, ...patch } : draft,
      ),
    );
    setDirty(true);
  }

  function addCard() {
    setDrafts((current) => [
      ...current,
      {
        key: crypto.randomUUID(),
        title: "",
        brief: "",
        criteriaText: "",
        filesText: "",
        selected: true,
      },
    ]);
    setDirty(true);
  }

  function removeCard(index: number) {
    setDrafts((current) => current.filter((_, draftIndex) => draftIndex !== index));
    setDirty(true);
  }

  function moveCard(index: number, direction: -1 | 1) {
    const target = index + direction;
    if (target < 0 || target >= drafts.length) {
      return;
    }
    setDrafts((current) => {
      const next = [...current];
      const [moved] = next.splice(index, 1);
      if (moved === undefined) {
        return current;
      }
      next.splice(target, 0, moved);
      return next;
    });
    setDirty(true);
  }

  async function saveDraftsIfDirty(): Promise<boolean> {
    if (!dirty) {
      return true;
    }
    if (drafts.some((draft) => draft.title.trim().length === 0 || draft.brief.trim().length === 0)) {
      const message = "Every draft card needs a title and brief.";
      setActionError(message);
      toast.error(message);
      return false;
    }
    try {
      await updateDraft.mutateAsync(toDraftPayload(drafts));
      setDirty(false);
      setActionError(null);
      return true;
    } catch (error) {
      const message = errorMessage(error);
      setActionError(message);
      toast.error(message);
      return false;
    }
  }

  async function handleSaveDrafts() {
    if (await saveDraftsIfDirty()) {
      toast.success("Draft cards saved");
    }
  }

  async function handleRevise() {
    const normalizedFeedback = feedback.trim();
    if (normalizedFeedback.length === 0) {
      setActionError("Feedback is required before requesting a revision.");
      return;
    }
    if (!(await saveDraftsIfDirty())) {
      return;
    }
    try {
      await revisePlan.mutateAsync(normalizedFeedback);
      setFeedback("");
      setActionError(null);
      toast.success("Revision requested");
    } catch (error) {
      const message = errorMessage(error);
      setActionError(message);
      toast.error(message);
    }
  }

  async function handleRetry() {
    try {
      await revisePlan.mutateAsync(undefined);
      setActionError(null);
      toast.success("Planner retry started");
    } catch (error) {
      const message = errorMessage(error);
      setActionError(message);
      toast.error(message);
    }
  }

  async function handleApprove() {
    if (!(await saveDraftsIfDirty())) {
      return;
    }
    try {
      const created = await approvePlan.mutateAsync();
      setActionError(null);
      toast.success(`Added ${created.length} ${created.length === 1 ? "card" : "cards"} to backlog`);
    } catch (error) {
      const message = errorMessage(error);
      setActionError(message);
      toast.error(message);
    }
  }

  async function handleDiscard() {
    try {
      await discardPlan.mutateAsync();
      setActionError(null);
      toast.success("Plan discarded");
    } catch (error) {
      const message = errorMessage(error);
      setActionError(message);
      toast.error(message);
    }
  }

  const selectedCount = drafts.filter((draft) => draft.selected).length;
  const sortedPlanCards = [...plan.draft_cards].sort((left, right) => left.order - right.order);

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="shrink-0 border-b border-border px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <PlanStatusBadge status={plan.status} />
          <span className="font-mono text-[11px] tabular-nums text-ink-muted">
            rev {plan.revision_count}
          </span>
          <span className="font-mono text-[11px] tabular-nums text-ink-muted">
            {formatTimestamp(plan.updated_at ?? plan.created_at)}
          </span>
        </div>
        <p className="mt-1.5 line-clamp-2 text-sm font-medium leading-snug text-ink" title={plan.prompt}>
          {plan.prompt}
        </p>
      </div>

      {plan.status === "DRAFTING" ? (
        <div className="flex min-h-0 flex-1 flex-col">
          <PlanLiveLog planId={plan.id} projectId={projectId} />
        </div>
      ) : null}

      {plan.status === "READY_FOR_REVIEW" ? (
        <div className="flex min-h-0 flex-1 flex-col">
          <div className="scroll-slim min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4">
            {actionError ? (
              <Alert onDismiss={() => setActionError(null)}>{actionError}</Alert>
            ) : null}

            <section>
              <h3 className="text-[11px] font-semibold uppercase tracking-[0.04em] text-ink-muted">
                Approach summary
              </h3>
              <p className="mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-ink">
                {plan.summary}
              </p>
            </section>

            {plan.feedback_history.length > 0 ? (
              <section>
                <h3 className="text-[11px] font-semibold uppercase tracking-[0.04em] text-ink-muted">
                  Revision feedback
                </h3>
                <ul className="mt-1.5 space-y-1 text-xs leading-relaxed text-ink-secondary">
                  {plan.feedback_history.map((item, index) => (
                    <li key={index} className="flex gap-2">
                      <span className="shrink-0 font-mono tabular-nums text-ink-muted">
                        {index + 1}.
                      </span>
                      <span className="min-w-0 whitespace-pre-wrap">{item}</span>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            <div className="flex items-center justify-between gap-2">
              <h3 className="text-[11px] font-semibold uppercase tracking-[0.04em] text-ink-muted">
                Draft cards{" "}
                <span className="font-mono tabular-nums">{drafts.length}</span>
              </h3>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={addCard}
                disabled={busy}
              >
                <Plus size={14} strokeWidth={1.75} aria-hidden="true" />
                Add card
              </Button>
            </div>

            {drafts.length === 0 ? (
              <p className="rounded-md border border-border bg-column px-3 py-4 text-xs leading-relaxed text-ink-secondary">
                No draft cards. Add one manually or request a revision with feedback.
              </p>
            ) : (
              <div className="space-y-3">
                {drafts.map((draft, index) => {
                  const titleId = `plan-draft-${draft.key}-title`;
                  const briefId = `plan-draft-${draft.key}-brief`;
                  const criteriaId = `plan-draft-${draft.key}-criteria`;
                  const filesId = `plan-draft-${draft.key}-files`;
                  return (
                    <div
                      key={draft.key}
                      className={cn(
                        "rounded-lg border border-border p-3 transition-colors duration-150 ease-out",
                        draft.selected ? "bg-surface" : "bg-column",
                      )}
                    >
                      <div className="flex items-start gap-2">
                        <Checkbox
                          id={`plan-draft-${draft.key}-selected`}
                          checked={draft.selected}
                          disabled={busy}
                          onCheckedChange={(checked) =>
                            updateCard(index, { selected: checked === true })
                          }
                          aria-label={`Include draft card ${index + 1}`}
                          className="mt-2"
                        />
                        <span className="mt-1.5 w-5 shrink-0 font-mono text-[11px] tabular-nums text-ink-muted">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                        <div className="min-w-0 flex-1 space-y-2">
                          <div className="space-y-1">
                            <Label htmlFor={titleId} className="sr-only">
                              Draft card title
                            </Label>
                            <Input
                              id={titleId}
                              value={draft.title}
                              placeholder="Task title"
                              disabled={busy}
                              maxLength={200}
                              onChange={(event) =>
                                updateCard(index, { title: event.target.value })
                              }
                              className="h-8 font-medium"
                            />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor={briefId} className="sr-only">
                              Draft card brief
                            </Label>
                            <Textarea
                              id={briefId}
                              value={draft.brief}
                              rows={3}
                              placeholder="Implementation brief with concrete codebase context"
                              disabled={busy}
                              onChange={(event) =>
                                updateCard(index, { brief: event.target.value })
                              }
                              className="min-h-[68px] text-xs"
                            />
                          </div>
                          <div className="grid gap-2 sm:grid-cols-2">
                            <div className="space-y-1">
                              <Label
                                htmlFor={criteriaId}
                                className="text-[11px] text-ink-muted"
                              >
                                Acceptance criteria
                              </Label>
                              <Textarea
                                id={criteriaId}
                                value={draft.criteriaText}
                                rows={2}
                                placeholder="One item per line"
                                disabled={busy}
                                onChange={(event) =>
                                  updateCard(index, { criteriaText: event.target.value })
                                }
                                className="min-h-[56px] text-xs"
                              />
                            </div>
                            <div className="space-y-1">
                              <Label htmlFor={filesId} className="text-[11px] text-ink-muted">
                                Target files
                              </Label>
                              <Textarea
                                id={filesId}
                                value={draft.filesText}
                                rows={2}
                                placeholder="One path per line"
                                disabled={busy}
                                onChange={(event) =>
                                  updateCard(index, { filesText: event.target.value })
                                }
                                className="min-h-[56px] font-mono text-xs tabular-nums"
                              />
                            </div>
                          </div>
                        </div>
                        <div className="flex shrink-0 flex-col gap-1">
                          <Button
                            type="button"
                            size="icon-sm"
                            variant="ghost"
                            aria-label={`Move draft card ${index + 1} up`}
                            onClick={() => moveCard(index, -1)}
                            disabled={busy || index === 0}
                          >
                            <ArrowUp size={14} strokeWidth={1.75} aria-hidden="true" />
                          </Button>
                          <Button
                            type="button"
                            size="icon-sm"
                            variant="ghost"
                            aria-label={`Move draft card ${index + 1} down`}
                            onClick={() => moveCard(index, 1)}
                            disabled={busy || index === drafts.length - 1}
                          >
                            <ArrowDown size={14} strokeWidth={1.75} aria-hidden="true" />
                          </Button>
                          <Button
                            type="button"
                            size="icon-sm"
                            variant="ghost"
                            aria-label={`Delete draft card ${index + 1}`}
                            onClick={() => removeCard(index)}
                            disabled={busy}
                            className="hover:text-destructive"
                          >
                            <Trash2 size={14} strokeWidth={1.75} aria-hidden="true" />
                          </Button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="shrink-0 space-y-3 border-t border-border bg-surface px-4 py-3">
            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor={feedbackId}>Request revision</Label>
                {dirty ? (
                  <span className="text-[11px] text-ink-muted">
                    Unsaved edits are saved before revise or approve.
                  </span>
                ) : null}
              </div>
              <Textarea
                id={feedbackId}
                value={feedback}
                rows={2}
                placeholder="Describe what the planner should change in the plan."
                disabled={busy}
                onChange={(event) => setFeedback(event.target.value)}
                className="min-h-[56px] text-xs"
              />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => void handleDiscard()}
                  disabled={busy}
                >
                  Discard
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => void handleRevise()}
                  disabled={busy || feedback.trim().length === 0}
                >
                  {revisePlan.isPending ? (
                    <Loader2
                      size={14}
                      strokeWidth={1.75}
                      className="animate-spin"
                      aria-hidden="true"
                    />
                  ) : (
                    <RotateCcw size={14} strokeWidth={1.75} aria-hidden="true" />
                  )}
                  Revise plan
                </Button>
              </div>
              <div className="flex items-center gap-2">
                {dirty ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    onClick={() => void handleSaveDrafts()}
                    disabled={busy}
                  >
                    {updateDraft.isPending ? (
                      <Loader2
                        size={14}
                        strokeWidth={1.75}
                        className="animate-spin"
                        aria-hidden="true"
                      />
                    ) : null}
                    Save draft
                  </Button>
                ) : null}
                <Button
                  type="button"
                  size="sm"
                  onClick={() => void handleApprove()}
                  disabled={busy || selectedCount === 0}
                >
                  {approvePlan.isPending ? (
                    <Loader2
                      size={14}
                      strokeWidth={1.75}
                      className="animate-spin"
                      aria-hidden="true"
                    />
                  ) : (
                    <Check size={14} strokeWidth={1.75} aria-hidden="true" />
                  )}
                  Add {selectedCount} {selectedCount === 1 ? "Card" : "Cards"}
                </Button>
              </div>
            </div>
          </div>
        </div>
      ) : null}

      {plan.status === "FAILED" ? (
        <>
          <div className="scroll-slim min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4">
            {actionError ? (
              <Alert onDismiss={() => setActionError(null)}>{actionError}</Alert>
            ) : null}
            <Alert>{plan.error_message ?? "Planner failed before producing a plan."}</Alert>
            <PlanLogSnapshot logText={plan.log_text} />
          </div>
          <div className="flex shrink-0 items-center justify-between gap-2 border-t border-border bg-surface px-4 py-3">
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={() => void handleDiscard()}
              disabled={busy}
            >
              Discard
            </Button>
            <Button
              type="button"
              size="sm"
              onClick={() => void handleRetry()}
              disabled={busy}
            >
              {revisePlan.isPending ? (
                <Loader2
                  size={14}
                  strokeWidth={1.75}
                  className="animate-spin"
                  aria-hidden="true"
                />
              ) : (
                <RotateCcw size={14} strokeWidth={1.75} aria-hidden="true" />
              )}
              Retry planner
            </Button>
          </div>
        </>
      ) : null}

      {plan.status === "APPROVED" || plan.status === "DISCARDED" ? (
        <div className="scroll-slim min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4">
          {actionError ? (
            <Alert onDismiss={() => setActionError(null)}>{actionError}</Alert>
          ) : null}
          <p className="text-xs leading-relaxed text-ink-secondary">
            {plan.status === "APPROVED"
              ? "This plan was approved. Selected draft cards were added to the backlog."
              : "This plan was discarded. No cards were created."}
          </p>
          {plan.summary.length > 0 ? (
            <section>
              <h3 className="text-[11px] font-semibold uppercase tracking-[0.04em] text-ink-muted">
                Approach summary
              </h3>
              <p className="mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-ink">
                {plan.summary}
              </p>
            </section>
          ) : null}
          {sortedPlanCards.length > 0 ? (
            <section className="space-y-2">
              <h3 className="text-[11px] font-semibold uppercase tracking-[0.04em] text-ink-muted">
                Draft cards
              </h3>
              {sortedPlanCards.map((card, index) => (
                <div
                  key={card.id}
                  className={cn(
                    "rounded-lg border border-border p-3",
                    card.selected ? "bg-surface" : "bg-column",
                  )}
                >
                  <div className="flex items-start gap-2">
                    <span className="w-5 shrink-0 font-mono text-[11px] tabular-nums text-ink-muted">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium leading-snug text-ink">{card.title}</p>
                      <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-ink-secondary">
                        {card.brief}
                      </p>
                      {card.target_files.length > 0 ? (
                        <p className="mt-1.5 font-mono text-[11px] tabular-nums leading-relaxed text-ink-muted">
                          {card.target_files.join(" · ")}
                        </p>
                      ) : null}
                    </div>
                    <span className="shrink-0 text-[11px] text-ink-muted">
                      {card.selected ? "Selected" : "Skipped"}
                    </span>
                  </div>
                </div>
              ))}
            </section>
          ) : null}
          <PlanLogSnapshot logText={plan.log_text} />
        </div>
      ) : null}
    </div>
  );
}
