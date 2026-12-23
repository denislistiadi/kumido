import type { AgentRunStatus, PlanStatus } from "@/lib/types";

export interface RunStatusEvent {
  run_id: string;
  status: AgentRunStatus;
  exit_code: number | null;
}

export interface RunStreamHandlers {
  onLog: (line: string) => void;
  onStatus: (event: RunStatusEvent) => void;
  onOpen?: () => void;
  onError?: () => void;
}

export interface RunStreamHandle {
  close: () => void;
}

export interface PlanStatusEvent {
  plan_id: string;
  status: PlanStatus;
}

export interface PlanStreamHandlers {
  onLog: (line: string) => void;
  onStatus: (event: PlanStatusEvent) => void;
  onOpen?: () => void;
  onError?: () => void;
}

const TERMINAL_STATUSES: ReadonlySet<AgentRunStatus> = new Set<AgentRunStatus>([
  "COMPLETED",
  "FAILED",
  "CANCELLED",
]);

const TERMINAL_PLAN_STATUSES: ReadonlySet<PlanStatus> = new Set<PlanStatus>([
  "READY_FOR_REVIEW",
  "FAILED",
  "APPROVED",
  "DISCARDED",
]);

function isPlanStatus(value: unknown): value is PlanStatus {
  return (
    value === "DRAFTING" ||
    value === "READY_FOR_REVIEW" ||
    value === "APPROVED" ||
    value === "FAILED" ||
    value === "DISCARDED"
  );
}

function isAgentRunStatus(value: unknown): value is AgentRunStatus {
  return (
    value === "PENDING" ||
    value === "RUNNING" ||
    value === "COMPLETED" ||
    value === "FAILED" ||
    value === "CANCELLED"
  );
}

export function isTerminalRunStatus(status: AgentRunStatus): boolean {
  return TERMINAL_STATUSES.has(status);
}

function parseRunStatusEvent(raw: unknown): RunStatusEvent | null {
  if (typeof raw !== "string") {
    return null;
  }

  let payload: unknown;
  try {
    payload = JSON.parse(raw);
  } catch {
    return null;
  }

  if (typeof payload !== "object" || payload === null) {
    return null;
  }

  const runId: unknown = "run_id" in payload ? payload.run_id : null;
  const status: unknown = "status" in payload ? payload.status : null;
  const rawExitCode: unknown = "exit_code" in payload ? payload.exit_code : null;

  if (typeof runId !== "string" || !isAgentRunStatus(status)) {
    return null;
  }
  if (rawExitCode !== null && rawExitCode !== undefined && typeof rawExitCode !== "number") {
    return null;
  }

  return {
    run_id: runId,
    status,
    exit_code: typeof rawExitCode === "number" ? rawExitCode : null,
  };
}

export function subscribeToRunStream(
  runId: string,
  handlers: RunStreamHandlers,
): RunStreamHandle {
  const source = new EventSource(`/api/runs/${encodeURIComponent(runId)}/stream`, {
    withCredentials: true,
  });
  let closed = false;

  const close = () => {
    if (closed) {
      return;
    }
    closed = true;
    source.close();
  };

  const handleLog = (event: Event) => {
    if (closed) {
      return;
    }
    const message = event as MessageEvent<string>;
    const data: unknown = message.data;
    if (typeof data !== "string") {
      return;
    }
    handlers.onLog(data);
  };

  const handleStatus = (event: Event) => {
    if (closed) {
      return;
    }
    const message = event as MessageEvent<string>;
    const parsed = parseRunStatusEvent(message.data);
    if (parsed === null) {
      return;
    }
    if (isTerminalRunStatus(parsed.status)) {
      close();
    }
    handlers.onStatus(parsed);
  };

  source.addEventListener("log", handleLog);
  source.addEventListener("status", handleStatus);
  source.onopen = () => {
    if (!closed) {
      handlers.onOpen?.();
    }
  };
  source.onerror = () => {
    if (!closed) {
      handlers.onError?.();
    }
  };

  return { close };
}

function parsePlanStatusEvent(raw: unknown): PlanStatusEvent | null {
  if (typeof raw !== "string") {
    return null;
  }
  let payload: unknown;
  try {
    payload = JSON.parse(raw);
  } catch {
    return null;
  }
  if (typeof payload !== "object" || payload === null) {
    return null;
  }
  const planId: unknown = "plan_id" in payload ? payload.plan_id : null;
  const status: unknown = "status" in payload ? payload.status : null;
  if (typeof planId !== "string" || !isPlanStatus(status)) {
    return null;
  }
  return { plan_id: planId, status };
}

export function subscribeToPlanStream(
  planId: string,
  handlers: PlanStreamHandlers,
): RunStreamHandle {
  const source = new EventSource(`/api/plans/${encodeURIComponent(planId)}/events`, {
    withCredentials: true,
  });
  let closed = false;

  const close = () => {
    if (closed) {
      return;
    }
    closed = true;
    source.close();
  };

  const handleLog = (event: Event) => {
    if (closed) {
      return;
    }
    const message = event as MessageEvent<string>;
    if (typeof message.data === "string") {
      handlers.onLog(message.data);
    }
  };

  const handleStatus = (event: Event) => {
    if (closed) {
      return;
    }
    const message = event as MessageEvent<string>;
    const parsed = parsePlanStatusEvent(message.data);
    if (parsed === null) {
      return;
    }
    if (TERMINAL_PLAN_STATUSES.has(parsed.status)) {
      close();
    }
    handlers.onStatus(parsed);
  };

  source.addEventListener("log", handleLog);
  source.addEventListener("status", handleStatus);
  source.onopen = () => {
    if (!closed) {
      handlers.onOpen?.();
    }
  };
  source.onerror = () => {
    if (!closed) {
      handlers.onError?.();
    }
  };

  return { close };
}
