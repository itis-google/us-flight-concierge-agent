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

"""ADK tools for saving and reading session/user travel preferences."""

from __future__ import annotations

from typing import Any

from google.adk.tools import ToolContext

from app.data.airports import US_AIRLINES, get_airport, normalize_airline

_PREFERENCES_STATE_KEY = "user:preferences"
_LAST_SEARCH_STATE_KEY = "last_search"


def save_user_preferences(
    home_airport_iata: str | None = None,
    preferred_airline: str | None = None,
    prefer_non_stop: bool | None = None,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Save or update the traveler's US flight preferences in session state.

    Call this tool when the user shares persistent preferences such as their home
    airport (e.g., "I'm based out of SFO"), favorite airline (e.g., "I prefer
    flying United"), or preference for direct/non-stop flights.

    Args:
        home_airport_iata: Optional 3-letter IATA code for the user's home US
            airport (e.g., ``"SFO"``, ``"EWR"``, ``"ORD"``). Must be one of the
            30 supported major US airports.
        preferred_airline: Optional preferred US airline code or name (e.g.,
            ``"UA"``, ``"United Airlines"``, ``"Delta"``, ``"AA"``).
        prefer_non_stop: Optional boolean indicating whether the user prefers
            non-stop flights by default.

    Returns:
        A dictionary containing ``status`` (``"success"`` or ``"error"``),
        ``preferences`` (the merged preferences dictionary), and ``message``.
    """
    updates: dict[str, Any] = {}

    if home_airport_iata is not None and home_airport_iata.strip():
        airport = get_airport(home_airport_iata)
        if airport is None:
            return {
                "status": "error",
                "message": (
                    f"Unsupported home_airport_iata '{home_airport_iata}'. "
                    "Please provide a valid 3-letter IATA code from our 30 supported "
                    "major US airports (use resolve_us_airport first if needed)."
                ),
            }
        updates["home_airport_iata"] = airport.iata_code

    if preferred_airline is not None and preferred_airline.strip():
        cleaned_token = preferred_airline.strip().lower()
        if cleaned_token in {"none", "any", "all"}:
            updates["preferred_airline"] = None
        else:
            normalized = normalize_airline(preferred_airline)
            if normalized is None:
                supported = ", ".join(
                    f"{code} ({name})" for code, name in US_AIRLINES.items()
                )
                return {
                    "status": "error",
                    "message": (
                        f"Unsupported preferred_airline '{preferred_airline}'. "
                        f"Supported US airlines are: {supported}."
                    ),
                }
            updates["preferred_airline"] = normalized[0]

    if prefer_non_stop is not None:
        updates["prefer_non_stop"] = bool(prefer_non_stop)

    if not updates:
        return {
            "status": "error",
            "message": (
                "No preference values were provided. Supply at least one of "
                "home_airport_iata, preferred_airline, or prefer_non_stop."
            ),
        }

    existing: dict[str, Any] = {}
    if tool_context is not None:
        raw_existing = tool_context.state.get(_PREFERENCES_STATE_KEY)
        if isinstance(raw_existing, dict):
            existing = dict(raw_existing)

    merged = {**existing, **updates}
    if tool_context is not None:
        tool_context.state[_PREFERENCES_STATE_KEY] = merged

    return {
        "status": "success",
        "preferences": merged,
        "message": "Updated traveler preferences.",
    }


def get_user_preferences(
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Retrieve the traveler's saved preferences and most recent flight search context.

    Call this tool at the start of a search or follow-up turn when the user omits
    their origin airport, airline preference, or recent search parameters (for
    example, "What about returning Friday?" or "Show me only United options").

    Returns:
        A dictionary containing:
            - ``status``: ``"success"``.
            - ``preferences``: Saved ``user:preferences`` dict (may contain
              ``home_airport_iata``, ``preferred_airline``, ``prefer_non_stop``).
            - ``last_search``: Most recent ``search_flights`` query parameters
              from session state, or ``None`` if no search has run yet.
            - ``message``: Summary of retrieved session context.
    """
    preferences: dict[str, Any] = {}
    last_search: dict[str, Any] | None = None

    if tool_context is not None:
        raw_prefs = tool_context.state.get(_PREFERENCES_STATE_KEY)
        if isinstance(raw_prefs, dict):
            preferences = dict(raw_prefs)

        raw_last_search = tool_context.state.get(_LAST_SEARCH_STATE_KEY)
        if isinstance(raw_last_search, dict):
            last_search = dict(raw_last_search)

    has_context = bool(preferences or last_search)
    return {
        "status": "success",
        "preferences": preferences,
        "last_search": last_search,
        "message": (
            "Retrieved traveler preferences and recent search context."
            if has_context
            else "No saved traveler preferences or prior flight search found."
        ),
    }
