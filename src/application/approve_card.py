"""Approve a card on a manual pre-done column and schedule worktree cleanup."""

from uuid import UUID, uuid4

from src.domain.approval import ApproveMode
from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card
from src.domain.errors import (
    CardNotFoundError,
    ProjectNotFoundError,
    WorkingTreeDirtyError,
)
from src.domain.ports.queue import JobQueue
from src.domain.ports.repositories import (
    AuditEventRepository,
    CardRepository,
    ProjectRepository,
)
from src.domain.ports.worktree import LocalBranchApprover
from src.domain.state_machine import WorkflowStateMachine


class ApproveCardUseCase:
    """Move an approved manual card to done, optionally merging its local branch."""

    def __init__(
        self,
        cards: CardRepository,
        projects: ProjectRepository,
        audit_events: AuditEventRepository,
        queue: JobQueue,
        state_machine: WorkflowStateMachine,
        branch_approver: LocalBranchApprover,
    ) -> None:
        self._cards = cards
        self._projects = projects
        self._audit_events = audit_events
        self._queue = queue
        self._state_machine = state_machine
        self._branch_approver = branch_approver

    async def execute(
        self,
        card_id: UUID,
        *,
        mode: ApproveMode = ApproveMode.KEEP_BRANCH,
    ) -> Card:
        card = await self._cards.get_by_id(card_id)
        if card is None:
            raise CardNotFoundError(card_id)
        project = await self._projects.get_by_id(card.project_id)
        if project is None:
            raise ProjectNotFoundError(card.project_id)

        previous_column = card.column_id
        decision = self._state_machine.transition(card, "done")

        has_worktree = card.worktree_path is not None or card.branch_name is not None
        branch_name = card.branch_name or f"kumido/{card.code.lower()}"
        if mode is ApproveMode.MERGE and has_worktree:
            dirty = await self._branch_approver.is_default_branch_dirty(
                project.slug,
                project.repo_url,
                default_branch=project.default_branch,
            )
            if dirty:
                raise WorkingTreeDirtyError(project.default_branch)
            await self._branch_approver.merge_card_branch(
                project.slug,
                project.repo_url,
                branch_name,
                default_branch=project.default_branch,
            )

        decision.apply_to(card)
        saved = await self._cards.save(card)

        await self._audit_events.record(
            AuditEvent(
                id=uuid4(),
                card_id=saved.id,
                actor="human",
                event_type="card.approved",
                metadata={
                    "from": previous_column,
                    "to": saved.column_id,
                    "code": saved.code,
                    "mode": mode.value,
                    "branch": branch_name if has_worktree else None,
                },
            )
        )
        if has_worktree:
            await self._queue.enqueue_worktree_cleanup(
                saved.id,
                keep_branch=mode is ApproveMode.KEEP_BRANCH,
            )
        return saved
