"""Unit tests for sanitizing captured process logs."""

from src.infrastructure.log_sanitize import append_log_line, strip_ansi


def test_strip_ansi_removes_sgr_and_csi_escape_sequences() -> None:
    assert strip_ansi("\x1b[32mhello\x1b[0m") == "hello"
    assert strip_ansi("\x1b[2K\x1b[1;31merror\x1b[0m: bad") == "error: bad"


def test_strip_ansi_removes_osc_sequences_and_keeps_plain_text() -> None:
    assert strip_ansi("\x1b]0;window title\x07hello") == "hello"
    assert strip_ansi("plain text") == "plain text"


def test_append_log_line_strips_ansi_for_stream_and_persisted_buffer() -> None:
    lines: list[str] = []

    clean = append_log_line(lines, "\x1b[36mline with color\x1b[0m")

    assert clean == "line with color"
    assert lines == ["line with color\n"]
