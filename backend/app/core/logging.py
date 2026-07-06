from __future__ import annotations

import logging
import sys


def setup_logging(*, level: str = "INFO", fmt: str = "json") -> None:
    """Configure root logger for JSON (or plain-text) output.

    Only configures if the root logger has no handlers yet, making it
    safe to call multiple times (idempotent).
    """
    logger = logging.getLogger()
    if logger.handlers:
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level.upper())

    if fmt == "json":
        from pythonjsonlogger import jsonlogger  # noqa: PLC0415

        formatter = jsonlogger.JsonFormatter(
            fmt="%(asctime)s %(name)s %(levelname)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
    else:
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        )

    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(level.upper())


def get_uvicorn_log_config(*, level: str = "INFO", fmt: str = "json") -> dict:
    """Return a ``logging.config.dictConfig``-compatible dict for uvicorn.

    Pass the return value as ``log_config`` to ``uvicorn.run()`` so that
    uvicorn's own loggers (``uvicorn``, ``uvicorn.error``,
    ``uvicorn.access``) emit JSON alongside the application's loggers.
    """
    if fmt == "json":
        formatter_cls = "pythonjsonlogger.jsonlogger.JsonFormatter"
        fmt_str = "%(asctime)s %(name)s %(levelname)s %(message)s"
        datefmt = "%Y-%m-%dT%H:%M:%S%z"
    else:
        formatter_cls = "logging.Formatter"
        fmt_str = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        datefmt = None

    config: dict = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "json": {
                "()": formatter_cls,
                "fmt": fmt_str,
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "json",
                "stream": "ext://sys.stdout",
            },
        },
        "loggers": {
            "uvicorn": {
                "handlers": ["console"],
                "level": level.upper(),
                "propagate": False,
            },
            "uvicorn.error": {
                "handlers": ["console"],
                "level": level.upper(),
                "propagate": False,
            },
            "uvicorn.access": {
                "handlers": ["console"],
                "level": level.upper(),
                "propagate": False,
            },
        },
        "root": {
            "handlers": ["console"],
            "level": level.upper(),
        },
    }

    if datefmt:
        config["formatters"]["json"]["datefmt"] = datefmt  # type: ignore[literal-required]

    return config
