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

"""Multi-agent ADK workflows for parallel leg search and round-trip synthesis."""

from __future__ import annotations

from google.adk.agents import ParallelAgent, SequentialAgent

from app.agents.advisor_agent import itinerary_advisor_agent
from app.agents.search_agents import outbound_search_agent, return_search_agent

parallel_leg_search = ParallelAgent(
    name="parallel_leg_search",
    sub_agents=[outbound_search_agent, return_search_agent],
    description="Searches outbound and return flight legs concurrently.",
)

round_trip_workflow = SequentialAgent(
    name="round_trip_workflow",
    sub_agents=[parallel_leg_search, itinerary_advisor_agent],
    description=(
        "Runs parallel outbound/return searches then synthesizes round-trip "
        "itinerary recommendations."
    ),
)
