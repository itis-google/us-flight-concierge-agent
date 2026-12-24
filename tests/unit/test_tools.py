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

"""Unit tests for ADK tool contracts in app/tools/."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

import pytest

from app.config import AppConfig
from app.data.service import FlightService
from app.tools import (
    flight_tools,
    get_flight_details,
    get_user_preferences,
    resolve_us_airport,
    save_user_preferences,
    search_flights,
    set_trip_plan,
)


@dataclass
class FakeToolContext:
    """Minimal stand-in for google.adk.tools.ToolContext exposing a mutable .state dict."""

    state: dict[str, Any] = field(default_factory=dict)


@pytest.fixture(autouse=True)
def _use_synthetic_flight_service(monkeypatch: pytest.MonkeyPatch) -> FlightService:
    """Ensure all tool tests run deterministically against the synthetic provider."""
    service = FlightService(config=AppConfig(FLIGHT_API_PROVIDER="synthetic"))
    monkeypatch.setattr(flight_tools, "get_flight_service", lambda: service)
    return service


def _future_date(days_ahead: int = 10) -> str:
    return (dt.date.today() + dt.timedelta(days=days_ahead)).isoformat()


def _past_date(days_ago: int = 3) -> str:
    return (dt.date.today() - dt.timedelta(days=days_ago)).isoformat()


# ---------------------------------------------------------------------------
# 1. resolve_us_airport tests
# ---------------------------------------------------------------------------


def test_resolve_us_airport_resolved_updates_state_by_role() -> None:
    ctx = FakeToolContext()

    orig_res = resolve_us_airport("Seattle", role="origin", tool_context=ctx)  # type: ignore[arg-type]
    dest_res = resolve_us_airport("SFO", role="destination", tool_context=ctx)  # type: ignore[arg-type]

    assert orig_res["status"] == "resolved"
    assert len(orig_res["matches"]) == 1
    assert orig_res["matches"][0]["iata_code"] == "SEA"
    assert ctx.state["resolved_origin"] == "SEA"

    assert dest_res["status"] == "resolved"
    assert dest_res["matches"][0]["iata_code"] == "SFO"
    assert ctx.state["resolved_destination"] == "SFO"


def test_resolve_us_airport_ambiguous_nyc_does_not_set_resolved_state() -> None:
    ctx = FakeToolContext()

    res = resolve_us_airport("NYC", role="destination", tool_context=ctx)  # type: ignore[arg-type]

    assert res["status"] == "ambiguous"
    codes = {m["iata_code"] for m in res["matches"]}
    assert codes == {"JFK", "EWR", "LGA"}
    assert "multiple airports" in res["message"].lower()
    assert "resolved_destination" not in ctx.state


@pytest.mark.parametrize("query", ["LHR", "London", "Tokyo", ""])
def test_resolve_us_airport_rejects_non_us_and_unknown(query: str) -> None:
    ctx = FakeToolContext()

    res = resolve_us_airport(query, role="origin", tool_context=ctx)  # type: ignore[arg-type]

    assert res["status"] == "not_found"
    assert res["matches"] == []
    assert "resolved_origin" not in ctx.state


# ---------------------------------------------------------------------------
# 2. search_flights tests
# ---------------------------------------------------------------------------


def test_search_flights_all_airlines_and_last_search_persistence() -> None:
    ctx = FakeToolContext()
    dep_date = _future_date(7)

    res = search_flights(
        origin_iata="sfo",
        destination_iata="jfk",
        departure_date=dep_date,
        tool_context=ctx,  # type: ignore[arg-type]
    )

    assert res["status"] == "success"
    assert res["origin_iata"] == "SFO"
    assert res["destination_iata"] == "JFK"
    assert res["departure_date"] == dep_date
    assert res["airline_filter"] is None
    assert res["data_source"] == "synthetic"
    assert res["fallback_reason"] is None
    assert res["total_count"] == len(res["flights"])
    assert res["total_count"] >= 8

    # Default sort is departure_time ascending
    dep_times = [f["departure_time"] for f in res["flights"]]
    assert dep_times == sorted(dep_times)

    assert ctx.state["last_search"] == {
        "origin_iata": "SFO",
        "destination_iata": "JFK",
        "departure_date": dep_date,
        "airline": None,
        "non_stop_only": False,
        "sort_by": "departure_time",
    }


def test_search_flights_united_only_and_non_stop_filter() -> None:
    ctx = FakeToolContext()
    dep_date = _future_date(12)

    ua_all = search_flights(
        origin_iata="SFO",
        destination_iata="JFK",
        departure_date=dep_date,
        airline="United Airlines",
        tool_context=ctx,  # type: ignore[arg-type]
    )
    assert ua_all["status"] == "success"
    assert ua_all["airline_filter"] == "UA"
    assert ua_all["total_count"] >= 3
    assert all(f["airline_code"] == "UA" for f in ua_all["flights"])

    ua_nonstop = search_flights(
        origin_iata="SFO",
        destination_iata="JFK",
        departure_date=dep_date,
        airline="UA",
        non_stop_only=True,
        tool_context=ctx,  # type: ignore[arg-type]
    )
    assert ua_nonstop["status"] == "success"
    assert ua_nonstop["total_count"] >= 1
    assert ua_nonstop["total_count"] < ua_all["total_count"]
    assert all(
        f["airline_code"] == "UA" and f["stops"] == 0 for f in ua_nonstop["flights"]
    )
    assert ctx.state["last_search"]["airline"] == "UA"
    assert ctx.state["last_search"]["non_stop_only"] is True


def test_search_flights_sorting_by_price_and_duration() -> None:
    ctx = FakeToolContext()
    dep_date = _future_date(15)

    by_price = search_flights(
        origin_iata="ORD",
        destination_iata="LAX",
        departure_date=dep_date,
        sort_by="price",
        tool_context=ctx,  # type: ignore[arg-type]
    )
    assert by_price["status"] == "success"
    prices = [f["price_usd"] for f in by_price["flights"]]
    assert prices == sorted(prices)
    assert ctx.state["last_search"]["sort_by"] == "price"

    by_duration = search_flights(
        origin_iata="ORD",
        destination_iata="LAX",
        departure_date=dep_date,
        sort_by="duration",
        tool_context=ctx,  # type: ignore[arg-type]
    )
    assert by_duration["status"] == "success"
    durations = [f["duration_minutes"] for f in by_duration["flights"]]
    assert durations == sorted(durations)
    assert ctx.state["last_search"]["sort_by"] == "duration"


def test_search_flights_validation_errors() -> None:
    ctx = FakeToolContext()
    dep_date = _future_date(5)

    # Past date rejected
    past_res = search_flights("SFO", "JFK", _past_date(2), tool_context=ctx)  # type: ignore[arg-type]
    assert past_res["status"] == "error"
    assert "past" in past_res["message"].lower()

    # Malformed date rejected
    bad_date_res = search_flights("SFO", "JFK", "12/28/2026", tool_context=ctx)  # type: ignore[arg-type]
    assert bad_date_res["status"] == "error"
    assert "yyyy-mm-dd" in bad_date_res["message"].lower()

    # Same origin and destination rejected
    same_res = search_flights("SFO", "sfo", dep_date, tool_context=ctx)  # type: ignore[arg-type]
    assert same_res["status"] == "error"
    assert "different" in same_res["message"].lower()

    # Non-US or unknown airport rejected
    non_us_res = search_flights("SFO", "LHR", dep_date, tool_context=ctx)  # type: ignore[arg-type]
    assert non_us_res["status"] == "error"
    assert "destination" in non_us_res["message"].lower()

    # Unsupported airline rejected with list of supported US airlines
    bad_airline_res = search_flights(
        "SFO", "JFK", dep_date, airline="British Airways", tool_context=ctx  # type: ignore[arg-type]
    )
    assert bad_airline_res["status"] == "error"
    assert "UA" in bad_airline_res["message"]
    assert "United Airlines" in bad_airline_res["message"]

    # Invalid sort_by rejected
    bad_sort_res = search_flights(
        "SFO", "JFK", dep_date, sort_by="stops", tool_context=ctx  # type: ignore[arg-type]
    )
    assert bad_sort_res["status"] == "error"
    assert "sort_by" in bad_sort_res["message"]

    # Failed searches should not pollute last_search
    assert "last_search" not in ctx.state


# ---------------------------------------------------------------------------
# 3. get_flight_details tests
# ---------------------------------------------------------------------------


def test_get_flight_details_found_and_not_found() -> None:
    dep_date = _future_date(9)
    search_res = search_flights("EWR", "SFO", dep_date, airline="UA")
    target_flight = search_res["flights"][0]

    found = get_flight_details(target_flight["flight_number"], dep_date)
    assert found["status"] == "success"
    assert found["flight"] == target_flight

    missing = get_flight_details("ZZ9999", dep_date)
    assert missing["status"] == "not_found"
    assert "ZZ9999" in missing["message"]

    bad_date = get_flight_details(target_flight["flight_number"], "not-a-date")
    assert bad_date["status"] == "error"


# ---------------------------------------------------------------------------
# 4. save_user_preferences & get_user_preferences tests
# ---------------------------------------------------------------------------


def test_save_and_get_user_preferences_merge_and_context_read() -> None:
    ctx = FakeToolContext()

    # Empty state initially
    initial = get_user_preferences(tool_context=ctx)  # type: ignore[arg-type]
    assert initial["status"] == "success"
    assert initial["preferences"] == {}
    assert initial["last_search"] is None

    # Save initial preferences
    saved_first = save_user_preferences(
        home_airport_iata="sfo",
        preferred_airline="United",
        tool_context=ctx,  # type: ignore[arg-type]
    )
    assert saved_first["status"] == "success"
    assert saved_first["preferences"] == {
        "home_airport_iata": "SFO",
        "preferred_airline": "UA",
    }

    # Merge additional preference without overwriting prior keys
    saved_second = save_user_preferences(
        prefer_non_stop=True,
        tool_context=ctx,  # type: ignore[arg-type]
    )
    assert saved_second["status"] == "success"
    assert saved_second["preferences"] == {
        "home_airport_iata": "SFO",
        "preferred_airline": "UA",
        "prefer_non_stop": True,
    }

    # Run a flight search and verify get_user_preferences returns both preferences and last_search
    dep_date = _future_date(14)
    search_flights("SFO", "BOS", dep_date, airline="UA", non_stop_only=True, tool_context=ctx)  # type: ignore[arg-type]

    loaded = get_user_preferences(tool_context=ctx)  # type: ignore[arg-type]
    assert loaded["status"] == "success"
    assert loaded["preferences"] == {
        "home_airport_iata": "SFO",
        "preferred_airline": "UA",
        "prefer_non_stop": True,
    }
    assert loaded["last_search"] == {
        "origin_iata": "SFO",
        "destination_iata": "BOS",
        "departure_date": dep_date,
        "airline": "UA",
        "non_stop_only": True,
        "sort_by": "departure_time",
    }


def test_save_user_preferences_rejects_invalid_inputs() -> None:
    ctx = FakeToolContext()

    bad_airport = save_user_preferences(home_airport_iata="LHR", tool_context=ctx)  # type: ignore[arg-type]
    assert bad_airport["status"] == "error"
    assert "user:preferences" not in ctx.state

    bad_airline = save_user_preferences(preferred_airline="Lufthansa", tool_context=ctx)  # type: ignore[arg-type]
    assert bad_airline["status"] == "error"
    assert "user:preferences" not in ctx.state

    empty_call = save_user_preferences(tool_context=ctx)  # type: ignore[arg-type]
    assert empty_call["status"] == "error"


# ---------------------------------------------------------------------------
# 5. set_trip_plan tests
# ---------------------------------------------------------------------------


def test_set_trip_plan_validates_and_persists_to_state() -> None:
    ctx = FakeToolContext()
    dep_date = _future_date(7)
    ret_date = _future_date(11)

    res = set_trip_plan(
        origin_iata="sfo",
        destination_iata="ewr",
        departure_date=dep_date,
        return_date=ret_date,
        airline="United Airlines",
        non_stop_only=True,
        tool_context=ctx,  # type: ignore[arg-type]
    )

    assert res["status"] == "success"
    expected_plan = {
        "origin_iata": "SFO",
        "destination_iata": "EWR",
        "departure_date": dep_date,
        "return_date": ret_date,
        "airline": "UA",
        "non_stop_only": True,
    }
    assert res["trip_plan"] == expected_plan
    assert ctx.state["trip_plan"] == expected_plan


def test_set_trip_plan_rejects_invalid_dates_airports_and_airlines() -> None:
    ctx = FakeToolContext()
    dep_date = _future_date(10)
    earlier_ret_date = _future_date(8)

    # Return date before departure date
    bad_order = set_trip_plan("SFO", "JFK", dep_date, earlier_ret_date, tool_context=ctx)  # type: ignore[arg-type]
    assert bad_order["status"] == "error"
    assert "earlier" in bad_order["message"].lower()

    # Past departure date
    past_dep = set_trip_plan("SFO", "JFK", _past_date(1), dep_date, tool_context=ctx)  # type: ignore[arg-type]
    assert past_dep["status"] == "error"
    assert "past" in past_dep["message"].lower()

    # Identical origin and destination
    same_airport = set_trip_plan("SFO", "SFO", dep_date, dep_date, tool_context=ctx)  # type: ignore[arg-type]
    assert same_airport["status"] == "error"

    # Non-US airport
    non_us = set_trip_plan("SFO", "CDG", dep_date, dep_date, tool_context=ctx)  # type: ignore[arg-type]
    assert non_us["status"] == "error"

    # Unsupported airline
    bad_airline = set_trip_plan(
        "SFO", "JFK", dep_date, dep_date, airline="Air France", tool_context=ctx  # type: ignore[arg-type]
    )
    assert bad_airline["status"] == "error"
    assert "trip_plan" not in ctx.state
