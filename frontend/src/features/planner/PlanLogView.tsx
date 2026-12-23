import { useQueryClient } from "@tanstack/react-query";
import { ArrowDown, Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { planKey, plansKey } from "@/features/planner/usePlannerData";
import { subscribeToPlanStream } from "@/lib/sseClient";

type ConnectionState = "connecting" | "streaming" | "reconnecting" | "closed";

const connectionLabels: Record<ConnectionState, string> = {
  connecting: "Connecting",
  streaming: "Streaming",
  reconnecting: "Reconnecting",
  closed: "Stream closed",
};

interface PlanLiveLogProps {
  planId: string;
  projectId: string;
}

export function PlanLiveLog({ planId, projectId }: PlanLiveLogProps) {
  const queryClient = useQueryClient();
  const [lines, setLines] = useState<string[]>([]);
  const [connection, setConnection] = useState<ConnectionState>("connecting");
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const autoScrollRef = useRef(true);

  useEffect(() => {
    setLines([]);
    setConnection("connecting");
    autoScrollRef.current = true;
    const handle = subscribeToPlanStream(planId, {
      onOpen: () => setConnection("streaming"),
      onError: () => setConnection("reconnecting"),
      onLog: (line) => {
        setLines((current) => [...current, line]);
      },
      onStatus: () => {
        setConnection("closed");
        void queryClient.invalidateQueries({ queryKey: planKey(planId) });
        void queryClient.invalidateQueries({ queryKey: plansKey(projectId) });
      },
    });
    return () => handle.close();
  }, [planId, projectId, queryClient]);

  useEffect(() => {
    if (!autoScrollRef.current) {
      return;
    }
    const element = scrollRef.current;
    if (element !== null) {
      element.scrollTop = element.scrollHeight;
    }
  }, [lines]);

  function handleScroll() {
    const element = scrollRef.current;
    if (element === null) {
      return;
    }
    const atBottom =
      element.scrollHeight - element.scrollTop - element.clientHeight <= 24;
    autoScrollRef.current = atBottom;
  }

  function jumpToLatest() {
    const element = scrollRef.current;
    if (element === null) {
      return;
    }
    autoScrollRef.current = true;
    element.scrollTop = element.scrollHeight;
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-term text-term-text">
      <div className="flex shrink-0 items-center justify-between gap-2 border-b border-term-border bg-term-surface px-4 py-2 font-mono text-xs tabular-nums">
        <span className="flex items-center gap-2 text-term-muted">
          {connection === "streaming" || connection === "connecting" ? (
            <Loader2
              size={13}
              strokeWidth={1.75}
              className="animate-spin"
              aria-hidden="true"
            />
          ) : null}
          planner
        </span>
        <span className="text-term-muted">{connectionLabels[connection]}</span>
      </div>
      <div className="relative min-h-0 flex-1">
        <div
          ref={scrollRef}
          onScroll={handleScroll}
          className="scroll-slim h-full overflow-y-auto py-2 font-mono text-xs leading-5 tabular-nums"
        >
          {lines.length === 0 ? (
            <div className="flex h-full items-center justify-center px-6 text-center">
              <p className="flex items-center gap-2 text-term-muted">
                {connection !== "closed" ? (
                  <Loader2
                    size={13}
                    strokeWidth={1.75}
                    className="animate-spin"
                    aria-hidden="true"
                  />
                ) : null}
                Waiting for planner log output.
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
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={jumpToLatest}
          className="absolute bottom-3 right-4 z-10 h-7 gap-1.5 border-term-border bg-term-surface px-2.5 text-xs text-term-text shadow-quiet hover:border-term-muted hover:bg-term-surface"
        >
          <ArrowDown size={13} strokeWidth={1.75} aria-hidden="true" />
          Jump to latest
        </Button>
      </div>
    </div>
  );
}

interface PlanLogSnapshotProps {
  logText: string;
}

export function PlanLogSnapshot({ logText }: PlanLogSnapshotProps) {
  const lines = logText.length > 0 ? logText.replace(/\n$/, "").split("\n") : [];
  return (
    <div className="overflow-hidden rounded-md border border-term-border bg-term text-term-text">
      <div className="border-b border-term-border bg-term-surface px-3 py-1.5 font-mono text-xs tabular-nums text-term-muted">
        planner log
      </div>
      <div className="scroll-slim max-h-56 overflow-y-auto py-2 font-mono text-xs leading-5 tabular-nums">
        {lines.length === 0 ? (
          <p className="px-3 py-2 text-term-muted">No planner log output.</p>
        ) : (
          lines.map((line, index) => (
            <div key={index} className="flex min-w-0">
              <span className="w-10 shrink-0 select-none pr-3 text-right text-term-muted">
                {index + 1}
              </span>
              <span className="min-w-0 flex-1 whitespace-pre-wrap break-words pr-3 text-term-text">
                {line.length > 0 ? line : " "}
              </span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
