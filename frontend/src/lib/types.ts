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

export interface ProjectDirectory {
  name: string;
  path: string;
  is_git_repo: boolean;
  default_branch: string | null;
  has_commits: boolean;
  is_dirty: boolean;
}

export type ApproveMode = "keep_branch" | "merge";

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
  plan_id: string | null;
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

export type HandoffVerdict = "PASS" | "FAIL" | "NEEDS_HUMAN";

export interface HandoffFinding {
  file: string;
  line: number;
  severity: string;
  message: string;
}

export interface HandoffPayload {
  role: string;
  verdict: HandoffVerdict;
  summary: string;
  changed_files: string[];
  commands_run: string[];
  findings: HandoffFinding[];
  artifacts: string[];
}

export interface HandoffReport {
  id: string;
  run_id: string;
  card_id: string;
  role_id: string;
  verdict: HandoffVerdict;
  payload: HandoffPayload;
  created_at: string | null;
}

export interface AgentRun {
  id: string;
  card_id: string;
  role_id: string;
  model_used: string;
  prompt_snapshot: string;
  status: AgentRunStatus;
  log_text: string;
  exit_code: number | null;
  commit_sha: string | null;
  diff_text: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string | null;
}

export interface CardDetail extends CardSummary {
  runs: AgentRun[];
  handoffs: HandoffReport[];
}

export interface CardDiff {
  card_id: string;
  run_id: string | null;
  role_id: string | null;
  commit_sha: string | null;
  diff_text: string;
}

export type PlanStatus =
  | "DRAFTING"
  | "READY_FOR_REVIEW"
  | "APPROVED"
  | "FAILED"
  | "DISCARDED";

export interface PlanDraftCard {
  id: string;
  title: string;
  brief: string;
  acceptance_criteria: string[];
  target_files: string[];
  selected: boolean;
  order: number;
}

export interface PlanDraftCardPayload {
  id?: string;
  title: string;
  brief: string;
  acceptance_criteria: string[];
  target_files: string[];
  selected: boolean;
  order: number;
}

export interface Plan {
  id: string;
  project_id: string;
  prompt: string;
  status: PlanStatus;
  summary: string;
  draft_cards: PlanDraftCard[];
  revision_count: number;
  feedback_history: string[];
  log_text: string;
  error_message: string | null;
  created_at: string | null;
  updated_at: string | null;
}
