"""Strict contract for the planner output file `.kumido/plan.json`."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class PlannerTaskPayload(BaseModel):
    """One task proposal emitted by the planner agent."""

    model_config = ConfigDict(extra="forbid")

    title: NonEmptyText
    brief: NonEmptyText
    acceptance_criteria: list[NonEmptyText] = Field(default_factory=list)
    target_files: list[NonEmptyText] = Field(default_factory=list)
    order: int = Field(ge=1)


class PlannerPlanPayload(BaseModel):
    """Strict plan document the planner must write to `.kumido/plan.json`."""

    model_config = ConfigDict(extra="forbid")

    summary: NonEmptyText
    tasks: list[PlannerTaskPayload] = Field(min_length=1)
