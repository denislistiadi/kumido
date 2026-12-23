"""Explicit mapping between ORM models and pure domain entities."""

from uuid import UUID

from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card
from src.domain.entities.handoff_report import HandoffReport
from src.domain.entities.plan import Plan, PlanDraftCard, PlanStatus
from src.domain.entities.project import Project
from src.domain.handoff import HandoffPayload, Verdict
from src.infrastructure.db.models import (
    AgentRunModel,
    AuditEventModel,
    CardModel,
    HandoffReportModel,
    PlanModel,
    ProjectModel,
)


def project_to_domain(model: ProjectModel) -> Project:
    return Project(
        id=model.id,
        name=model.name,
        slug=model.slug,
        repo_url=model.repo_url,
        card_prefix=model.card_prefix,
        next_card_seq=model.next_card_seq,
        default_branch=model.default_branch,
        workflow_name=model.workflow_name,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def apply_project(entity: Project, model: ProjectModel) -> None:
    model.id = entity.id
    model.name = entity.name
    model.slug = entity.slug
    model.repo_url = entity.repo_url
    model.card_prefix = entity.card_prefix
    model.next_card_seq = entity.next_card_seq
    model.default_branch = entity.default_branch
    model.workflow_name = entity.workflow_name


def card_to_domain(model: CardModel) -> Card:
    return Card(
        id=model.id,
        project_id=model.project_id,
        code=model.code,
        title=model.title,
        brief=model.brief,
        column_id=model.column_id,
        acceptance_criteria=list(model.acceptance_criteria),
        branch_name=model.branch_name,
        worktree_path=model.worktree_path,
        retry_count=model.retry_count,
        is_blocked=model.is_blocked,
        plan_id=model.plan_id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def apply_card(entity: Card, model: CardModel) -> None:
    model.id = entity.id
    model.project_id = entity.project_id
    model.code = entity.code
    model.title = entity.title
    model.brief = entity.brief
    model.acceptance_criteria = list(entity.acceptance_criteria)
    model.column_id = entity.column_id
    model.branch_name = entity.branch_name
    model.worktree_path = entity.worktree_path
    model.retry_count = entity.retry_count
    model.is_blocked = entity.is_blocked
    model.plan_id = entity.plan_id
    if entity.created_at is not None:
        model.created_at = entity.created_at


def plan_draft_to_json(card: PlanDraftCard) -> dict[str, object]:
    return {
        "id": str(card.id),
        "title": card.title,
        "brief": card.brief,
        "acceptance_criteria": list(card.acceptance_criteria),
        "target_files": list(card.target_files),
        "selected": card.selected,
        "order": card.order,
    }


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]


def plan_draft_from_json(raw: dict[str, object]) -> PlanDraftCard:
    raw_id = raw.get("id")
    if not isinstance(raw_id, str):
        raise ValueError(f"Draft card id must be a string: {raw_id!r}")
    raw_order = raw.get("order", 1)
    order = raw_order if isinstance(raw_order, int) else 1
    return PlanDraftCard(
        id=UUID(raw_id),
        title=str(raw.get("title", "")),
        brief=str(raw.get("brief", "")),
        acceptance_criteria=_string_list(raw.get("acceptance_criteria", [])),
        target_files=_string_list(raw.get("target_files", [])),
        selected=bool(raw.get("selected", True)),
        order=order,
    )


def plan_to_domain(model: PlanModel) -> Plan:
    return Plan(
        id=model.id,
        project_id=model.project_id,
        prompt=model.prompt,
        status=PlanStatus(model.status),
        summary=model.summary,
        draft_cards=[plan_draft_from_json(item) for item in model.draft_cards],
        revision_count=model.revision_count,
        feedback_history=list(model.feedback_history),
        log_text=model.log_text,
        error_message=model.error_message,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def apply_plan(entity: Plan, model: PlanModel) -> None:
    model.id = entity.id
    model.project_id = entity.project_id
    model.prompt = entity.prompt
    model.status = entity.status.value
    model.summary = entity.summary
    model.draft_cards = [plan_draft_to_json(card) for card in entity.draft_cards]
    model.revision_count = entity.revision_count
    model.feedback_history = list(entity.feedback_history)
    model.log_text = entity.log_text
    model.error_message = entity.error_message


def agent_run_to_domain(model: AgentRunModel) -> AgentRun:
    return AgentRun(
        id=model.id,
        card_id=model.card_id,
        role_id=model.role_id,
        model_used=model.model_used,
        prompt_snapshot=model.prompt_snapshot,
        status=AgentRunStatus(model.status),
        log_text=model.log_text,
        exit_code=model.exit_code,
        commit_sha=model.commit_sha,
        diff_text=model.diff_text,
        started_at=model.started_at,
        finished_at=model.finished_at,
        created_at=model.created_at,
    )


def apply_agent_run(entity: AgentRun, model: AgentRunModel) -> None:
    model.id = entity.id
    model.card_id = entity.card_id
    model.role_id = entity.role_id
    model.model_used = entity.model_used
    model.prompt_snapshot = entity.prompt_snapshot
    model.status = entity.status.value
    model.log_text = entity.log_text
    model.exit_code = entity.exit_code
    model.commit_sha = entity.commit_sha
    model.diff_text = entity.diff_text
    model.started_at = entity.started_at
    model.finished_at = entity.finished_at


def handoff_report_to_domain(model: HandoffReportModel) -> HandoffReport:
    return HandoffReport(
        id=model.id,
        run_id=model.run_id,
        card_id=model.card_id,
        role_id=model.role_id,
        verdict=Verdict(model.verdict),
        payload=HandoffPayload.model_validate(model.payload),
        created_at=model.created_at,
    )


def apply_handoff_report(entity: HandoffReport, model: HandoffReportModel) -> None:
    model.id = entity.id
    model.run_id = entity.run_id
    model.card_id = entity.card_id
    model.role_id = entity.role_id
    model.verdict = entity.verdict.value
    model.payload = entity.payload.model_dump(mode="json")


def audit_event_to_domain(model: AuditEventModel) -> AuditEvent:
    return AuditEvent(
        id=model.id,
        card_id=model.card_id,
        actor=model.actor,
        event_type=model.event_type,
        metadata=dict(model.event_metadata),
        created_at=model.created_at,
    )


def apply_audit_event(entity: AuditEvent, model: AuditEventModel) -> None:
    model.id = entity.id
    model.card_id = entity.card_id
    model.actor = entity.actor
    model.event_type = entity.event_type
    model.event_metadata = dict(entity.metadata)
