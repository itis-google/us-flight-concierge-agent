# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Structured JSON logging and OpenTelemetry tracing helpers."""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import sys
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor

_STANDARD_LOG_RECORD_ATTRS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "message",
        "module",
        "msecs",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "taskName",
        "thread",
        "threadName",
    }
)

_TRUTHY_ENV_VALUES = frozenset({"1", "true", "yes", "on"})
_console_exporter_configured = False


class JsonLogFormatter(logging.Formatter):
    """Formats Python log records as single-line JSON correlated with OTel trace/span IDs."""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = (
            dt.datetime.fromtimestamp(record.created, tz=dt.UTC)
            .isoformat()
            .replace("+00:00", "Z")
        )

        span = trace.get_current_span()
        span_ctx = span.get_span_context() if span is not None else None
        if span_ctx is not None and span_ctx.is_valid:
            trace_id: str | None = f"{span_ctx.trace_id:032x}"
            span_id: str | None = f"{span_ctx.span_id:016x}"
        else:
            trace_id = None
            span_id = None

        payload: dict[str, Any] = {
            "timestamp": timestamp,
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "trace_id": trace_id,
            "span_id": span_id,
        }

        # Merge structured fields passed via logger.<level>(..., extra={...})
        for key, value in record.__dict__.items():
            if key not in _STANDARD_LOG_RECORD_ATTRS and not key.startswith("_"):
                if key not in payload:
                    payload[key] = value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, default=str)


def _maybe_enable_console_span_export() -> None:
    """Attach a ConsoleSpanExporter when OTEL_CONSOLE_EXPORT=true without overriding existing providers."""
    global _console_exporter_configured
    if _console_exporter_configured:
        return

    raw_flag = os.getenv("OTEL_CONSOLE_EXPORT", "").strip().lower()
    if raw_flag not in _TRUTHY_ENV_VALUES:
        return

    current_provider = trace.get_tracer_provider()
    if isinstance(current_provider, TracerProvider):
        current_provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    else:
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(provider)

    _console_exporter_configured = True


def configure_logging(level: str = "INFO") -> None:
    """Configure JSON structured logging for application loggers and optional console trace export."""
    resolved_level = getattr(logging, (level or "INFO").strip().upper(), logging.INFO)
    app_logger = logging.getLogger("app")
    app_logger.setLevel(resolved_level)
    app_logger.propagate = True

    has_json_handler = any(
        isinstance(getattr(h, "formatter", None), JsonLogFormatter)
        for h in app_logger.handlers
    )
    if not has_json_handler:
        handler = logging.StreamHandler(stream=sys.stderr)
        handler.setLevel(resolved_level)
        handler.setFormatter(JsonLogFormatter())
        app_logger.addHandler(handler)

    _maybe_enable_console_span_export()


def get_logger(name: str = "app") -> logging.Logger:
    """Return a logger under the application hierarchy with JSON formatting configured."""
    configure_logging()
    return logging.getLogger(name)


def get_tracer(name: str = "us_flight_concierge") -> trace.Tracer:
    """Return an OpenTelemetry Tracer without clobbering existing TracerProvider setup."""
    _maybe_enable_console_span_export()
    return trace.get_tracer(name)
