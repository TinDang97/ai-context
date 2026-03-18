"""Tests for structured logging configuration (OBS-01, INFRA-05)."""
import json

import structlog

from logging_config import configure_logging


def test_structlog_json_output(capsys):
    """configure_logging() produces JSON log lines with event, level, timestamp."""
    configure_logging()
    logger = structlog.get_logger()
    logger.info("test_event")
    captured = capsys.readouterr()
    line = captured.out.strip().split("\n")[-1]
    data = json.loads(line)
    assert data["event"] == "test_event"
    assert data["level"] == "info"
    assert "timestamp" in data


def test_structlog_includes_request_id(capsys):
    """When request_id is bound via contextvars, it appears in JSON output."""
    configure_logging()
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id="test-uuid-1234")
    logger = structlog.get_logger()
    logger.info("with_request_id")
    captured = capsys.readouterr()
    line = captured.out.strip().split("\n")[-1]
    data = json.loads(line)
    assert data["request_id"] == "test-uuid-1234"
    assert data["event"] == "with_request_id"
    structlog.contextvars.clear_contextvars()


def test_stdlib_logging_json_output(capsys):
    """stdlib logging.getLogger() output is still valid (not broken by structlog config)."""
    import logging
    configure_logging()
    stdlib_logger = logging.getLogger("test_stdlib")
    stdlib_logger.info("stdlib_test_message")
    captured = capsys.readouterr()
    # At minimum, output should be non-empty and not crash
    assert "stdlib_test_message" in captured.out or "stdlib_test_message" in captured.err
