"""Centralized logging utilities.

Goals:
- Clean, structured logs in production (Cloud Run / Cloud Logging friendly)
- More verbose, readable logs in development
- Request/job/user correlation IDs available everywhere
- Optional Slack alerts for error-level logs

Configuration (env vars):
- APP_ENV: development|production (default: development)
- LOG_LEVEL: DEBUG|INFO|WARNING|ERROR (default: DEBUG in dev, INFO in prod)
- LOG_FORMAT: console|json (default: console in dev, json in prod)
- LOG_REQUESTS: 1 to log every request (default: 1 in dev, 0 in prod)
- LOG_SLOW_REQUEST_MS: log requests slower than this even when LOG_REQUESTS=0 (default: 250)
- LOG_THIRD_PARTY_LEVEL: log level for noisy libs like httpx/uvicorn.access (default: WARNING)
- SLACK_WEBHOOK_URL: if set, send error alerts to Slack
- SLACK_ALERT_LEVEL: minimum level to alert (default: ERROR)
- SLACK_ALERT_DEDUP_SECONDS: dedupe window per unique message (default: 60)
"""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
import urllib.request
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any, Dict, Optional


# =====================================================
# Context variables for correlation
# =====================================================

request_id_var: ContextVar[Optional[str]] = ContextVar("request_id", default=None)
user_id_var: ContextVar[Optional[str]] = ContextVar("user_id", default=None)
job_id_var: ContextVar[Optional[str]] = ContextVar("job_id", default=None)


def bind_log_context(
    *,
    request_id: Optional[str] = None,
    user_id: Optional[str] = None,
    job_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Bind correlation fields to the current context.

    Returns tokens so callers can safely reset later.
    """
    tokens: Dict[str, Any] = {}
    if request_id is not None:
        tokens["request_id"] = request_id_var.set(request_id)
    if user_id is not None:
        tokens["user_id"] = user_id_var.set(user_id)
    if job_id is not None:
        tokens["job_id"] = job_id_var.set(job_id)
    return tokens


def reset_log_context(tokens: Dict[str, Any]) -> None:
    """Reset context vars using tokens returned from bind_log_context."""
    token = tokens.get("request_id")
    if token is not None:
        try:
            request_id_var.reset(token)
        except RuntimeError:
            # A ContextVar token can only be used once. If something upstream
            # already reset it, don't let logging cleanup crash the request.
            pass

    token = tokens.get("user_id")
    if token is not None:
        try:
            user_id_var.reset(token)
        except RuntimeError:
            pass

    token = tokens.get("job_id")
    if token is not None:
        try:
            job_id_var.reset(token)
        except RuntimeError:
            pass


# =====================================================
# Formatters
# =====================================================

_STANDARD_ATTRS = {
    "name",
    "msg",
    "args",
    "levelname",
    "levelno",
    "pathname",
    "filename",
    "module",
    "exc_info",
    "exc_text",
    "stack_info",
    "lineno",
    "funcName",
    "created",
    "msecs",
    "relativeCreated",
    "thread",
    "threadName",
    "processName",
    "process",
}


class _ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        if not getattr(record, "request_id", None):
            record.request_id = request_id_var.get() or "-"
        if not getattr(record, "user_id", None):
            record.user_id = user_id_var.get() or "-"
        if not getattr(record, "job_id", None):
            record.job_id = job_id_var.get() or "-"
        record.app_env = os.getenv("APP_ENV", "development")
        return True


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "user_id": getattr(record, "user_id", "-"),
            "job_id": getattr(record, "job_id", "-"),
            "app_env": getattr(record, "app_env", os.getenv("APP_ENV", "development")),
        }

        # Include any extra fields passed via logger(..., extra={...})
        for key, value in record.__dict__.items():
            if key in _STANDARD_ATTRS:
                continue
            if key in payload:
                continue
            # Avoid dumping huge/complex objects blindly
            if isinstance(value, (str, int, float, bool)) or value is None:
                payload[key] = value
            else:
                payload[key] = str(value)

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False)


# =====================================================
# Slack alerts (optional)
# =====================================================

class _SlackWebhookHandler(logging.Handler):
    def __init__(
        self,
        webhook_url: str,
        level: int = logging.ERROR,
        dedup_seconds: int = 60,
        timeout_seconds: float = 3.0,
    ) -> None:
        super().__init__(level=level)
        self._webhook_url = webhook_url
        self._dedup_seconds = max(0, int(dedup_seconds))
        self._timeout_seconds = float(timeout_seconds)
        self._dedup_cache: Dict[str, float] = {}
        self._lock = threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = record.getMessage()
            key = f"{record.levelname}:{record.name}:{message}"

            now = time.time()
            with self._lock:
                last = self._dedup_cache.get(key)
                if last and (now - last) < self._dedup_seconds:
                    return
                self._dedup_cache[key] = now

            payload = {
                "text": (
                    f"*{os.getenv('APP_ENV', 'development').upper()}* "
                    f"`{record.levelname}` {record.name}\n"
                    f"req={getattr(record, 'request_id', '-')}, "
                    f"job={getattr(record, 'job_id', '-')}, "
                    f"user={getattr(record, 'user_id', '-')}\n"
                    f"{message}"
                )
            }

            if record.exc_info:
                payload["text"] += "\n```\n" + self.formatException(record.exc_info)[:3500] + "\n```"

            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                self._webhook_url,
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            def _send() -> None:
                try:
                    with urllib.request.urlopen(req, timeout=self._timeout_seconds) as resp:
                        _ = resp.read()
                except Exception:
                    # Never raise from logging.
                    return

            threading.Thread(target=_send, daemon=True).start()

        except Exception:
            return


# =====================================================
# Public API
# =====================================================


def _parse_level(level: str, default: int) -> int:
    try:
        return int(getattr(logging, str(level).upper()))
    except Exception:
        return default


def configure_logging(*, force: bool = False) -> None:
    """Configure root logging exactly once (unless force=True)."""
    root = logging.getLogger()
    if getattr(root, "_lua_logging_configured", False) and not force:
        return

    app_env = os.getenv("APP_ENV", "development").lower().strip()
    is_prod = app_env in {"prod", "production"}

    default_level = "INFO" if is_prod else "DEBUG"
    log_level = os.getenv("LOG_LEVEL", default_level)
    root.setLevel(_parse_level(log_level, logging.INFO))

    log_format = os.getenv("LOG_FORMAT", "json" if is_prod else "console").lower().strip()
    third_party_level = os.getenv("LOG_THIRD_PARTY_LEVEL", "WARNING")

    # Clear existing handlers to avoid double-logging.
    root.handlers = []

    handler = logging.StreamHandler(stream=sys.stdout)
    handler.addFilter(_ContextFilter())

    if log_format == "json":
        handler.setFormatter(_JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                fmt="%(asctime)s %(levelname)s %(name)s [req=%(request_id)s job=%(job_id)s user=%(user_id)s] %(message)s",
                datefmt="%H:%M:%S",
            )
        )

    root.addHandler(handler)

    # Noise controls
    noisy = [
        "httpx",
        "httpcore",
        "prisma",
        "prisma._base_client",
        "prisma._builder",
        "prisma.engine",
        "prisma.engine._http",
        "prisma.engine._query",
        "prisma.engine.utils",
        "watchfiles",
        "e2b",
        "asyncpg",
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
    ]

    noisy_level = _parse_level(third_party_level, logging.WARNING)
    for name in noisy:
        logging.getLogger(name).setLevel(noisy_level)

    # Some libraries (notably Prisma) may create child loggers with an explicit
    # DEBUG level. Clamp any existing prisma.* loggers to the configured
    # third-party level to avoid log storms during connection retries.
    for name in list(logging.root.manager.loggerDict.keys()):
        if str(name).startswith("prisma"):
            logging.getLogger(name).setLevel(noisy_level)

    # Optional Slack alerts
    webhook = os.getenv("SLACK_WEBHOOK_URL")
    if webhook:
        alert_level = _parse_level(os.getenv("SLACK_ALERT_LEVEL", "ERROR"), logging.ERROR)
        dedup = int(os.getenv("SLACK_ALERT_DEDUP_SECONDS", "60"))
        slack_handler = _SlackWebhookHandler(webhook_url=webhook, level=alert_level, dedup_seconds=dedup)
        slack_handler.addFilter(_ContextFilter())
        root.addHandler(slack_handler)

    root._lua_logging_configured = True  # type: ignore[attr-defined]


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """Get a logger after ensuring global logging is configured."""
    configure_logging()
    return logging.getLogger(name or "api")
