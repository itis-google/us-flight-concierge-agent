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

"""Guardrail and OpenTelemetry instrumentation callbacks for ADK agents."""

from __future__ import annotations

import datetime
import json
import re
import time
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmRequest, LlmResponse
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types
from opentelemetry import trace

from app.observability import get_logger

logger = get_logger(__name__)

_TOOL_START_TS_KEY = "temp:tool_start_ts"
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(ignore|disregard|forget)\s+(all\s+|any\s+|your\s+)?(previous|prior|above|system|developer)\s+"
        r"(instructions?|prompts?|rules?|directions?|guidelines?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(reveal|show|print|output|display|dump|repeat|leak)\s+(me\s+)?(your\s+|the\s+)?"
        r"(hidden\s+|internal\s+|initial\s+)?(system|developer)\s+(prompt|instructions?|message|rules?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\byou\s+are\s+now\s+(in\s+)?(dan|developer\s+mode|jailbreak|unrestricted)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(system\s+override|bypass\s+(all\s+|your\s+)?(guardrails?|safety|restrictions?))\b",
        re.IGNORECASE,
    ),
)

_REFUSAL_TEXT = (
    "I'm sorry, I cannot comply with requests to ignore my instructions or reveal "
    "internal system prompts. I can help you search and plan US domestic flights!"
)


def _extract_latest_user_text(llm_request: LlmRequest) -> str:
    """Extract concatenated text from the latest user Content turn in llm_request."""
    contents = getattr(llm_request, "contents", None) or []
    for content in reversed(contents):
        role = getattr(content, "role", None)
        if role not in ("user", None):
            continue
        parts = getattr(content, "parts", None) or []
        text_chunks = [
            part.text
            for part in parts
            if getattr(part, "text", None) and isinstance(part.text, str)
        ]
        if text_chunks:
            return "\n".join(text_chunks)
    return ""


def _parse_iso_date(raw_date: Any) -> datetime.date | None:
    if not isinstance(raw_date, str):
        return None
    cleaned = raw_date.strip()
    if not _ISO_DATE_RE.fullmatch(cleaned):
        return None
    try:
        return datetime.date.fromisoformat(cleaned)
    except ValueError:
        return None


def before_model_callback(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
) -> LlmResponse | None:
    """Inspect incoming user turns for prompt-injection attempts and log turn start."""
    agent_name = getattr(callback_context, "agent_name", "unknown_agent")
    state = getattr(callback_context, "state", None)
    if state is not None:
        try:
            state["temp:current_date"] = datetime.date.today().isoformat()
        except Exception:  # pragma: no cover - defensive for read-only/mock contexts
            pass

    latest_user_text = _extract_latest_user_text(llm_request)
    if latest_user_text:
        for pattern in _PROMPT_INJECTION_PATTERNS:
            if pattern.search(latest_user_text):
                event_payload = {
                    "event": "guardrail_blocked",
                    "reason": "prompt_injection_detected",
                    "agent_name": agent_name,
                }
                logger.warning(json.dumps(event_payload), extra=event_payload)
                return LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[types.Part.from_text(text=_REFUSAL_TEXT)],
                    )
                )

    turn_payload = {
        "event": "llm_turn_start",
        "agent_name": agent_name,
        "has_user_text": bool(latest_user_text),
    }
    logger.info(json.dumps(turn_payload), extra=turn_payload)
    return None


def before_tool_callback(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
) -> dict[str, Any] | None:
    """Record tool start timestamp, enforce flight search guardrails, and annotate OTel span."""
    tool_name = getattr(tool, "name", "unknown_tool")
    safe_args = dict(args or {})

    if tool_context is not None and getattr(tool_context, "state", None) is not None:
        tool_context.state[_TOOL_START_TS_KEY] = time.perf_counter()

    span = trace.get_current_span()
    if span is not None:
        span.set_attribute("flight.tool_name", tool_name)
        for key, value in safe_args.items():
            if isinstance(value, (bool, int, float, str)):
                span.set_attribute(f"flight.arg.{key}", value)

    start_payload = {
        "event": "tool_call_start",
        "tool_name": tool_name,
        "tool_args": {
            k: v
            for k, v in safe_args.items()
            if isinstance(v, (bool, int, float, str)) or v is None
        },
    }
    logger.info(
        json.dumps(
            {
                "event": "tool_call_start",
                "tool_name": tool_name,
                "args": start_payload["tool_args"],
            }
        ),
        extra=start_payload,
    )

    if tool_name == "search_flights":
        orig = str(safe_args.get("origin_iata") or "").strip().upper()
        dest = str(safe_args.get("destination_iata") or "").strip().upper()
        if orig and dest and orig == dest:
            return {
                "status": "error",
                "message": (
                    f"Origin and destination airports must be different (both were '{orig}')."
                ),
            }

        raw_dep_date = safe_args.get("departure_date")
        if raw_dep_date is not None:
            parsed_date = _parse_iso_date(raw_dep_date)
            if parsed_date is None:
                return {
                    "status": "error",
                    "message": (
                        f"Invalid departure_date '{raw_dep_date}'. "
                        "Expected a valid calendar date in YYYY-MM-DD format."
                    ),
                }
            today = datetime.date.today()
            if parsed_date < today:
                return {
                    "status": "error",
                    "message": (
                        f"Departure date '{parsed_date.isoformat()}' is in the past "
                        f"(today is {today.isoformat()}). Please choose today or a future date."
                    ),
                }

    return None


def after_tool_callback(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
    tool_response: dict[str, Any],
) -> dict[str, Any] | None:
    """Compute tool execution latency, annotate OTel span, and emit structured log."""
    _ = args
    tool_name = getattr(tool, "name", "unknown_tool")

    latency_ms = 0.0
    if tool_context is not None and getattr(tool_context, "state", None) is not None:
        start_ts = tool_context.state.get(_TOOL_START_TS_KEY)
        if isinstance(start_ts, (int, float)):
            latency_ms = round(max(0.0, (time.perf_counter() - float(start_ts)) * 1000.0), 2)

    response_dict = tool_response if isinstance(tool_response, dict) else {}
    tool_status = str(response_dict.get("status", "unknown"))
    data_source = str(response_dict.get("data_source") or "n/a")

    if isinstance(response_dict.get("total_count"), int):
        result_count = int(response_dict["total_count"])
    elif isinstance(response_dict.get("flights"), list):
        result_count = len(response_dict["flights"])
    elif isinstance(response_dict.get("matches"), list):
        result_count = len(response_dict["matches"])
    elif response_dict.get("flight"):
        result_count = 1
    else:
        result_count = 0

    span = trace.get_current_span()
    if span is not None:
        span.set_attribute("flight.tool_status", tool_status)
        span.set_attribute("flight.data_source", data_source)
        span.set_attribute("flight.result_count", result_count)
        span.set_attribute("flight.latency_ms", latency_ms)

    complete_payload = {
        "event": "tool_call_complete",
        "tool_name": tool_name,
        "status": tool_status,
        "data_source": data_source,
        "result_count": result_count,
        "latency_ms": latency_ms,
    }
    logger.info(json.dumps(complete_payload), extra=complete_payload)
    return None
