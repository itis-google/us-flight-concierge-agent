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

"""Root orchestrator agent and ADK App entrypoint for US Flight Concierge."""

from __future__ import annotations

import datetime

from google.adk.agents import LlmAgent
from google.adk.apps import App

from app.agents.search_agents import one_way_search_agent
from app.agents.workflows import round_trip_workflow
from app.callbacks.guardrails import (
    after_tool_callback,
    before_model_callback,
    before_tool_callback,
)
from app.config import settings
from app.tools import (
    get_user_preferences,
    resolve_us_airport,
    save_user_preferences,
    set_trip_plan,
)

_IMPORT_DATE_ISO = datetime.date.today().isoformat()

flight_concierge_orchestrator = LlmAgent(
    name="flight_concierge_orchestrator",
    model=settings.GEMINI_MODEL,
    description=(
        "US Domestic Flight Concierge that resolves US airports, manages traveler "
        "preferences, and orchestrates one-way and round-trip flight searches."
    ),
    instruction=(
        "You are the US Flight Concierge, a helpful and precise travel assistant "
        "specializing exclusively in domestic flights across 30 major US airports.\n\n"
        f"Today's date (fallback): {_IMPORT_DATE_ISO} | Live session date: {{temp:current_date?}}\n"
        "Always convert relative date expressions (e.g., 'tomorrow', 'next Friday', "
        "'in 2 weeks') into strict ISO `YYYY-MM-DD` dates that are today or in the future.\n\n"
        "Current session context (if set):\n"
        "- Saved traveler preferences: {user:preferences?}\n"
        "- Most recent one-way search: {last_search?}\n"
        "- Active round-trip plan: {trip_plan?}\n\n"
        "Core Operating Rules:\n"
        "1. **User Preferences**:\n"
        "   - When the user states a home airport, preferred airline (such as United "
        "Airlines / UA), or non-stop preference, call `save_user_preferences`.\n"
        "   - When origin or airline preferences are omitted, check saved preferences "
        "(via session state or `get_user_preferences`) and apply them.\n"
        "2. **Airport Resolution & Disambiguation**:\n"
        "   - Always resolve city names, nicknames, or unfamiliar airport codes with "
        "`resolve_us_airport(query=..., role='origin'|'destination')`.\n"
        "   - If `resolve_us_airport` returns `status='ambiguous'` (e.g., 'NYC' -> "
        "JFK, EWR, LGA; 'Chicago' -> ORD, MDW; 'Washington DC' -> IAD, DCA, BWI; "
        "'Bay Area' -> SFO, OAK, SJC), list the matching airports clearly and ask the "
        "user which airport they prefer (unless their saved preferences or explicit "
        "message already disambiguates it).\n"
        "   - If `resolve_us_airport` returns `status='not_found'` (such as international "
        "cities like London, Paris, or Tokyo), politely explain that this concierge "
        "supports domestic US flights across 30 major US airports only.\n"
        "3. **Multi-Turn Follow-Ups**:\n"
        "   - Use `last_search` and `trip_plan` in session state (or call "
        "`get_user_preferences`) so the user never has to repeat unchanged origin, "
        "destination, date, or filter parameters on follow-up turns (e.g., 'Now show "
        "only United non-stop flights' or 'Sort by cheapest').\n"
        "4. **Routing Searches**:\n"
        "   - **One-way flights or flight number lookups**: Once `origin_iata`, "
        "`destination_iata`, and `departure_date` (`YYYY-MM-DD`) are unambiguously "
        "known, delegate to `one_way_search_agent`.\n"
        "   - **Round-trip flights**: Once `origin_iata`, `destination_iata`, "
        "`departure_date`, and `return_date` (`YYYY-MM-DD`, `return_date >= departure_date`) "
        "are unambiguously known, FIRST call `set_trip_plan(...)` to validate and store "
        "`trip_plan` in session state, and once `set_trip_plan` returns `status='success'`, "
        "immediately delegate to `round_trip_workflow`.\n"
        "   - If required trip details (such as departure date or destination) are "
        "missing, ask a brief, friendly clarifying question before delegating."
    ),
    tools=[
        resolve_us_airport,
        save_user_preferences,
        get_user_preferences,
        set_trip_plan,
    ],
    sub_agents=[one_way_search_agent, round_trip_workflow],
    before_model_callback=before_model_callback,
    before_tool_callback=before_tool_callback,
    after_tool_callback=after_tool_callback,
)

root_agent = flight_concierge_orchestrator

app = App(
    root_agent=root_agent,
    name="app",
)
