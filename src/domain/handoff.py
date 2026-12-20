"""Handoff contract written by every agent to `.kumido/handoff.json`."""

from enum import StrEnum
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field


class Verdict(StrEnum):
    """Outcome of an agent run as reported in its handoff."""

    PASS = "PASS"
    FAIL = "FAIL"
    NEEDS_HUMAN = "NEEDS_HUMAN"


class HandoffFinding(BaseModel):
    """A concrete defect or observation reported by an agent."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    file: str = Field(min_length=1)
    line: int = Field(ge=1)
    severity: str = Field(min_length=1)
    message: str = Field(min_length=1)


class HandoffPayload(BaseModel):
    """Validated shape of `.kumido/handoff.json`."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    role: str = Field(min_length=1)
    verdict: Verdict
    summary: str = Field(min_length=1)
    changed_files: list[str] = Field(default_factory=list)
    commands_run: list[str] = Field(default_factory=list)
    findings: list[HandoffFinding] = Field(default_factory=list)
    artifacts: list[str] = Field(default_factory=list)
