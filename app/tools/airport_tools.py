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

"""ADK tool for resolving US cities, metro areas, and airport codes."""

from __future__ import annotations

from typing import Any

from google.adk.tools import ToolContext

from app.data.airports import resolve_airport

_VALID_ROLES = frozenset({"origin", "destination"})


def resolve_us_airport(
    query: str,
    role: str | None = None,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Resolve a US city, metro area, airport name, or IATA code to supported US airports.

    Use this tool whenever the user mentions a city, metropolitan area, airport
    nickname, or 3-letter airport code before searching for flights, or to verify
    whether an airport is within our supported 30 major US domestic airports.

    If a query refers to a multi-airport metro area (such as "NYC", "New York",
    "Chicago", "Washington DC", "Bay Area", or "South Florida"), this tool returns
    ``status="ambiguous"`` along with all matching candidate airports so you can
    present the options or ask the user which airport they prefer. If the location
    is international or unsupported, it returns ``status="not_found"``.

    Args:
        query: Free-text airport code, city name, airport name, or metro area
            (e.g., "SFO", "Seattle", "NYC", "Chicago", "Dulles").
        role: Optional trip leg role for session state tracking. Pass ``"origin"``
            when resolving the departure airport or ``"destination"`` when resolving
            the arrival airport.

    Returns:
        A dictionary containing:
            - ``status``: One of ``"resolved"``, ``"ambiguous"``, or ``"not_found"``.
            - ``query``: The original input query string.
            - ``matches``: A list of matching airport metadata dicts (``iata_code``,
              ``name``, ``city``, ``state``, ``metro_area``, ``timezone``, ``lat``, ``lon``).
            - ``message``: A human-readable explanation of the resolution outcome.
    """
    resolution = resolve_airport(query)
    normalized_role = role.strip().lower() if isinstance(role, str) and role.strip() else None

    if (
        resolution.status == "resolved"
        and resolution.matches
        and tool_context is not None
        and normalized_role in _VALID_ROLES
    ):
        tool_context.state[f"resolved_{normalized_role}"] = resolution.matches[0].iata_code

    return {
        "status": resolution.status,
        "query": resolution.query,
        "matches": [airport.model_dump() for airport in resolution.matches],
        "message": resolution.message,
    }
