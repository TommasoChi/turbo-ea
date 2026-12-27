"""The log formatters and the root-logger setup (``app/core/logging_config.py``)."""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid

import pytest

from app.core.logging_config import JSONFormatter, configure_logging, log_field

CREATED = 1767323045.5  # 2026-01-02T03:04:05.500000 UTC
NOISY = ("uvicorn.access", "sqlalchemy.engine", "alembic")


@pytest.fixture
def root():
    """The root logger, put back exactly as it was afterwards."""
    logger = logging.getLogger()
    handlers, level = logger.handlers[:], logger.level
    noisy = {name: logging.getLogger(name).level for name in NOISY}
    yield logger
    logger.handlers[:] = handlers
    logger.setLevel(level)
    for name, value in noisy.items():
        logging.getLogger(name).setLevel(value)


def _record(msg="hello %s", args=("world",), exc_info=None, **extra):
    record = logging.LogRecord("turboea.x", logging.WARNING, __file__, 1, msg, args, exc_info)
    record.created = CREATED
    record.__dict__.update(extra)
    return record


class TestLogField:
    def test_line_breaks_are_escaped(self):
        assert log_field("a\rb\nc\r\n") == "a\\rb\\nc\\r\\n"

    def test_a_non_string_is_rendered(self):
        assert log_field(5) == "5"


class TestJsonFormatter:
    def test_the_whole_entry(self):
        line = JSONFormatter().format(_record())
        assert "\n" not in line
        assert json.loads(line) == {
            "timestamp": "2026-01-02T03:04:05.500000+00:00",
            "level": "WARNING",
            "logger": "turboea.x",
            "message": "hello world",
        }

    def test_an_exception_is_formatted_into_the_entry(self):
        try:
            raise ValueError("boom")
        except ValueError:
            exc_info = sys.exc_info()
        entry = json.loads(JSONFormatter().format(_record(exc_info=exc_info)))
        assert entry["exception"] == logging.Formatter().formatException(exc_info)
        assert entry["exception"].endswith("ValueError: boom")

    def test_an_empty_exc_info_adds_no_exception(self):
        entry = json.loads(JSONFormatter().format(_record(exc_info=(None, None, None))))
        assert "exception" not in entry

    def test_the_request_id_is_stringified(self):
        request_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
        entry = json.loads(JSONFormatter().format(_record(request_id=request_id)))
        assert entry["request_id"] == "00000000-0000-0000-0000-000000000001"
        assert set(entry) == {"timestamp", "level", "logger", "message", "request_id"}


class TestConfigureLogging:
    def test_the_defaults_are_readable_development_logs_at_info(self, root):
        root.setLevel(logging.CRITICAL)
        configure_logging()
        assert root.level == logging.INFO
        (handler,) = root.handlers
        assert type(handler) is logging.StreamHandler
        assert handler.stream is sys.stdout
        assert type(handler.formatter) is logging.Formatter
        clock = time.strftime("%H:%M:%S", time.localtime(CREATED))
        assert handler.format(_record()) == f"{clock} WARNING  turboea.x — hello world"

    @pytest.mark.parametrize("environment", ["production", "Development", "staging"])
    def test_any_other_environment_logs_json(self, root, environment):
        configure_logging(environment=environment)
        (handler,) = root.handlers
        assert type(handler.formatter) is JSONFormatter
        assert handler.stream is sys.stdout

    @pytest.mark.parametrize(
        ("level", "expected"),
        [("debug", logging.DEBUG), ("ERROR", logging.ERROR), ("nonsense", logging.INFO)],
    )
    def test_the_level_is_case_insensitive_and_falls_back_to_info(self, root, level, expected):
        root.setLevel(logging.CRITICAL)
        configure_logging(level=level)
        assert root.level == expected

    def test_every_existing_handler_is_replaced(self, root):
        old = [logging.NullHandler(), logging.NullHandler(), logging.NullHandler()]
        for handler in old:
            root.addHandler(handler)
        configure_logging()
        assert len(root.handlers) == 1
        assert not set(old) & set(root.handlers)

    def test_noisy_libraries_are_quieted(self, root):
        for name in NOISY:
            logging.getLogger(name).setLevel(logging.DEBUG)
        configure_logging(level="DEBUG")
        assert [logging.getLogger(name).level for name in NOISY] == [
            logging.WARNING,
            logging.WARNING,
            logging.INFO,
        ]
        assert root.level == logging.DEBUG
