"""Sanitize subprocess output before logs are streamed or persisted."""

import re

_ANSI_ESCAPE_RE = re.compile(
    r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])"
)


def strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences from captured process output."""
    if "\x1b" not in text:
        return text
    return _ANSI_ESCAPE_RE.sub("", text)


def append_log_line(log_lines: list[str], line: str) -> str:
    """Sanitize a log line, append it to the persisted buffer, and return it."""
    clean_line = strip_ansi(line)
    log_lines.append(f"{clean_line}\n")
    return clean_line
