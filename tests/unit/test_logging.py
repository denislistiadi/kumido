"""Unit tests for JSON structured logging."""

import json

import pytest
import structlog

from src.logging import configure_logging


def test_configure_logging_emits_json_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")

    structlog.get_logger("test").info("card.moved", card_id="KMD-1", column="coding")

    output = capsys.readouterr().out.strip()
    payload = json.loads(output)
    assert payload["event"] == "card.moved"
    assert payload["level"] == "info"
    assert payload["card_id"] == "KMD-1"
    assert payload["column"] == "coding"
    assert "timestamp" in payload


def test_configure_logging_filters_messages_below_level(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("WARNING")
    logger = structlog.get_logger("test")

    logger.info("hidden")
    logger.warning("visible")

    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["event"] == "visible"


def test_configure_logging_rejects_unknown_level() -> None:
    with pytest.raises(ValueError, match="Unknown log level"):
        configure_logging("LOUD")
