import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { formatTimestamp } from "@/lib/formatters";
import type { HandoffReport, HandoffVerdict } from "@/lib/types";

interface HandoffTabProps {
  handoffs: HandoffReport[];
}

const verdictVariants: Record<HandoffVerdict, "ready" | "blocked" | "review"> = {
  PASS: "ready",
  FAIL: "blocked",
  NEEDS_HUMAN: "review",
};

function timestampValue(value: string | null): number {
  if (value === null) {
    return 0;
  }
  const parsed = Date.parse(value);
  return Number.isNaN(parsed) ? 0 : parsed;
}

export function HandoffTab({ handoffs }: HandoffTabProps) {
  if (handoffs.length === 0) {
    return (
      <div className="flex h-full items-center justify-center px-6 text-center">
        <div>
          <p className="text-sm font-medium text-ink">No handoffs recorded yet</p>
          <p className="mt-1 text-xs leading-relaxed text-ink-secondary">
            Handoff verdicts and findings appear after an agent run completes.
          </p>
        </div>
      </div>
    );
  }

  const ordered = [...handoffs].sort(
    (a, b) => timestampValue(b.created_at) - timestampValue(a.created_at),
  );

  return (
    <ScrollArea className="h-full">
      <div className="px-5 py-4">
        <ol className="space-y-3">
          {ordered.map((handoff) => (
            <li key={handoff.id} className="rounded-lg border border-border bg-background p-3.5">
              <article>
                <header className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant={verdictVariants[handoff.verdict]}>{handoff.verdict}</Badge>
                    <span className="font-mono text-xs text-ink-secondary">{handoff.role_id}</span>
                  </div>
                  <time
                    dateTime={handoff.created_at ?? undefined}
                    className="font-mono text-xs tabular-nums text-ink-muted"
                  >
                    {formatTimestamp(handoff.created_at)}
                  </time>
                </header>

                <p className="mt-2 text-sm leading-relaxed text-ink">{handoff.payload.summary}</p>

                {handoff.payload.findings.length > 0 ? (
                  <div className="mt-3">
                    <h3 className="text-[11px] font-semibold uppercase tracking-[0.04em] text-ink-secondary">
                      Findings
                    </h3>
                    <ul className="mt-1.5 space-y-2">
                      {handoff.payload.findings.map((finding, index) => (
                        <li
                          key={`${finding.file}:${finding.line}:${index}`}
                          className="rounded-md border border-border bg-card px-2.5 py-2"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-xs tabular-nums text-ink-secondary">
                              {finding.file}:{finding.line}
                            </span>
                            <Badge variant="neutral">{finding.severity}</Badge>
                          </div>
                          <p className="mt-1 text-xs leading-relaxed text-ink">{finding.message}</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <p className="mt-3 text-xs text-ink-muted">No findings reported.</p>
                )}
              </article>
            </li>
          ))}
        </ol>
      </div>
    </ScrollArea>
  );
}
