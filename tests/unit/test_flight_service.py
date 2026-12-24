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

"""Unit tests for synthetic/Amadeus providers and FlightService fallback logic."""

from __future__ import annotations

import datetime as dt
import logging
from unittest.mock import MagicMock

import httpx
import pytest

from app.config import AppConfig
from app.data.models import Flight
from app.data.providers.amadeus import AmadeusFlightProvider, LiveFlightApiError
from app.data.providers.synthetic import SyntheticFlightProvider
from app.data.service import FlightService


def test_synthetic_provider_determinism_and_realism() -> None:
    provider_a = SyntheticFlightProvider()
    provider_b = SyntheticFlightProvider()

    flights_a = provider_a.search_flights("SFO", "JFK", "2026-12-28")
    flights_b = provider_b.search_flights("SFO", "JFK", "2026-12-28")
    flights_other_date = provider_a.search_flights("SFO", "JFK", "2026-12-29")

    assert flights_a == flights_b
    assert flights_a != flights_other_date
    assert len(flights_a) >= 8

    # Check multi-airline representation including strong UA presence
    airlines = {f.airline_code for f in flights_a}
    ua_flights = [f for f in flights_a if f.airline_code == "UA"]
    assert len(ua_flights) >= 3
    assert {"UA", "DL", "AA", "WN", "B6", "AS"}.issubset(airlines)

    # Check mix of non-stop and 1-stop flights
    stops_set = {f.stops for f in flights_a}
    assert 0 in stops_set
    assert 1 in stops_set

    # Check morning, afternoon, and evening coverage
    dep_hours = [
        dt.datetime.fromisoformat(f.departure_time).hour for f in flights_a
    ]
    assert any(h < 12 for h in dep_hours)
    assert any(12 <= h < 17 for h in dep_hours)
    assert any(h >= 17 for h in dep_hours)

    # Check Haversine duration scaling: SFO->LAX nonstop < SFO->JFK nonstop
    short_nonstop = [
        f
        for f in provider_a.search_flights("SFO", "LAX", "2026-12-28")
        if f.stops == 0
    ]
    transcon_nonstop = [f for f in flights_a if f.stops == 0]
    assert max(f.duration_minutes for f in short_nonstop) < min(
        f.duration_minutes for f in transcon_nonstop
    )


def test_synthetic_airline_filtering_is_consistent_subset() -> None:
    cfg = AppConfig(FLIGHT_API_PROVIDER="synthetic")
    service = FlightService(config=cfg)

    all_result = service.search_flights("ORD", "LAX", "2026-12-30")
    ua_result = service.search_flights("ORD", "LAX", "2026-12-30", airline="United")

    assert all_result.data_source == "synthetic"
    assert ua_result.data_source == "synthetic"
    assert ua_result.airline_filter == "UA"
    assert len(ua_result.flights) >= 2
    assert len(ua_result.flights) < len(all_result.flights)
    assert all(f.airline_code == "UA" for f in ua_result.flights)
    assert ua_result.flights == [
        f for f in all_result.flights if f.airline_code == "UA"
    ]


def test_flight_details_lookup_across_instances() -> None:
    provider_search = SyntheticFlightProvider()
    flights = provider_search.search_flights("EWR", "SFO", "2026-12-27")
    target = flights[0]

    # Lookup on the same provider instance
    assert provider_search.get_flight_details(target.flight_number, "2026-12-27") == target

    # Lookup on a brand-new provider / service instance without prior search
    fresh_service = FlightService(config=AppConfig(FLIGHT_API_PROVIDER="synthetic"))
    resolved = fresh_service.get_flight_details(target.flight_number, "2026-12-27")
    assert resolved == target

    # Unknown flight number returns None
    assert fresh_service.get_flight_details("ZZ9999", "2026-12-27") is None


def test_flight_service_auto_falls_back_when_amadeus_raises(
    caplog: pytest.LogCaptureFixture,
) -> None:
    cfg = AppConfig(
        FLIGHT_API_PROVIDER="auto",
        AMADEUS_CLIENT_ID="test_client_id",
        AMADEUS_CLIENT_SECRET="test_client_secret",
    )
    mock_amadeus = MagicMock()
    mock_amadeus.search_flights.side_effect = LiveFlightApiError(
        "Amadeus OAuth2 authentication failed with HTTP 401"
    )
    mock_amadeus.get_flight_details.side_effect = LiveFlightApiError("Timeout")

    service = FlightService(config=cfg, amadeus_provider=mock_amadeus)

    with caplog.at_level(logging.WARNING):
        result = service.search_flights("SFO", "JFK", "2026-12-28", airline_code="UA")

    mock_amadeus.search_flights.assert_called_once_with(
        origin_iata="SFO",
        destination_iata="JFK",
        date="2026-12-28",
        airline_code="UA",
    )
    assert result.data_source == "synthetic_fallback"
    assert result.fallback_reason is not None
    assert "401" in result.fallback_reason
    assert len(result.flights) >= 2
    assert all(f.airline_code == "UA" for f in result.flights)
    assert any("falling back to synthetic" in rec.message.lower() for rec in caplog.records)

    # Flight details also fall back cleanly
    details = service.get_flight_details(result.flights[0].flight_number, "2026-12-28")
    assert details == result.flights[0]


def test_flight_service_auto_uses_amadeus_live_when_healthy() -> None:
    cfg = AppConfig(
        FLIGHT_API_PROVIDER="auto",
        AMADEUS_CLIENT_ID="test_id",
        AMADEUS_CLIENT_SECRET="test_secret",
    )
    sample_live_flight = Flight(
        flight_number="UA1234",
        airline_code="UA",
        airline_name="United Airlines",
        origin_iata="SFO",
        destination_iata="JFK",
        departure_time="2026-12-28T08:00:00",
        arrival_time="2026-12-28T16:30:00",
        duration_minutes=330,
        stops=0,
        aircraft="Boeing 757-200",
        price_usd=349.50,
        terminal_origin="Terminal 3",
        terminal_destination="Terminal 7",
        status="Scheduled",
    )
    mock_amadeus = MagicMock()
    mock_amadeus.search_flights.return_value = [sample_live_flight]

    service = FlightService(config=cfg, amadeus_provider=mock_amadeus)
    result = service.search_flights("SFO", "JFK", "2026-12-28", airline="United")

    assert result.data_source == "amadeus_live"
    assert result.fallback_reason is None
    assert result.flights == [sample_live_flight]


def test_amadeus_provider_oauth_caching_and_offer_mapping() -> None:
    token_calls = 0
    offer_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_calls, offer_calls
        if request.url.path == "/v1/security/oauth2/token":
            token_calls += 1
            return httpx.Response(
                200,
                json={"access_token": "mock-bearer-token", "expires_in": 1799},
            )
        if request.url.path == "/v2/shopping/flight-offers":
            offer_calls += 1
            assert request.headers.get("Authorization") == "Bearer mock-bearer-token"
            assert request.url.params["originLocationCode"] == "SFO"
            assert request.url.params["destinationLocationCode"] == "EWR"
            assert request.url.params["includedAirlineCodes"] == "UA"
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "1",
                            "itineraries": [
                                {
                                    "duration": "PT5H25M",
                                    "segments": [
                                        {
                                            "departure": {
                                                "iataCode": "SFO",
                                                "terminal": "3",
                                                "at": "2026-12-28T09:00:00",
                                            },
                                            "arrival": {
                                                "iataCode": "EWR",
                                                "terminal": "C",
                                                "at": "2026-12-28T17:25:00",
                                            },
                                            "carrierCode": "UA",
                                            "number": "1892",
                                            "aircraft": {"code": "752"},
                                            "numberOfStops": 0,
                                        }
                                    ],
                                }
                            ],
                            "price": {"currency": "USD", "grandTotal": "389.20"},
                            "validatingAirlineCodes": ["UA"],
                        }
                    ],
                    "dictionaries": {
                        "carriers": {"UA": "UNITED AIRLINES"},
                        "aircraft": {"752": "BOEING 757-200"},
                    },
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport, base_url="https://test.api.amadeus.com") as client:
        provider = AmadeusFlightProvider(
            client_id="cid",
            client_secret="csecret",
            timeout_seconds=5.0,
            http_client=client,
        )
        first = provider.search_flights("SFO", "EWR", "2026-12-28", airline_code="UA")
        second = provider.search_flights("SFO", "EWR", "2026-12-28", airline_code="UA")

        assert token_calls == 1  # OAuth2 token cached across calls
        assert offer_calls == 2
        assert len(first) == 1
        assert first == second
        assert first[0].flight_number == "UA1892"
        assert first[0].airline_name == "United Airlines"
        assert first[0].duration_minutes == 325
        assert first[0].price_usd == 389.20
        assert first[0].terminal_origin == "Terminal 3"
        assert first[0].terminal_destination == "Terminal C"


def test_amadeus_provider_raises_live_flight_api_error_on_http_failure() -> None:
    def failing_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid_client"})

    transport = httpx.MockTransport(failing_handler)
    with httpx.Client(transport=transport, base_url="https://test.api.amadeus.com") as client:
        provider = AmadeusFlightProvider(
            client_id="bad_id",
            client_secret="bad_secret",
            http_client=client,
        )
        with pytest.raises(LiveFlightApiError, match="401"):
            provider.search_flights("SFO", "JFK", "2026-12-28")
