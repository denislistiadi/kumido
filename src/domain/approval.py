"""Approval modes for cards waiting in a manual pre-done column."""

from enum import StrEnum


class ApproveMode(StrEnum):
    """How a manual approval treats the card branch and local repository."""

    KEEP_BRANCH = "keep_branch"
    MERGE = "merge"
