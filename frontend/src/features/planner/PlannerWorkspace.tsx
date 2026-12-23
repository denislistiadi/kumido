import { ListPlus, Loader2 } from "lucide-react";
import { useId, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { PlanDetail } from "@/features/planner/PlanDetail";
import { PlanStatusBadge } from "@/features/planner/PlanStatusBadge";
import {
  useCreatePlan,
  usePlan,
  usePlans,
} from "@/features/planner/usePlannerData";
import { errorMessage } from "@/lib/apiClient";
import { cn } from "@/lib/utils";

interface PlannerWorkspaceProps {
  projectId: string;
  open: boolean;
  selectedPlanId: string | null;
  onSelectPlan: (planId: string) => void;
  onClose: () => void;
}

export function PlannerWorkspace({
  projectId,
  open,
  selectedPlanId,
  onSelectPlan,
  onClose,
}: PlannerWorkspaceProps) {
  const promptId = useId();
  const [prompt, setPrompt] = useState("");
  const plansQuery = usePlans(projectId);
  const planQuery = usePlan(selectedPlanId);
  const createPlan = useCreatePlan(projectId);
  const plans = plansQuery.data ?? [];

  function handleCreatePlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalizedPrompt = prompt.trim();
    if (normalizedPrompt.length === 0) {
      return;
    }
    createPlan.mutate(normalizedPrompt, {
      onSuccess: (created) => {
        setPrompt("");
        onSelectPlan(created.id);
        toast.success("Planner started", { description: "Read-only repository inspection queued." });
      },
    });
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) {
          onClose();
        }
      }}
    >
      <DialogContent className="h-[min(84vh,780px)] max-w-5xl">
        <DialogHeader>
          <DialogTitle>AI Planner</DialogTitle>
          <DialogDescription>
            Inspect the repository read-only, edit draft cards, then approve them into the
            backlog.
          </DialogDescription>
        </DialogHeader>

        <div className="flex min-h-0 flex-1">
          <aside className="flex w-64 shrink-0 flex-col border-r border-border bg-column">
            <form
              onSubmit={handleCreatePlan}
              className="shrink-0 space-y-2 border-b border-border p-3"
            >
              <Label htmlFor={promptId}>Feature request</Label>
              <Textarea
                id={promptId}
                value={prompt}
                rows={3}
                maxLength={4000}
                placeholder="Describe the feature or fix to plan from the repository."
                onChange={(event) => setPrompt(event.target.value)}
                disabled={createPlan.isPending}
                className="min-h-[72px] bg-surface text-xs"
              />
              {createPlan.isError ? (
                <Alert onDismiss={() => createPlan.reset()}>
                  {errorMessage(createPlan.error)}
                </Alert>
              ) : null}
              <Button
                type="submit"
                size="sm"
                className="w-full"
                disabled={createPlan.isPending || prompt.trim().length === 0}
              >
                {createPlan.isPending ? (
                  <Loader2
                    size={14}
                    strokeWidth={1.75}
                    className="animate-spin"
                    aria-hidden="true"
                  />
                ) : (
                  <ListPlus size={14} strokeWidth={1.75} aria-hidden="true" />
                )}
                {createPlan.isPending ? "Starting planner" : "Draft plan"}
              </Button>
            </form>

            <div className="flex shrink-0 items-center justify-between px-3 py-2">
              <span className="text-[11px] font-semibold uppercase tracking-[0.04em] text-ink-muted">
                Plans
              </span>
              <span className="font-mono text-[11px] tabular-nums text-ink-muted">
                {plans.length}
              </span>
            </div>

            <div className="scroll-slim min-h-0 flex-1 overflow-y-auto px-2 pb-3">
              {plansQuery.isPending ? (
                <p className="flex items-center gap-2 px-2 py-2 text-xs text-ink-muted">
                  <Loader2
                    size={13}
                    strokeWidth={1.75}
                    className="animate-spin"
                    aria-hidden="true"
                  />
                  Loading plans
                </p>
              ) : null}

              {plansQuery.isError ? (
                <div className="space-y-2 px-1 py-1">
                  <Alert>{errorMessage(plansQuery.error)}</Alert>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => {
                      void plansQuery.refetch();
                    }}
                  >
                    Retry
                  </Button>
                </div>
              ) : null}

              {plansQuery.isSuccess && plans.length === 0 ? (
                <p className="px-2 py-3 text-xs leading-relaxed text-ink-secondary">
                  No plans yet. Describe a feature request above to start drafting.
                </p>
              ) : null}

              {plans.map((plan) => {
                const selected = plan.id === selectedPlanId;
                return (
                  <Button
                    key={plan.id}
                    type="button"
                    variant="ghost"
                    size="sm"
                    aria-current={selected ? "true" : undefined}
                    onClick={() => onSelectPlan(plan.id)}
                    className={cn(
                      "mb-1 h-auto w-full flex-col items-stretch justify-start gap-1.5 whitespace-normal border border-transparent px-2 py-2 text-left hover:bg-hover",
                      selected && "border-border bg-accent hover:bg-accent",
                    )}
                  >
                    <span className="line-clamp-2 text-xs font-medium leading-snug text-ink">
                      {plan.prompt}
                    </span>
                    <span className="flex items-center justify-between gap-2">
                      <PlanStatusBadge status={plan.status} />
                      <span className="font-mono text-[11px] tabular-nums text-ink-muted">
                        rev {plan.revision_count}
                      </span>
                    </span>
                  </Button>
                );
              })}
            </div>
          </aside>

          <section className="flex min-h-0 min-w-0 flex-1 flex-col bg-surface">
            {selectedPlanId === null ? (
              <div className="flex h-full items-center justify-center px-8 text-center">
                <div className="max-w-xs">
                  <ListPlus
                    size={20}
                    strokeWidth={1.75}
                    className="mx-auto text-ink-muted"
                    aria-hidden="true"
                  />
                  <p className="mt-2 text-sm font-medium text-ink">No plan selected</p>
                  <p className="mt-1 text-xs leading-relaxed text-ink-secondary">
                    Describe a feature on the left. The planner inspects the local repository
                    without editing source files and drafts cards for review.
                  </p>
                </div>
              </div>
            ) : null}

            {selectedPlanId !== null && planQuery.isPending ? (
              <DialogBody className="flex items-center justify-center">
                <p className="flex items-center gap-2 text-xs text-ink-muted">
                  <Loader2
                    size={14}
                    strokeWidth={1.75}
                    className="animate-spin"
                    aria-hidden="true"
                  />
                  Loading plan
                </p>
              </DialogBody>
            ) : null}

            {selectedPlanId !== null && planQuery.isError ? (
              <DialogBody className="space-y-3">
                <Alert>{errorMessage(planQuery.error)}</Alert>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    void planQuery.refetch();
                  }}
                >
                  Retry
                </Button>
              </DialogBody>
            ) : null}

            {selectedPlanId !== null && planQuery.data !== undefined ? (
              <PlanDetail
                key={planQuery.data.id}
                projectId={projectId}
                plan={planQuery.data}
              />
            ) : null}
          </section>
        </div>
      </DialogContent>
    </Dialog>
  );
}
