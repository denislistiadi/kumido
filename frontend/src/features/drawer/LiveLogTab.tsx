import { useQueryClient } from "@tanstack/react-query";
import { ArrowDown, Loader2 } from "lucide-react";
import { useEffect, useRef, useState, type UIEvent } from "react";

import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { isTerminalRunStatus, subscribeToRunStream } from "@/lib/sseClient";
import type { AgentRun } from "@/lib/types";

interface LiveLogTabProps {
  cardId: string;
  runs: AgentRun[];
}

type ConnectionState = "idle" | "connecting" | "streaming" | "reconnecting" | "closed";

const BOTTOM_THRESHOLD_PX = 24;
const connectionLabels: Record<ConnectionState, string> = {
  idle: "No stream",
  connecting: "Connecting",
  streaming: "Streaming",
  reconnecting: "Reconnecting",
  closed: "Stream closed",
};

export function LiveLogTab({ cardId, runs }: LiveLogTabProps) {
  const queryClient = useQueryClient();
  const [pinnedRunId, setPinnedRunId] = useState<string | null>(null);
  const latestRun = runs.length > 0 ? (runs[runs.length - 1] ?? null) : null;
  const pinnedRun =
    pinnedRunId === null ? null : (runs.find((run) => run.id === pinnedRunId) ?? null);
  const selectedRun = pinnedRun ?? latestRun;
  const selectedRunId = selectedRun?.id ?? null;

  const [lines, setLines] = useState<string[]>([]);
  const [connection, setConnection] = useState<ConnectionState>("idle");
  const [isAtBottom, setIsAtBottom] = useState(true);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const autoScrollRef = useRef(true);

  useEffect(() => {
    if (selectedRunId === null) {
      setLines([]);
      setConnection("idle");
      setIsAtBottom(true);
      autoScrollRef.current = true;
      return;
    }

    let frame: number | null = null;
    let pending: string[] = [];
    setLines([]);
    setConnection("connecting");
    setIsAtBottom(true);
    autoScrollRef.current = true;

    const flushPending = () => {
      frame = null;
      if (pending.length === 0) {
        return;
      }
      const batch = pending;
      pending = [];
      setLines((current) => [...current, ...batch]);
    };

    const handle = subscribeToRunStream(selectedRunId, {
      onOpen: () => setConnection("streaming"),
      onError: () => setConnection("reconnecting"),
      onLog: (line) => {
        pending.push(line);
        if (frame === null) {
          frame = window.requestAnimationFrame(flushPending);
        }
      },
      onStatus: (event) => {
        if (frame !== null) {
          window.cancelAnimationFrame(frame);
          frame = null;
        }
        if (pending.length > 0) {
          const batch = pending;
          pending = [];
          setLines((current) => [...current, ...batch]);
        }
        if (isTerminalRunStatus(event.status)) {
          setConnection("closed");
          void queryClient.invalidateQueries({ queryKey: ["cardDetail", cardId] });
          void queryClient.invalidateQueries({ queryKey: ["cards"] });
          void queryClient.invalidateQueries({ queryKey: ["cardDiff", cardId] });
        }
      },
    });

    return () => {
      if (frame !== null) {
        window.cancelAnimationFrame(frame);
      }
      handle.close();
    };
  }, [cardId, queryClient, selectedRunId]);

  useEffect(() => {
    if (!autoScrollRef.current) {
      return;
    }
    const element = scrollRef.current;
    if (element === null) {
      return;
    }
    element.scrollTop = element.scrollHeight;
  }, [lines]);

  function handleScroll(event: UIEvent<HTMLDivElement>) {
    const element = event.currentTarget;
    const atBottom =
      element.scrollHeight - element.scrollTop - element.clientHeight <= BOTTOM_THRESHOLD_PX;
    autoScrollRef.current = atBottom;
    setIsAtBottom(atBottom);
  }

  function jumpToLatest() {
    const element = scrollRef.current;
    if (element === null) {
      return;
    }
    autoScrollRef.current = true;
    setIsAtBottom(true);
    element.scrollTop = element.scrollHeight;
  }

  const showJump = !isAtBottom && selectedRunId !== null;

  return (
    <div className="flex h-full flex-col bg-term text-term-text">
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-term-border bg-term-surface px-4 py-2.5 font-mono text-xs tabular-nums">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {selectedRun !== null ? (
            <>
              <span className="text-term-muted">{selectedRun.role_id}</span>
              <span className="text-term-text">{selectedRun.status}</span>
              {selectedRun.exit_code !== null ? (
                <span className="text-term-muted">exit {selectedRun.exit_code}</span>
              ) : null}
              <span className="text-term-muted">{connectionLabels[connection]}</span>
            </>
          ) : (
            <span className="text-term-muted">No runs</span>
          )}
        </div>

        {runs.length > 1 ? (
          <Select value={selectedRunId ?? undefined} onValueChange={setPinnedRunId}>
            <SelectTrigger
              aria-label="Select run"
              className="h-7 w-[220px] rounded border-term-border bg-term px-2 font-mono text-xs tabular-nums text-term-text focus-visible:border-term-muted focus-visible:ring-0 [&>span]:truncate [&>svg]:text-term-muted"
            >
              <SelectValue placeholder="Select run" />
            </SelectTrigger>
            <SelectContent className="w-[260px] border-term-border bg-term-surface font-mono text-xs tabular-nums text-term-text">
              {runs
                .map((run, index) => ({ run, index }))
                .reverse()
                .map(({ run, index }) => (
                  <SelectItem
                    key={run.id}
                    value={run.id}
                    className="focus:bg-[var(--term-border)] focus:text-term-text"
                  >
                    #{index + 1} {run.role_id} {run.status}
                  </SelectItem>
                ))}
            </SelectContent>
          </Select>
        ) : null}
      </div>

      <div className="relative min-h-0 flex-1">
        <div
          ref={scrollRef}
          onScroll={handleScroll}
          className="scroll-slim h-full overflow-y-auto py-2 font-mono text-xs leading-5 tabular-nums"
        >
          {selectedRun === null ? (
            <div className="flex h-full items-center justify-center px-6 text-center">
              <div>
                <p className="text-term-muted">No runs recorded yet</p>
                <p className="mt-1 text-term-muted">
                  Move the card to an agent column to start a run.
                </p>
              </div>
            </div>
          ) : lines.length === 0 ? (
            <div className="flex h-full items-center justify-center px-6 text-center">
              <p className="flex items-center gap-2 text-term-muted">
                {connection === "streaming" || connection === "connecting" ? (
                  <Loader2
                    size={13}
                    strokeWidth={1.75}
                    className="animate-spin"
                    aria-hidden="true"
                  />
                ) : null}
                {connection === "closed"
                  ? "Run finished with no log output."
                  : "Waiting for log output."}
              </p>
            </div>
          ) : (
            <div className="min-w-0">
              {lines.map((line, index) => (
                <div key={index} className="flex min-w-0">
                  <span className="w-10 shrink-0 select-none pr-3 text-right text-term-muted">
                    {index + 1}
                  </span>
                  <span className="min-w-0 flex-1 whitespace-pre-wrap break-words pr-4 text-term-text">
                    {line.length > 0 ? line : " "}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        {showJump ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={jumpToLatest}
            className="absolute bottom-3 right-4 z-10 h-7 gap-1.5 border-term-border bg-term-surface px-2.5 text-xs text-term-text shadow-quiet hover:border-term-muted hover:bg-term-surface focus-visible:ring-term-muted focus-visible:ring-offset-term"
          >
            <ArrowDown size={13} strokeWidth={1.75} aria-hidden="true" />
            Jump to latest
          </Button>
        ) : null}
      </div>
    </div>
  );
}
