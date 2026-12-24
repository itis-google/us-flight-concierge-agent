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

"""CI schema validation tests for ADK evaluation dataset and test configuration."""

from __future__ import annotations

import json
import re
from pathlib import Path

from google.adk.evaluation.eval_config import EvalConfig
from google.adk.evaluation.eval_set import EvalSet

EVAL_DIR = Path(__file__).resolve().parent
EVALSET_PATH = EVAL_DIR / "flight_concierge.evalset.json"
TEST_CONFIG_PATH = EVAL_DIR / "test_config.json"

EXPECTED_EVAL_IDS = [
    "one_way_united_sfo_ewr",
    "one_way_all_airlines_den_ord",
    "ambiguous_metro_nyc",
    "round_trip_ewr_sfo",
    "preferences_and_followup",
]


def test_eval_config_json_is_valid_adk_schema() -> None:
    assert TEST_CONFIG_PATH.is_file(), f"Missing {TEST_CONFIG_PATH}"
    raw = json.loads(TEST_CONFIG_PATH.read_text(encoding="utf-8"))

    assert "criteria" in raw
    assert raw["criteria"]["tool_trajectory_avg_score"] == 0.7
    assert raw["criteria"]["response_match_score"] == 0.5

    parsed = EvalConfig.model_validate(raw)
    assert parsed.criteria["tool_trajectory_avg_score"] == 0.7
    assert parsed.criteria["response_match_score"] == 0.5


def test_flight_concierge_evalset_is_valid_adk_schema_and_complete() -> None:
    assert EVALSET_PATH.is_file(), f"Missing {EVALSET_PATH}"
    raw_text = EVALSET_PATH.read_text(encoding="utf-8")
    raw = json.loads(raw_text)

    assert raw.get("eval_set_id") == "us_flight_concierge_evalset"
    assert isinstance(raw.get("eval_cases"), list)
    assert len(raw["eval_cases"]) == 5

    eval_set = EvalSet.model_validate(raw)
    actual_ids = [case.eval_id for case in eval_set.eval_cases]
    assert actual_ids == EXPECTED_EVAL_IDS

    case_by_id = {case.eval_id: case for case in eval_set.eval_cases}

    # Verify all embedded ISO dates are future 2027+ dates so they stay valid
    iso_dates = re.findall(r"\b(\d{4}-\d{2}-\d{2})\b", raw_text)
    assert iso_dates
    assert all(d >= "2027-01-01" for d in iso_dates)

    # Check ambiguous NYC case expects resolve_us_airport and JFK/LGA/EWR disambiguation
    nyc_inv = (case_by_id["ambiguous_metro_nyc"].conversation or [])[0]
    nyc_tools = [t.name for t in (nyc_inv.intermediate_data.tool_uses if nyc_inv.intermediate_data else [])]  # type: ignore[union-attr]
    assert "resolve_us_airport" in nyc_tools
    nyc_reply = nyc_inv.final_response.parts[0].text if nyc_inv.final_response and nyc_inv.final_response.parts else ""
    for code in ("JFK", "LGA", "EWR"):
        assert code in (nyc_reply or "")

    # Check round-trip case expects set_trip_plan
    rt_inv = (case_by_id["round_trip_ewr_sfo"].conversation or [])[0]
    rt_tools = [t.name for t in (rt_inv.intermediate_data.tool_uses if rt_inv.intermediate_data else [])]  # type: ignore[union-attr]
    assert "set_trip_plan" in rt_tools

    # Check 2-turn preferences_and_followup case
    pref_conv = case_by_id["preferences_and_followup"].conversation or []
    assert len(pref_conv) == 2
    turn1_tools = [t.name for t in (pref_conv[0].intermediate_data.tool_uses if pref_conv[0].intermediate_data else [])]  # type: ignore[union-attr]
    turn2_tools = pref_conv[1].intermediate_data.tool_uses if pref_conv[1].intermediate_data else []  # type: ignore[union-attr]
    assert "save_user_preferences" in turn1_tools
    search_calls = [t for t in turn2_tools if t.name == "search_flights"]
    assert len(search_calls) == 1
    assert search_calls[0].args["origin_iata"] == "EWR"
