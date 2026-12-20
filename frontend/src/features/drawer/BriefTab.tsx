import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import { formatTimestamp } from "@/lib/formatters";
import type { CardDetail, Workflow, WorkflowColumn } from "@/lib/types";

interface BriefTabProps {
  card: CardDetail;
  column: WorkflowColumn | null;
  workflow: Workflow;
}

export function BriefTab({ card, column, workflow }: BriefTabProps) {
  return (
    <ScrollArea className="h-full">
      <div className="space-y-5 px-5 py-4">
        <section>
          <h3 className="text-[13px] font-semibold uppercase tracking-[0.04em] text-ink-secondary">
            Brief
          </h3>
          <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-ink">{card.brief}</p>
        </section>

        <section>
          <h3 className="text-[13px] font-semibold uppercase tracking-[0.04em] text-ink-secondary">
            Acceptance criteria
          </h3>
          {card.acceptance_criteria.length > 0 ? (
            <ol className="mt-2 space-y-2">
              {card.acceptance_criteria.map((criterion, index) => (
                <li key={`${index}-${criterion}`} className="flex gap-2.5">
                  <span className="mt-0.5 shrink-0 font-mono text-xs tabular-nums text-ink-muted">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span className="text-sm leading-relaxed text-ink">{criterion}</span>
                </li>
              ))}
            </ol>
          ) : (
            <p className="mt-2 text-xs text-ink-muted">No acceptance criteria listed.</p>
          )}
        </section>

        <section>
          <h3 className="text-[13px] font-semibold uppercase tracking-[0.04em] text-ink-secondary">
            Metadata
          </h3>
          <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-3 rounded-lg border border-border bg-background px-4 py-3">
            <div>
              <dt className="text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted">
                Column
              </dt>
              <dd className="mt-0.5 text-xs font-medium text-ink">
                {column?.label ?? card.column_id}
              </dd>
            </div>
            <div>
              <dt className="text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted">
                Retries
              </dt>
              <dd className="mt-0.5 font-mono text-xs tabular-nums text-ink">
                {card.retry_count} / {workflow.max_retries}
              </dd>
            </div>
            <div>
              <dt className="text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted">
                Created
              </dt>
              <dd className="mt-0.5 font-mono text-xs tabular-nums text-ink-secondary">
                {formatTimestamp(card.created_at)}
              </dd>
            </div>
            <div>
              <dt className="text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted">
                Updated
              </dt>
              <dd className="mt-0.5 font-mono text-xs tabular-nums text-ink-secondary">
                {formatTimestamp(card.updated_at)}
              </dd>
            </div>
            {card.is_blocked ? (
              <div className="col-span-2">
                <dt className="text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted">
                  Status
                </dt>
                <dd className="mt-1">
                  <Badge variant="blocked">BLOCKED</Badge>
                </dd>
              </div>
            ) : null}
          </dl>
        </section>
      </div>
    </ScrollArea>
  );
}
