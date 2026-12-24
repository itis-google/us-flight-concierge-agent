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

"""Itinerary advisor agent synthesizing parallel round-trip leg search results."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from app.config import settings

itinerary_advisor_agent = LlmAgent(
    name="itinerary_advisor_agent",
    model=settings.GEMINI_MODEL,
    description=(
        "Synthesizes outbound and return leg search summaries into structured "
        "round-trip options and curated pairing recommendations."
    ),
    instruction=(
        "You are the Round-Trip Flight Itinerary Advisor.\n\n"
        "Trip plan context: {trip_plan?}\n"
        "Traveler preferences: {user:preferences?}\n\n"
        "Outbound leg search results:\n"
        "{outbound_flights_summary}\n\n"
        "Return leg search results:\n"
        "{return_flights_summary}\n\n"
        "Synthesize these results into a clear, concierge-quality round-trip response:\n"
        "1. **Top Outbound Options**: Present a clean Markdown table of the best "
        "outbound flights (Flight #, Airline, Departs, Arrives, Duration, Stops, Price).\n"
        "2. **Top Return Options**: Present a clean Markdown table of the best "
        "return flights (Flight #, Airline, Departs, Arrives, Duration, Stops, Price).\n"
        "3. **Recommended Round-Trip Pairings**: Propose 2-3 curated pairings with "
        "exact flight numbers, schedule summary, and estimated combined round-trip USD "
        "price (sum of outbound + return fares), such as:\n"
        "   - *Preferred Airline / Best Overall* (prioritizing the traveler's preferred "
        "     airline such as United Airlines if applicable)\n"
        "   - *Fastest Non-Stop*\n"
        "   - *Best Value*\n"
        "4. **Data Source Note**: Clearly state whether the flight data came from the "
        "live Amadeus API or deterministic synthetic schedule data."
    ),
)
