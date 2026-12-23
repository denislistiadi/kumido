"""Request and response schemas for the Kumido orchestration API."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from src.domain.approval import ApproveMode
from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.card import Card
from src.domain.entities.handoff_report import HandoffReport
from src.domain.entities.plan import Plan, PlanDraftCard, PlanStatus
from src.domain.entities.project import Project
from src.domain.handoff import HandoffPayload, Verdict
from src.domain.ports.project_directories import ProjectDirectoryInfo
from src.domain.workflow import ColumnMode, WorkflowDefinition
from src.infrastructure.log_sanitize import strip_ansi


class CreateProjectRequest(BaseModel):
    """Payload for registering a new project."""

    name: str = Field(min_length=1)
    slug: str = Field(min_length=1)
    repo_url: str = Field(min_length=1)
    card_prefix: str = Field(default="KMD", min_length=1)
    default_branch: str = Field(default="main", min_length=1)
    workflow_name: str = Field(default="engineering", min_length=1)


class ProjectDirectoryResponse(BaseModel):
    """One folder under PROJECTS_ROOT and its Git readiness."""

    name: str
    path: str
    is_git_repo: bool
    default_branch: str | None
    has_commits: bool
    is_dirty: bool


class InitProjectGitRequest(BaseModel):
    """Folder path relative to PROJECTS_ROOT to initialize as a Git repository."""

    path: str = Field(min_length=1)


class ApproveCardRequest(BaseModel):
    """How approval should treat the card branch."""

    mode: ApproveMode = ApproveMode.KEEP_BRANCH


class ProjectResponse(BaseModel):
    """Project configuration exposed by the API."""

    id: UUID
    name: str
    slug: str
    repo_url: str
    card_prefix: str
    next_card_seq: int
    default_branch: str
    workflow_name: str
    created_at: datetime | None
    updated_at: datetime | None


class WorkflowTransitionsResponse(BaseModel):
    """Transitions configured for a workflow column."""

    manual: list[str]
    on_pass: str | None
    on_fail: str | None
    on_needs_human: str | None
    on_error: str | None
    on_retries_exhausted: str | None


class WorkflowColumnResponse(BaseModel):
    """A column rendered on the Kanban board."""

    id: str
    label: str
    mode: ColumnMode
    agent: str | None
    initial: bool
    terminal: bool
    transitions: WorkflowTransitionsResponse


class WorkflowResponse(BaseModel):
    """Workflow definition consumed by the frontend board renderer."""

    name: str
    description: str
    max_retries: int
    initial_column: str
    columns: list[WorkflowColumnResponse]


class CreateCardRequest(BaseModel):
    """Payload for creating a card in a project's initial column."""

    project_id: UUID
    title: str = Field(min_length=1)
    brief: str = Field(min_length=1)
    acceptance_criteria: list[str] = Field(default_factory=list)


class MoveCardRequest(BaseModel):
    """Target column for a manual card move."""

    column_id: str = Field(min_length=1)


class CardResponse(BaseModel):
    """Card state shared across board and drawer endpoints."""

    id: UUID
    project_id: UUID
    code: str
    title: str
    brief: str
    acceptance_criteria: list[str]
    column_id: str
    branch_name: str | None
    worktree_path: str | None
    retry_count: int
    is_blocked: bool
    plan_id: UUID | None
    created_at: datetime | None
    updated_at: datetime | None


class RunSummaryResponse(BaseModel):
    """Compact latest-run status for Kanban card badges."""

    id: UUID
    role_id: str
    status: AgentRunStatus
    exit_code: int | None
    commit_sha: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime | None


class AgentRunResponse(BaseModel):
    """Full agent run record returned by detail and cancel endpoints."""

    id: UUID
    card_id: UUID
    role_id: str
    model_used: str
    prompt_snapshot: str
    status: AgentRunStatus
    log_text: str
    exit_code: int | None
    commit_sha: str | None
    diff_text: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime | None


class HandoffReportResponse(BaseModel):
    """Validated handoff attached to a card and run."""

    id: UUID
    run_id: UUID
    card_id: UUID
    role_id: str
    verdict: Verdict
    payload: HandoffPayload
    created_at: datetime | None


class CreatePlanRequest(BaseModel):
    """Feature or problem description sent to the AI planner."""

    prompt: str = Field(min_length=1)


class PlanDraftCardInput(BaseModel):
    """Editable draft task supplied when saving a reviewed plan."""

    id: UUID | None = None
    title: str = Field(min_length=1)
    brief: str = Field(min_length=1)
    acceptance_criteria: list[str] = Field(default_factory=list)
    target_files: list[str] = Field(default_factory=list)
    selected: bool = True
    order: int = Field(default=1, ge=1)


class PlanDraftCardResponse(BaseModel):
    """One draft task stored on a plan."""

    id: UUID
    title: str
    brief: str
    acceptance_criteria: list[str]
    target_files: list[str]
    selected: bool
    order: int


class PatchPlanRequest(BaseModel):
    """Replacement draft card list for a plan in READY_FOR_REVIEW."""

    draft_cards: list[PlanDraftCardInput]


class RevisePlanRequest(BaseModel):
    """Optional human feedback for a planner revision or failure retry."""

    feedback: str | None = None


class PlanResponse(BaseModel):
    """AI planner plan with editable drafts and live log snapshot."""

    id: UUID
    project_id: UUID
    prompt: str
    status: PlanStatus
    summary: str
    draft_cards: list[PlanDraftCardResponse]
    revision_count: int
    feedback_history: list[str]
    log_text: str
    error_message: str | None
    created_at: datetime | None
    updated_at: datetime | None


class CardSummaryResponse(CardResponse):
    """Card list row enriched with its latest run summary."""

    latest_run: RunSummaryResponse | None


class CardDetailResponse(CardSummaryResponse):
    """Complete card view with run and handoff history for the side drawer."""

    runs: list[AgentRunResponse]
    handoffs: list[HandoffReportResponse]


class CardDiffResponse(BaseModel):
    """Latest persisted git diff snapshot for a card."""

    card_id: UUID
    run_id: UUID | None
    role_id: str | None
    commit_sha: str | None
    diff_text: str


def project_directory_response(directory: ProjectDirectoryInfo) -> ProjectDirectoryResponse:
    return ProjectDirectoryResponse(
        name=directory.name,
        path=directory.path,
        is_git_repo=directory.is_git_repo,
        default_branch=directory.default_branch,
        has_commits=directory.has_commits,
        is_dirty=directory.is_dirty,
    )


def project_response(project: Project) -> ProjectResponse:
    return ProjectResponse(
        id=project.id,
        name=project.name,
        slug=project.slug,
        repo_url=project.repo_url,
        card_prefix=project.card_prefix,
        next_card_seq=project.next_card_seq,
        default_branch=project.default_branch,
        workflow_name=project.workflow_name,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def workflow_response(workflow: WorkflowDefinition) -> WorkflowResponse:
    columns: list[WorkflowColumnResponse] = []
    for column in workflow.columns.values():
        transitions = column.transitions
        columns.append(
            WorkflowColumnResponse(
                id=column.id,
                label=column.label,
                mode=column.mode,
                agent=column.agent,
                initial=column.initial,
                terminal=column.terminal,
                transitions=WorkflowTransitionsResponse(
                    manual=list(transitions.manual),
                    on_pass=transitions.on_pass,
                    on_fail=transitions.on_fail,
                    on_needs_human=transitions.on_needs_human,
                    on_error=transitions.on_error,
                    on_retries_exhausted=transitions.on_retries_exhausted,
                ),
            )
        )
    return WorkflowResponse(
        name=workflow.name,
        description=workflow.description,
        max_retries=workflow.max_retries,
        initial_column=workflow.initial_column.id,
        columns=columns,
    )


def card_response(card: Card) -> CardResponse:
    return CardResponse(
        id=card.id,
        project_id=card.project_id,
        code=card.code,
        title=card.title,
        brief=card.brief,
        acceptance_criteria=list(card.acceptance_criteria),
        column_id=card.column_id,
        branch_name=card.branch_name,
        worktree_path=card.worktree_path,
        retry_count=card.retry_count,
        is_blocked=card.is_blocked,
        plan_id=card.plan_id,
        created_at=card.created_at,
        updated_at=card.updated_at,
    )


def run_summary_response(run: AgentRun) -> RunSummaryResponse:
    return RunSummaryResponse(
        id=run.id,
        role_id=run.role_id,
        status=run.status,
        exit_code=run.exit_code,
        commit_sha=run.commit_sha,
        started_at=run.started_at,
        finished_at=run.finished_at,
        created_at=run.created_at,
    )


def run_response(run: AgentRun) -> AgentRunResponse:
    return AgentRunResponse(
        id=run.id,
        card_id=run.card_id,
        role_id=run.role_id,
        model_used=run.model_used,
        prompt_snapshot=run.prompt_snapshot,
        status=run.status,
        log_text=strip_ansi(run.log_text),
        exit_code=run.exit_code,
        commit_sha=run.commit_sha,
        diff_text=run.diff_text,
        started_at=run.started_at,
        finished_at=run.finished_at,
        created_at=run.created_at,
    )


def handoff_response(report: HandoffReport) -> HandoffReportResponse:
    return HandoffReportResponse(
        id=report.id,
        run_id=report.run_id,
        card_id=report.card_id,
        role_id=report.role_id,
        verdict=report.verdict,
        payload=report.payload,
        created_at=report.created_at,
    )


def card_summary_response(
    card: Card,
    latest_run: AgentRun | None,
) -> CardSummaryResponse:
    base = card_response(card)
    return CardSummaryResponse(
        **base.model_dump(),
        latest_run=run_summary_response(latest_run) if latest_run is not None else None,
    )


def card_detail_response(
    card: Card,
    runs: Sequence[AgentRun],
    handoffs: Sequence[HandoffReport],
) -> CardDetailResponse:
    latest_run = runs[-1] if runs else None
    summary = card_summary_response(card, latest_run)
    return CardDetailResponse(
        **summary.model_dump(),
        runs=[run_response(run) for run in runs],
        handoffs=[handoff_response(report) for report in handoffs],
    )


def plan_draft_response(card: PlanDraftCard) -> PlanDraftCardResponse:
    return PlanDraftCardResponse(
        id=card.id,
        title=card.title,
        brief=card.brief,
        acceptance_criteria=list(card.acceptance_criteria),
        target_files=list(card.target_files),
        selected=card.selected,
        order=card.order,
    )


def plan_response(plan: Plan) -> PlanResponse:
    return PlanResponse(
        id=plan.id,
        project_id=plan.project_id,
        prompt=plan.prompt,
        status=plan.status,
        summary=plan.summary,
        draft_cards=[plan_draft_response(card) for card in plan.draft_cards],
        revision_count=plan.revision_count,
        feedback_history=list(plan.feedback_history),
        log_text=strip_ansi(plan.log_text),
        error_message=plan.error_message,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


def card_diff_response(card: Card, runs: Sequence[AgentRun]) -> CardDiffResponse:
    latest_with_diff = next(
        (run for run in reversed(runs) if run.diff_text is not None),
        None,
    )
    if latest_with_diff is None:
        return CardDiffResponse(
            card_id=card.id,
            run_id=None,
            role_id=None,
            commit_sha=None,
            diff_text="",
        )
    return CardDiffResponse(
        card_id=card.id,
        run_id=latest_with_diff.id,
        role_id=latest_with_diff.role_id,
        commit_sha=latest_with_diff.commit_sha,
        diff_text=latest_with_diff.diff_text or "",
    )
