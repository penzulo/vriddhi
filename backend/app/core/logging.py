from __future__ import annotations

import logging
import sys
import traceback as tb_mod
from pathlib import Path


class _TracebackFormatter(logging.Formatter):
    """JSON formatter that renders ``exc_info`` as a ``traceback`` array.

    Instead of escaping a single-line string with ``\\n``, each traceback
    line becomes a separate array element — readable without a log viewer.
    """

    def formatException(self, ei) -> str:
        """Stub — we handle exceptions in ``add_fields`` instead."""
        return ""

    def format(self, record: logging.LogRecord) -> str:
        """Let the parent handle the message, then serialise to JSON."""
        record.message = record.getMessage()
        record.asctime = self.formatTime(record, self.datefmt)
        log_data = self._prepare_log_data(record)
        return self._serialise(log_data)

    # ------------------------------------------------------------------
    # Subclass interface
    # ------------------------------------------------------------------

    def _prepare_log_data(self, record: logging.LogRecord) -> dict:
        """Build the dict to serialise.  Override in subclasses."""
        raise NotImplementedError

    def _serialise(self, data: dict) -> str:
        """Turn the dict into a string.  Override in subclasses."""
        raise NotImplementedError


class _JsonTracebackFormatter(_TracebackFormatter):
    """JSON variant that uses ``python-json-logger`` for field extraction."""

    def __init__(self) -> None:
        super().__init__(datefmt="%Y-%m-%dT%H:%M:%S%z")

    def _prepare_log_data(self, record: logging.LogRecord) -> dict:
        from pythonjsonlogger import jsonlogger

        fmt = jsonlogger.JsonFormatter(
            fmt="%(asctime)s %(name)s %(levelname)s %(message)s",
            datefmt=self.datefmt,
        )
        log_data: dict = {}
        fmt.add_fields(log_data, record, {})
        _remove_and_format_exc(log_data, record)
        return log_data

    def _serialise(self, data: dict) -> str:
        import json

        return json.dumps(data, default=str)


class _PlainTracebackFormatter(_TracebackFormatter):
    """Plain-text variant."""

    def _prepare_log_data(self, record: logging.LogRecord) -> dict:
        log_data = {
            "asctime": getattr(
                record, "asctime", self.formatTime(record, self.datefmt)
            ),
            "name": record.name,
            "levelname": record.levelname,
            "message": record.getMessage(),
        }
        _remove_and_format_exc(log_data, record)
        return log_data

    def _serialise(self, data: dict) -> str:
        parts = [
            data["asctime"],
            f"[{data['levelname']}]",
            data["name"] + ":",
            data["message"],
        ]
        line = " ".join(parts)
        tb = data.get("traceback")
        if tb:
            line += "\n" + "\n".join(tb)
        return line


def _remove_and_format_exc(log_data: dict, record: logging.LogRecord) -> None:
    """Convert ``exc_info`` / ``exc_text`` into a ``traceback`` list."""
    exc = record.exc_info or record.exc_text
    if not exc:
        return
    if isinstance(exc, tuple):
        lines = tb_mod.format_exception(*exc)
        # format_exception returns lines with trailing newlines
        lines = [ln.rstrip("\n") for ln in lines]
    elif isinstance(exc, str):
        lines = exc.splitlines()
    else:
        lines = str(exc).splitlines()
    log_data["traceback"] = lines


def _build_formatter(fmt: str) -> logging.Formatter:
    if fmt == "json":
        return _JsonTracebackFormatter()
    return _PlainTracebackFormatter()


def _add_file_handler_if_configured(
    logger: logging.Logger, *, level: str, fmt: str, log_file: str | None
) -> str | None:
    """If ``log_file`` is set, add a FileHandler writing JSONL to that path.
    Returns the handler name for dictConfig or None."""
    if not log_file:
        return None

    path = Path(log_file)
    path.parent.mkdir(parents=True, exist_ok=True)

    handler = logging.FileHandler(str(path), mode="a", encoding="utf-8")
    handler.setLevel(level.upper())
    handler.setFormatter(_build_formatter(fmt))
    logger.addHandler(handler)
    return None


def setup_logging(
    *, level: str = "INFO", fmt: str = "json", log_file: str | None = None
) -> None:
    """Configure root logger for JSON (or plain-text) output.

    Writes to stdout and optionally to a JSONL file when ``log_file`` is set.
    Idempotent — safe to call multiple times.
    """
    logger = logging.getLogger()
    if logger.handlers:
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level.upper())
    handler.setFormatter(_build_formatter(fmt))
    logger.addHandler(handler)

    _add_file_handler_if_configured(logger, level=level, fmt=fmt, log_file=log_file)

    logger.setLevel(level.upper())


def get_uvicorn_log_config(
    *, level: str = "INFO", fmt: str = "json", log_file: str | None = None
) -> dict:
    """Return a ``logging.config.dictConfig``-compatible dict for uvicorn.

    Pass the return value as ``log_config`` to ``uvicorn.run()`` so that
    uvicorn's own loggers (``uvicorn``, ``uvicorn.error``,
    ``uvicorn.access``) emit JSON alongside the application's loggers.

    When ``log_file`` is set a FileHandler writing JSONL is added alongside
    the existing console handler. The parent directory is created on the
    first call.
    """
    if fmt == "json":
        formatter_cls = "app.core.logging._JsonTracebackFormatter"
    else:
        formatter_cls = "app.core.logging._PlainTracebackFormatter"

    handlers: dict[str, dict] = {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "stream": "ext://sys.stdout",
        },
    }

    handler_keys = ["console"]

    if log_file:
        path = Path(log_file)
        path.parent.mkdir(parents=True, exist_ok=True)

        handlers["file"] = {
            "class": "logging.FileHandler",
            "formatter": "json",
            "filename": log_file,
            "mode": "a",
            "encoding": "utf-8",
        }
        handler_keys = ["console", "file"]

    config: dict = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "json": {
                "()": formatter_cls,
            },
        },
        "handlers": handlers,
        "loggers": {
            "uvicorn": {
                "handlers": handler_keys,
                "level": level.upper(),
                "propagate": False,
            },
            "uvicorn.error": {
                "handlers": handler_keys,
                "level": level.upper(),
                "propagate": False,
            },
            "uvicorn.access": {
                "handlers": handler_keys,
                "level": level.upper(),
                "propagate": False,
            },
        },
        "root": {
            "handlers": handler_keys,
            "level": level.upper(),
        },
    }

    return config
