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

"""Unit tests for US airport resolution and airline normalization."""

from __future__ import annotations

import pytest

from app.data.airports import (
    US_AIRLINES,
    US_AIRPORTS,
    haversine_miles,
    normalize_airline,
    resolve_airport,
)

EXPECTED_30_IATA_CODES = {
    "JFK",
    "EWR",
    "LGA",
    "SFO",
    "OAK",
    "SJC",
    "LAX",
    "ORD",
    "MDW",
    "DEN",
    "ATL",
    "DFW",
    "IAH",
    "SEA",
    "BOS",
    "MIA",
    "FLL",
    "IAD",
    "DCA",
    "BWI",
    "PHX",
    "LAS",
    "MCO",
    "CLT",
    "MSP",
    "DTW",
    "PHL",
    "SAN",
    "AUS",
    "SLC",
}


def test_catalog_contains_all_30_major_us_airports() -> None:
    assert set(US_AIRPORTS.keys()) == EXPECTED_30_IATA_CODES
    assert len(US_AIRPORTS) == 30
    for code, airport in US_AIRPORTS.items():
        assert airport.iata_code == code
        assert airport.timezone.startswith("America/")
        assert len(airport.state) == 2


@pytest.mark.parametrize(
    ("query", "expected_iata"),
    [
        ("JFK", "JFK"),
        ("sfo", "SFO"),
        ("  ord  ", "ORD"),
        ("BOS", "BOS"),
        ("slc", "SLC"),
    ],
)
def test_resolve_airport_exact_iata_codes(query: str, expected_iata: str) -> None:
    result = resolve_airport(query)
    assert result.status == "resolved"
    assert len(result.matches) == 1
    assert result.matches[0].iata_code == expected_iata


@pytest.mark.parametrize(
    ("query", "expected_iata"),
    [
        ("Seattle", "SEA"),
        ("Austin, TX", "AUS"),
        ("San Francisco", "SFO"),
        ("Newark", "EWR"),
        ("Denver", "DEN"),
        ("Las Vegas", "LAS"),
        ("Dulles", "IAD"),
        ("LaGuardia", "LGA"),
        ("O'Hare", "ORD"),
        ("Seatle", "SEA"),  # fuzzy match
    ],
)
def test_resolve_airport_city_and_partial_or_fuzzy_names(
    query: str, expected_iata: str
) -> None:
    result = resolve_airport(query)
    assert result.status == "resolved"
    assert len(result.matches) == 1
    assert result.matches[0].iata_code == expected_iata


@pytest.mark.parametrize(
    ("query", "expected_codes"),
    [
        ("NYC", {"JFK", "EWR", "LGA"}),
        ("New York", {"JFK", "EWR", "LGA"}),
        ("Chicago", {"ORD", "MDW"}),
        ("Washington DC", {"IAD", "DCA", "BWI"}),
        ("Bay Area", {"SFO", "OAK", "SJC"}),
    ],
)
def test_resolve_airport_metro_ambiguity(
    query: str, expected_codes: set[str]
) -> None:
    result = resolve_airport(query)
    assert result.status == "ambiguous"
    returned_codes = {airport.iata_code for airport in result.matches}
    assert returned_codes == expected_codes
    assert "multiple airports" in result.message.lower()


@pytest.mark.parametrize("query", ["LHR", "CDG", "NRT", "London", "Paris", "", "   "])
def test_resolve_airport_rejects_non_us_and_empty_queries(query: str) -> None:
    result = resolve_airport(query)
    assert result.status == "not_found"
    assert result.matches == []
    assert result.message


@pytest.mark.parametrize(
    ("raw_airline", "expected"),
    [
        ("United", ("UA", "United Airlines")),
        ("united airlines", ("UA", "United Airlines")),
        ("ua", ("UA", "United Airlines")),
        ("Delta", ("DL", "Delta Air Lines")),
        ("AA", ("AA", "American Airlines")),
        ("Southwest Airlines", ("WN", "Southwest Airlines")),
        ("jet blue", ("B6", "JetBlue Airways")),
        ("Alaska", ("AS", "Alaska Airlines")),
        ("Spirit", ("NK", "Spirit Airlines")),
        ("Frontier Airlines", ("F9", "Frontier Airlines")),
    ],
)
def test_normalize_airline_aliases(
    raw_airline: str, expected: tuple[str, str]
) -> None:
    assert set(US_AIRLINES.keys()) == {"UA", "DL", "AA", "WN", "B6", "AS", "NK", "F9"}
    assert normalize_airline(raw_airline) == expected


@pytest.mark.parametrize("raw_airline", [None, "", "   ", "any", "British Airways", "BA"])
def test_normalize_airline_returns_none_when_unset_or_unsupported(
    raw_airline: str | None,
) -> None:
    assert normalize_airline(raw_airline) is None


def test_haversine_distance_sanity() -> None:
    sfo = US_AIRPORTS["SFO"]
    lax = US_AIRPORTS["LAX"]
    jfk = US_AIRPORTS["JFK"]

    sfo_lax_miles = haversine_miles(sfo, lax)
    sfo_jfk_miles = haversine_miles(sfo, jfk)

    assert 300 < sfo_lax_miles < 400
    assert 2500 < sfo_jfk_miles < 2650
