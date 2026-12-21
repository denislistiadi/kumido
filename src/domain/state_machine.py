"""Config-driven workflow state machine."""

from dataclasses import dataclass
from enum import StrEnum

from src.domain.entities.card import Card
from src.domain.errors import CardBlockedError, InvalidTransitionError
from src.domain.workflow import ColumnDefinition, ColumnMode, WorkflowDefinition


class AgentOutcome(StrEnum):
    """Normalized outcome of an agent run used to resolve transitions."""

    PASS = "pass"
    FAIL = "fail"
    NEEDS_HUMAN = "needs_human"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class TransitionDecision:
    """The transition chosen by the workflow for a card."""

    next_column: str
    trigger_agent: str | None = None
    retry_incremented: bool = False
    card_blocked: bool = False
    clears_block: bool = False

    def apply_to(self, card: Card) -> None:
        """Apply the decision's state changes to a card entity."""
        card.column_id = self.next_column
        if self.retry_incremented:
            card.retry_count += 1
        if self.card_blocked:
            card.is_blocked = True
        if self.clears_block:
            card.is_blocked = False
            card.retry_count = 0


class WorkflowStateMachine:
    """Resolve manual and agent-driven transitions from a workflow definition."""

    def __init__(self, workflow: WorkflowDefinition) -> None:
        self._workflow = workflow

    @property
    def initial_column_id(self) -> str:
        """Return the single column configured as the workflow entry point."""
        return self._workflow.initial_column.id

    def transition(self, card: Card, target_column: str) -> TransitionDecision:
        """Validate and resolve a manual card move.

        Blocked cards may be recovered manually, but only by leaving a
        non-initial manual column for a non-terminal target. This keeps the
        initial column and terminal approval paths protected while allowing
        the configured `blocked` recovery transitions.
        """
        current = self._column(card.column_id)
        if current.mode is not ColumnMode.MANUAL:
            if card.is_blocked:
                raise CardBlockedError(f"Card {card.code} is blocked and cannot transition")
            raise InvalidTransitionError(
                f"Column {current.id!r} is agent-controlled and cannot be moved manually"
            )
        if target_column not in current.transitions.manual:
            raise InvalidTransitionError(
                f"Column {current.id!r} does not allow manual transition to {target_column!r}"
            )
        target = self._column(target_column)
        if card.is_blocked:
            if current.initial or target.terminal:
                raise CardBlockedError(
                    f"Card {card.code} is blocked and cannot transition to {target_column!r}"
                )
            return self._decision_for_target(target_column, clears_block=True)
        return self._decision_for_target(target_column)

    def transition_on_outcome(self, card: Card, outcome: AgentOutcome) -> TransitionDecision:
        """Resolve an agent-driven transition from a handoff verdict or error."""
        self._ensure_not_blocked(card)
        current = self._column(card.column_id)
        if current.mode is not ColumnMode.AGENT:
            raise InvalidTransitionError(
                f"Column {current.id!r} is manual and cannot process agent outcomes"
            )

        transitions = current.transitions
        if outcome is AgentOutcome.FAIL and transitions.on_retries_exhausted is not None:
            return self._retry_or_block(card, current)

        target = self._outcome_target(current, outcome)
        if target is None:
            raise InvalidTransitionError(
                f"Column {current.id!r} has no transition configured for outcome "
                f"{outcome.value!r}"
            )
        return self._decision_for_target(target)

    def _retry_or_block(self, card: Card, column: ColumnDefinition) -> TransitionDecision:
        transitions = column.transitions
        if card.retry_count < self._workflow.max_retries:
            assert transitions.on_fail is not None
            return self._decision_for_target(transitions.on_fail, retry_incremented=True)

        assert transitions.on_retries_exhausted is not None
        return self._decision_for_target(
            transitions.on_retries_exhausted,
            card_blocked=True,
        )

    def _decision_for_target(
        self,
        target_column: str,
        *,
        retry_incremented: bool = False,
        card_blocked: bool = False,
        clears_block: bool = False,
    ) -> TransitionDecision:
        target = self._column(target_column)
        trigger_agent = (
            target.agent
            if target.mode is ColumnMode.AGENT and not card_blocked
            else None
        )
        return TransitionDecision(
            next_column=target.id,
            trigger_agent=trigger_agent,
            retry_incremented=retry_incremented,
            card_blocked=card_blocked,
            clears_block=clears_block,
        )

    @staticmethod
    def _outcome_target(column: ColumnDefinition, outcome: AgentOutcome) -> str | None:
        transitions = column.transitions
        targets: dict[AgentOutcome, str | None] = {
            AgentOutcome.PASS: transitions.on_pass,
            AgentOutcome.FAIL: transitions.on_fail,
            AgentOutcome.NEEDS_HUMAN: transitions.on_needs_human,
            AgentOutcome.ERROR: transitions.on_error,
        }
        return targets[outcome]

    def _column(self, column_id: str) -> ColumnDefinition:
        column = self._workflow.columns.get(column_id)
        if column is None:
            raise InvalidTransitionError(
                f"Column {column_id!r} is not defined in workflow {self._workflow.name!r}"
            )
        return column

    @staticmethod
    def _ensure_not_blocked(card: Card) -> None:
        if card.is_blocked:
            raise CardBlockedError(f"Card {card.code} is blocked and cannot transition")
