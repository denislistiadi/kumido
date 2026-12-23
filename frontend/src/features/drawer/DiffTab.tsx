import { Loader2 } from "lucide-react";
import { useEffect, useRef } from "react";

import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { BranchCopyButton } from "@/features/drawer/BranchCopyButton";
import { parseUnifiedDiff, type DiffLine, type DiffLineKind } from "@/features/drawer/diffParser";
import { useCardDiff } from "@/features/drawer/useCardDrawerData";
import { errorMessage } from "@/lib/apiClient";
import { cn } from "@/lib/utils";

interface DiffTabProps {
  cardId: string;
  branchName: string | null;
  active: boolean;
}

const lineStyles: Record<DiffLineKind, string> = {
  add: "bg-diff-add-bg text-diff-add-fg",
  delete: "bg-diff-del-bg text-diff-del-fg",
  context: "text-term-text",
  meta: "text-term-muted",
};

const lineMarkers: Record<DiffLineKind, string> = {
  add: "+",
  delete: "-",
  context: " ",
  meta: "",
};

function DiffRow({ line }: { line: DiffLine }) {
  return (
    <div
      className={cn(
        "grid grid-cols-[2.75rem_2.75rem_1.25rem_minmax(0,1fr)]",
        lineStyles[line.kind],
      )}
    >
      <span className="select-none pr-2 text-right text-term-muted">{line.oldLine ?? ""}</span>
      <span className="select-none pr-2 text-right text-term-muted">{line.newLine ?? ""}</span>
      <span className="select-none text-center text-term-muted">{lineMarkers[line.kind]}</span>
      <span className="whitespace-pre-wrap break-words pr-4">
        {line.content.length > 0 ? line.content : " "}
      </span>
    </div>
  );
}

export function DiffTab({ cardId, branchName, active }: DiffTabProps) {
  const diffQuery = useCardDiff(cardId, active);
  const previousActive = useRef(active);
  const refetchDiff = diffQuery.refetch;

  useEffect(() => {
    if (previousActive.current && !active) {
      void refetchDiff();
    }
    previousActive.current = active;
  }, [active, refetchDiff]);

  if (diffQuery.isPending) {
    return (
      <div className="flex h-full items-center justify-center bg-term">
        <p className="flex items-center gap-2 font-mono text-xs text-term-muted">
          <Loader2 size={14} strokeWidth={1.75} className="animate-spin" aria-hidden="true" />
          Loading diff
        </p>
      </div>
    );
  }

  if (diffQuery.isError) {
    return (
      <div className="flex h-full items-center justify-center bg-term px-6">
        <div className="w-full max-w-sm space-y-3">
          <p className="rounded-md border border-term-border bg-term-surface px-3 py-2 text-xs leading-relaxed text-diff-del-fg">
            {errorMessage(diffQuery.error)}
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              void diffQuery.refetch();
            }}
            className="border-term-border bg-term-surface text-term-text hover:border-term-muted hover:bg-term-surface focus-visible:ring-term-muted"
          >
            Retry
          </Button>
        </div>
      </div>
    );
  }

  const diff = diffQuery.data;
  const files = parseUnifiedDiff(diff.diff_text);
  const hasDiff = diff.diff_text.trim().length > 0 && files.length > 0;
  const shortSha =
    diff.commit_sha !== null && diff.commit_sha.length > 0 ? diff.commit_sha.slice(0, 7) : null;

  return (
    <div className="flex h-full flex-col bg-term text-term-text">
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-term-border bg-term-surface px-4 py-2.5 font-mono text-xs tabular-nums">
        <span className="flex min-w-0 flex-wrap items-center gap-3">
          {branchName !== null && branchName.length > 0 ? (
            <BranchCopyButton
              branchName={branchName}
              className="h-5 px-1 text-term-muted hover:bg-term hover:text-term-text"
              copiedClassName="text-diff-add-fg"
            />
          ) : null}
          <span className="text-term-muted">
            {hasDiff ? `${files.length} ${files.length === 1 ? "file" : "files"} changed` : "No changes"}
          </span>
        </span>
        {hasDiff ? (
          <span className="flex items-center gap-3">
            {diff.role_id !== null ? <span className="text-term-muted">{diff.role_id}</span> : null}
            <span className={shortSha !== null ? "text-term-text" : "text-term-muted"}>
              {shortSha !== null ? `commit ${shortSha}` : "uncommitted"}
            </span>
          </span>
        ) : null}
      </div>

      {hasDiff ? (
        <ScrollArea className="min-h-0 flex-1">
          <div className="font-mono text-xs leading-5 tabular-nums">
            {files.map((file, fileIndex) => (
              <section
                key={`${file.path}-${fileIndex}`}
                aria-label={file.path}
                className="border-b border-term-border last:border-b-0"
              >
                <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-term-border bg-term-surface px-4 py-2">
                  <span className="min-w-0 truncate text-term-text">{file.path}</span>
                  <span className="flex shrink-0 items-center gap-2">
                    <span className="text-diff-add-fg">+{file.additions}</span>
                    <span className="text-diff-del-fg">-{file.deletions}</span>
                  </span>
                </header>

                {file.isBinary ? (
                  <p className="px-4 py-3 text-term-muted">Binary file not shown</p>
                ) : null}

                {file.hunks.map((hunk, hunkIndex) => (
                  <div key={`${file.path}-hunk-${hunkIndex}`}>
                    {hunk.header.length > 0 ? (
                      <div className="border-b border-term-border bg-term-surface px-4 py-1 text-term-muted">
                        {hunk.header}
                      </div>
                    ) : null}
                    {hunk.lines.map((line, lineIndex) => (
                      <DiffRow key={`${file.path}-${hunkIndex}-${lineIndex}`} line={line} />
                    ))}
                  </div>
                ))}
              </section>
            ))}
          </div>
        </ScrollArea>
      ) : (
        <div className="flex min-h-0 flex-1 items-center justify-center px-6 text-center">
          <div>
            <p className="font-mono text-xs text-term-text">No diff recorded yet</p>
            <p className="mt-1.5 text-xs leading-relaxed text-term-muted">
              Diff snapshots are stored after an agent run writes changes.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
