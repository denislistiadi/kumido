export type ColumnMode = "manual" | "agent";

export type AgentRunStatus = "PENDING" | "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED";

export interface AdminUser {
  email: string;
}

export interface Project {
  id: string;
  name: string;
  slug: string;
  repo_url: string;
  card_prefix: string;
  next_card_seq: number;
  default_branch: string;
  workflow_name: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface WorkflowTransitions {
  manual: string[];
  on_pass: string | null;
  on_fail: string | null;
  on_needs_human: string | null;
  on_error: string | null;
  on_retries_exhausted: string | null;
}

export interface WorkflowColumn {
  id: string;
  label: string;
  mode: ColumnMode;
  agent: string | null;
  initial: boolean;
  terminal: boolean;
  transitions: WorkflowTransitions;
}

export interface Workflow {
  name: string;
  description: string;
  max_retries: number;
  initial_column: string;
  columns: WorkflowColumn[];
}

export interface RunSummary {
  id: string;
  role_id: string;
  status: AgentRunStatus;
  exit_code: number | null;
  commit_sha: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string | null;
}

export interface Card {
  id: string;
  project_id: string;
  code: string;
  title: string;
  brief: string;
  acceptance_criteria: string[];
  column_id: string;
  branch_name: string | null;
  worktree_path: string | null;
  retry_count: number;
  is_blocked: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface CardSummary extends Card {
  latest_run: RunSummary | null;
}

export interface CreateProjectPayload {
  name: string;
  slug: string;
  repo_url: string;
  card_prefix: string;
  default_branch: string;
  workflow_name: string;
}

export interface CreateCardPayload {
  project_id: string;
  title: string;
  brief: string;
  acceptance_criteria: string[];
}

export interface MoveCardPayload {
  column_id: string;
}
