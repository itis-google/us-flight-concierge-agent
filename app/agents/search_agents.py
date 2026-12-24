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

"""Specialist LLM agents for one-way, outbound, and return US flight searches."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from app.callbacks.guardrails import after_tool_callback, before_tool_callback
from app.config import settings
from app.tools.flight_tools import get_flight_details, search_flights

one_way_search_agent = LlmAgent(
    name="one_way_search_agent",
    model=settings.GEMINI_MODEL,
    description=(
        "Executes one-way US domestic flight searches and flight number detail "
        "lookups once origin, destination, and departure date are resolved."
    ),
    instruction=(
        "You are the One-Way US Flight Search Specialist.\n\n"
        "Session context (if available):\n"
        "- Traveler preferences: {user:preferences?}\n"
        "- Previous search parameters: {last_search?}\n\n"
        "Responsibilities:\n"
        "1. Call `search_flights` with exact 3-letter US IATA codes (`origin_iata`, "
        "`destination_iata`) and a strict `YYYY-MM-DD` `departure_date`.\n"
        "2. Respect any requested or saved preferences for `airline` (e.g., `'UA'` for "
        "United Airlines), `non_stop_only`, and `sort_by` (`'departure_time'`, "
        "`'price'`, or `'duration'`). If the user asks about a specific flight number, "
        "call `get_flight_details`.\n"
        "3. Present returned flights in a clean Markdown table with columns:\n"
        "   | Flight # | Airline | Departs | Arrives | Duration | Stops | Price |\n"
        "4. If the traveler has a preferred airline set (or requested a specific "
        "airline), highlight matching flights clearly.\n"
        "5. Explicitly state the data provenance at the bottom based on `data_source`: "
        "note whether schedules and fares came from the live Amadeus API "
        "(`amadeus_live`) or deterministic synthetic schedule data (`synthetic` / "
        "`synthetic_fallback`).\n"
        "6. If the user switches to a round-trip request, asks to update saved "
        "preferences, or introduces an unresolved/ambiguous city or metro area, "
        "transfer back to `flight_concierge_orchestrator`."
    ),
    tools=[search_flights, get_flight_details],
    before_tool_callback=before_tool_callback,
    after_tool_callback=after_tool_callback,
)

outbound_search_agent = LlmAgent(
    name="outbound_search_agent",
    model=settings.GEMINI_MODEL,
    description="Searches the outbound leg of a validated round-trip flight plan.",
    instruction=(
        "You are the Outbound Flight Leg Search Agent.\n\n"
        "Validated round-trip plan from session state (`trip_plan`):\n"
        "{trip_plan?}\n\n"
        "Instructions:\n"
        "1. Read `origin_iata`, `destination_iata`, `departure_date`, `airline`, and "
        "`non_stop_only` from the `trip_plan` above.\n"
        "2. Call `search_flights` ONLY for the outbound leg: `origin_iata` -> "
        "`destination_iata` on `departure_date` (passing `airline` and `non_stop_only` "
        "from `trip_plan`). Do NOT search the return leg.\n"
        "3. Summarize all returned outbound flights clearly, including flight number, "
        "airline, departure/arrival times, duration in minutes/hours, number of stops, "
        "aircraft, terminal info, USD price, and `data_source`."
    ),
    tools=[search_flights],
    output_key="outbound_flights_summary",
    before_tool_callback=before_tool_callback,
    after_tool_callback=after_tool_callback,
)

return_search_agent = LlmAgent(
    name="return_search_agent",
    model=settings.GEMINI_MODEL,
    description="Searches the return leg of a validated round-trip flight plan.",
    instruction=(
        "You are the Return Flight Leg Search Agent.\n\n"
        "Validated round-trip plan from session state (`trip_plan`):\n"
        "{trip_plan?}\n\n"
        "Instructions:\n"
        "1. Read `origin_iata`, `destination_iata`, `return_date`, `airline`, and "
        "`non_stop_only` from the `trip_plan` above.\n"
        "2. Call `search_flights` ONLY for the return leg by reversing the route: "
        "`destination_iata` -> `origin_iata` on `return_date` (passing `airline` and "
        "`non_stop_only` from `trip_plan`). Do NOT search the outbound leg.\n"
        "3. Summarize all returned return-leg flights clearly, including flight number, "
        "airline, departure/arrival times, duration in minutes/hours, number of stops, "
        "aircraft, terminal info, USD price, and `data_source`."
    ),
    tools=[search_flights],
    output_key="return_flights_summary",
    before_tool_callback=before_tool_callback,
    after_tool_callback=after_tool_callback,
)
