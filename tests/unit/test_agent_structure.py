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

"""Unit tests verifying ADK multi-agent hierarchy, tools, callbacks, and App wiring."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent, ParallelAgent, SequentialAgent
from google.adk.apps import App

from app.agent import app, flight_concierge_orchestrator, root_agent
from app.agents import (
    itinerary_advisor_agent,
    one_way_search_agent,
    outbound_search_agent,
    parallel_leg_search,
    return_search_agent,
    round_trip_workflow,
)
from app.callbacks.guardrails import (
    after_tool_callback,
    before_model_callback,
    before_tool_callback,
)
from app.config import settings


def _tool_names(agent: LlmAgent) -> set[str]:
    names: set[str] = set()
    for tool in agent.tools:
        name = getattr(tool, "name", None) or getattr(tool, "__name__", "")
        names.add(str(name))
    return names


def _has_callback(configured: Any, expected_fn: Any) -> bool:
    if configured is expected_fn:
        return True
    if isinstance(configured, list):
        return expected_fn in configured
    return False


def test_app_and_root_agent_exports() -> None:
    assert isinstance(app, App)
    assert app.name == "app"
    assert app.root_agent is root_agent
    assert root_agent is flight_concierge_orchestrator
    assert isinstance(root_agent, LlmAgent)
    assert root_agent.name == "flight_concierge_orchestrator"
    assert root_agent.canonical_model.model == settings.GEMINI_MODEL


def test_root_agent_tools_and_callbacks() -> None:
    assert _tool_names(root_agent) == {
        "resolve_us_airport",
        "save_user_preferences",
        "get_user_preferences",
        "set_trip_plan",
    }
    assert _has_callback(root_agent.before_model_callback, before_model_callback)
    assert _has_callback(root_agent.before_tool_callback, before_tool_callback)
    assert _has_callback(root_agent.after_tool_callback, after_tool_callback)

    assert isinstance(root_agent.instruction, str)
    assert "YYYY-MM-DD" in root_agent.instruction
    assert "resolve_us_airport" in root_agent.instruction
    assert "set_trip_plan" in root_agent.instruction


def test_sub_agent_hierarchy_and_round_trip_workflow() -> None:
    sub_agent_map = {sub.name: sub for sub in root_agent.sub_agents}
    assert set(sub_agent_map.keys()) == {"one_way_search_agent", "round_trip_workflow"}

    # 1. One-way search specialist
    assert sub_agent_map["one_way_search_agent"] is one_way_search_agent
    assert isinstance(one_way_search_agent, LlmAgent)
    assert _tool_names(one_way_search_agent) == {"search_flights", "get_flight_details"}
    assert _has_callback(one_way_search_agent.before_tool_callback, before_tool_callback)
    assert _has_callback(one_way_search_agent.after_tool_callback, after_tool_callback)

    # 2. Round-trip SequentialAgent -> [ParallelAgent, itinerary_advisor_agent]
    assert sub_agent_map["round_trip_workflow"] is round_trip_workflow
    assert isinstance(round_trip_workflow, SequentialAgent)
    assert len(round_trip_workflow.sub_agents) == 2

    first_stage, second_stage = round_trip_workflow.sub_agents
    assert first_stage is parallel_leg_search
    assert isinstance(parallel_leg_search, ParallelAgent)
    assert parallel_leg_search.sub_agents == [outbound_search_agent, return_search_agent]

    # Outbound & Return leg agents inside ParallelAgent
    assert isinstance(outbound_search_agent, LlmAgent)
    assert outbound_search_agent.output_key == "outbound_flights_summary"
    assert _tool_names(outbound_search_agent) == {"search_flights"}
    assert _has_callback(outbound_search_agent.before_tool_callback, before_tool_callback)
    assert _has_callback(outbound_search_agent.after_tool_callback, after_tool_callback)

    assert isinstance(return_search_agent, LlmAgent)
    assert return_search_agent.output_key == "return_flights_summary"
    assert _tool_names(return_search_agent) == {"search_flights"}
    assert _has_callback(return_search_agent.before_tool_callback, before_tool_callback)
    assert _has_callback(return_search_agent.after_tool_callback, after_tool_callback)

    # Itinerary advisor stage
    assert second_stage is itinerary_advisor_agent
    assert isinstance(itinerary_advisor_agent, LlmAgent)
    assert isinstance(itinerary_advisor_agent.instruction, str)
    assert "{outbound_flights_summary}" in itinerary_advisor_agent.instruction
    assert "{return_flights_summary}" in itinerary_advisor_agent.instruction
