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

"""Catalog of 30 major US airports, US airlines, and resolution helpers."""

from __future__ import annotations

import difflib
import math
import re

from app.data.models import Airport, AirportResolutionResult

# ---------------------------------------------------------------------------
# Catalog of 30 Major US Airports
# ---------------------------------------------------------------------------

_AIRPORT_LIST: tuple[Airport, ...] = (
    Airport(
        iata_code="JFK",
        name="John F. Kennedy International Airport",
        city="New York",
        state="NY",
        metro_area="New York",
        timezone="America/New_York",
        lat=40.6413,
        lon=-73.7781,
    ),
    Airport(
        iata_code="EWR",
        name="Newark Liberty International Airport",
        city="Newark",
        state="NJ",
        metro_area="New York",
        timezone="America/New_York",
        lat=40.6895,
        lon=-74.1745,
    ),
    Airport(
        iata_code="LGA",
        name="LaGuardia Airport",
        city="New York",
        state="NY",
        metro_area="New York",
        timezone="America/New_York",
        lat=40.7769,
        lon=-73.8740,
    ),
    Airport(
        iata_code="SFO",
        name="San Francisco International Airport",
        city="San Francisco",
        state="CA",
        metro_area="San Francisco Bay Area",
        timezone="America/Los_Angeles",
        lat=37.6213,
        lon=-122.3790,
    ),
    Airport(
        iata_code="OAK",
        name="Oakland International Airport",
        city="Oakland",
        state="CA",
        metro_area="San Francisco Bay Area",
        timezone="America/Los_Angeles",
        lat=37.7126,
        lon=-122.2197,
    ),
    Airport(
        iata_code="SJC",
        name="San Jose Mineta International Airport",
        city="San Jose",
        state="CA",
        metro_area="San Francisco Bay Area",
        timezone="America/Los_Angeles",
        lat=37.3639,
        lon=-121.9289,
    ),
    Airport(
        iata_code="LAX",
        name="Los Angeles International Airport",
        city="Los Angeles",
        state="CA",
        metro_area="Los Angeles",
        timezone="America/Los_Angeles",
        lat=33.9416,
        lon=-118.4085,
    ),
    Airport(
        iata_code="ORD",
        name="Chicago O'Hare International Airport",
        city="Chicago",
        state="IL",
        metro_area="Chicago",
        timezone="America/Chicago",
        lat=41.9742,
        lon=-87.9073,
    ),
    Airport(
        iata_code="MDW",
        name="Chicago Midway International Airport",
        city="Chicago",
        state="IL",
        metro_area="Chicago",
        timezone="America/Chicago",
        lat=41.7868,
        lon=-87.7522,
    ),
    Airport(
        iata_code="DEN",
        name="Denver International Airport",
        city="Denver",
        state="CO",
        metro_area="Denver",
        timezone="America/Denver",
        lat=39.8561,
        lon=-104.6737,
    ),
    Airport(
        iata_code="ATL",
        name="Hartsfield-Jackson Atlanta International Airport",
        city="Atlanta",
        state="GA",
        metro_area="Atlanta",
        timezone="America/New_York",
        lat=33.6407,
        lon=-84.4277,
    ),
    Airport(
        iata_code="DFW",
        name="Dallas/Fort Worth International Airport",
        city="Dallas",
        state="TX",
        metro_area="Dallas-Fort Worth",
        timezone="America/Chicago",
        lat=32.8998,
        lon=-97.0403,
    ),
    Airport(
        iata_code="IAH",
        name="George Bush Intercontinental Airport",
        city="Houston",
        state="TX",
        metro_area="Houston",
        timezone="America/Chicago",
        lat=29.9902,
        lon=-95.3368,
    ),
    Airport(
        iata_code="SEA",
        name="Seattle-Tacoma International Airport",
        city="Seattle",
        state="WA",
        metro_area="Seattle",
        timezone="America/Los_Angeles",
        lat=47.4502,
        lon=-122.3088,
    ),
    Airport(
        iata_code="BOS",
        name="Boston Logan International Airport",
        city="Boston",
        state="MA",
        metro_area="Boston",
        timezone="America/New_York",
        lat=42.3656,
        lon=-71.0096,
    ),
    Airport(
        iata_code="MIA",
        name="Miami International Airport",
        city="Miami",
        state="FL",
        metro_area="South Florida",
        timezone="America/New_York",
        lat=25.7959,
        lon=-80.2870,
    ),
    Airport(
        iata_code="FLL",
        name="Fort Lauderdale-Hollywood International Airport",
        city="Fort Lauderdale",
        state="FL",
        metro_area="South Florida",
        timezone="America/New_York",
        lat=26.0742,
        lon=-80.1506,
    ),
    Airport(
        iata_code="IAD",
        name="Washington Dulles International Airport",
        city="Dulles",
        state="VA",
        metro_area="Washington, D.C.",
        timezone="America/New_York",
        lat=38.9531,
        lon=-77.4565,
    ),
    Airport(
        iata_code="DCA",
        name="Ronald Reagan Washington National Airport",
        city="Arlington",
        state="VA",
        metro_area="Washington, D.C.",
        timezone="America/New_York",
        lat=38.8512,
        lon=-77.0402,
    ),
    Airport(
        iata_code="BWI",
        name="Baltimore/Washington International Thurgood Marshall Airport",
        city="Baltimore",
        state="MD",
        metro_area="Washington, D.C.",
        timezone="America/New_York",
        lat=39.1774,
        lon=-76.6684,
    ),
    Airport(
        iata_code="PHX",
        name="Phoenix Sky Harbor International Airport",
        city="Phoenix",
        state="AZ",
        metro_area="Phoenix",
        timezone="America/Phoenix",
        lat=33.4373,
        lon=-112.0078,
    ),
    Airport(
        iata_code="LAS",
        name="Harry Reid International Airport",
        city="Las Vegas",
        state="NV",
        metro_area="Las Vegas",
        timezone="America/Los_Angeles",
        lat=36.0840,
        lon=-115.1537,
    ),
    Airport(
        iata_code="MCO",
        name="Orlando International Airport",
        city="Orlando",
        state="FL",
        metro_area="Orlando",
        timezone="America/New_York",
        lat=28.4312,
        lon=-81.3081,
    ),
    Airport(
        iata_code="CLT",
        name="Charlotte Douglas International Airport",
        city="Charlotte",
        state="NC",
        metro_area="Charlotte",
        timezone="America/New_York",
        lat=35.2144,
        lon=-80.9473,
    ),
    Airport(
        iata_code="MSP",
        name="Minneapolis-Saint Paul International Airport",
        city="Minneapolis",
        state="MN",
        metro_area="Minneapolis-Saint Paul",
        timezone="America/Chicago",
        lat=44.8848,
        lon=-93.2223,
    ),
    Airport(
        iata_code="DTW",
        name="Detroit Metropolitan Wayne County Airport",
        city="Detroit",
        state="MI",
        metro_area="Detroit",
        timezone="America/Detroit",
        lat=42.2162,
        lon=-83.3554,
    ),
    Airport(
        iata_code="PHL",
        name="Philadelphia International Airport",
        city="Philadelphia",
        state="PA",
        metro_area="Philadelphia",
        timezone="America/New_York",
        lat=39.8744,
        lon=-75.2424,
    ),
    Airport(
        iata_code="SAN",
        name="San Diego International Airport",
        city="San Diego",
        state="CA",
        metro_area="San Diego",
        timezone="America/Los_Angeles",
        lat=32.7338,
        lon=-117.1933,
    ),
    Airport(
        iata_code="AUS",
        name="Austin-Bergstrom International Airport",
        city="Austin",
        state="TX",
        metro_area="Austin",
        timezone="America/Chicago",
        lat=30.1975,
        lon=-97.6664,
    ),
    Airport(
        iata_code="SLC",
        name="Salt Lake City International Airport",
        city="Salt Lake City",
        state="UT",
        metro_area="Salt Lake City",
        timezone="America/Denver",
        lat=40.7899,
        lon=-111.9791,
    ),
)

US_AIRPORTS: dict[str, Airport] = {airport.iata_code: airport for airport in _AIRPORT_LIST}

# Multi-airport metro aliases -> tuple of IATA codes
_AMBIGUOUS_METRO_ALIASES: dict[str, tuple[str, ...]] = {
    "new york": ("JFK", "EWR", "LGA"),
    "new york ny": ("JFK", "EWR", "LGA"),
    "new york city": ("JFK", "EWR", "LGA"),
    "nyc": ("JFK", "EWR", "LGA"),
    "ny metro": ("JFK", "EWR", "LGA"),
    "tri state": ("JFK", "EWR", "LGA"),
    "chicago": ("ORD", "MDW"),
    "chicago il": ("ORD", "MDW"),
    "chi": ("ORD", "MDW"),
    "chicagoland": ("ORD", "MDW"),
    "washington": ("IAD", "DCA", "BWI"),
    "washington dc": ("IAD", "DCA", "BWI"),
    "washington d c": ("IAD", "DCA", "BWI"),
    "dc": ("IAD", "DCA", "BWI"),
    "d c": ("IAD", "DCA", "BWI"),
    "dmv": ("IAD", "DCA", "BWI"),
    "was": ("IAD", "DCA", "BWI"),
    "bay area": ("SFO", "OAK", "SJC"),
    "sf bay area": ("SFO", "OAK", "SJC"),
    "san francisco bay area": ("SFO", "OAK", "SJC"),
    "silicon valley": ("SFO", "OAK", "SJC"),
    "south florida": ("MIA", "FLL"),
}

# Single-airport city / nickname / historic airport name aliases -> IATA code
_SINGLE_AIRPORT_ALIASES: dict[str, str] = {
    "sf": "SFO",
    "san fran": "SFO",
    "la": "LAX",
    "vegas": "LAS",
    "mccarran": "LAS",
    "harry reid": "LAS",
    "philly": "PHL",
    "indy": "",  # unused placeholder guard
    "fort worth": "DFW",
    "dallas fort worth": "DFW",
    "dfw metroplex": "DFW",
    "st paul": "MSP",
    "saint paul": "MSP",
    "minneapolis st paul": "MSP",
    "minneapolis saint paul": "MSP",
    "twin cities": "MSP",
    "ft lauderdale": "FLL",
    "seatac": "SEA",
    "sea tac": "SEA",
    "tacoma": "SEA",
    "ohare": "ORD",
    "o hare": "ORD",
    "midway": "MDW",
    "dulles": "IAD",
    "reagan": "DCA",
    "reagan national": "DCA",
    "washington national": "DCA",
    "national airport": "DCA",
    "kennedy": "JFK",
    "john f kennedy": "JFK",
    "laguardia": "LGA",
    "la guardia": "LGA",
    "newark liberty": "EWR",
    "logan": "BOS",
    "sky harbor": "PHX",
    "hartsfield": "ATL",
    "hartsfield jackson": "ATL",
    "bush intercontinental": "IAH",
    "george bush": "IAH",
    "bergstrom": "AUS",
    "mineta": "SJC",
    "salt lake": "SLC",
}
_SINGLE_AIRPORT_ALIASES = {k: v for k, v in _SINGLE_AIRPORT_ALIASES.items() if v}

# ---------------------------------------------------------------------------
# US Airline Registry & Normalization
# ---------------------------------------------------------------------------

US_AIRLINES: dict[str, str] = {
    "UA": "United Airlines",
    "DL": "Delta Air Lines",
    "AA": "American Airlines",
    "WN": "Southwest Airlines",
    "B6": "JetBlue Airways",
    "AS": "Alaska Airlines",
    "NK": "Spirit Airlines",
    "F9": "Frontier Airlines",
}

_AIRLINE_ALIASES: dict[str, str] = {
    # United Airlines
    "ua": "UA",
    "united": "UA",
    "united airlines": "UA",
    "united air lines": "UA",
    # Delta Air Lines
    "dl": "DL",
    "delta": "DL",
    "delta air lines": "DL",
    "delta airlines": "DL",
    # American Airlines
    "aa": "AA",
    "american": "AA",
    "american airlines": "AA",
    # Southwest Airlines
    "wn": "WN",
    "southwest": "WN",
    "southwest airlines": "WN",
    # JetBlue Airways
    "b6": "B6",
    "jetblue": "B6",
    "jet blue": "B6",
    "jetblue airways": "B6",
    "jetblue airlines": "B6",
    # Alaska Airlines
    "as": "AS",
    "alaska": "AS",
    "alaska airlines": "AS",
    # Spirit Airlines
    "nk": "NK",
    "spirit": "NK",
    "spirit airlines": "NK",
    # Frontier Airlines
    "f9": "F9",
    "frontier": "F9",
    "frontier airlines": "F9",
}


def _clean_text(raw: str) -> str:
    """Normalize case, punctuation, and whitespace for matching."""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", raw.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def get_airport(iata_code: str) -> Airport | None:
    """Return the Airport model for an exact 3-letter US IATA code, if present."""
    if not iata_code:
        return None
    return US_AIRPORTS.get(iata_code.strip().upper())


def haversine_miles(origin: Airport, destination: Airport) -> float:
    """Compute great-circle distance in statute miles between two airports."""
    earth_radius_miles = 3958.8
    lat1 = math.radians(origin.lat)
    lat2 = math.radians(destination.lat)
    dlat = math.radians(destination.lat - origin.lat)
    dlon = math.radians(destination.lon - origin.lon)

    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return earth_radius_miles * c


def resolve_airport(query: str) -> AirportResolutionResult:
    """Resolve a user airport/city/metro query against the 30-airport US catalog."""
    raw_query = (query or "").strip()
    if not raw_query:
        return AirportResolutionResult(
            status="not_found",
            query=query,
            matches=[],
            message="Please provide a US airport code, city, or metro area.",
        )

    # 1. Exact 3-letter IATA code match
    upper_token = raw_query.upper()
    if len(upper_token) == 3 and upper_token.isalpha() and upper_token in US_AIRPORTS:
        airport = US_AIRPORTS[upper_token]
        return AirportResolutionResult(
            status="resolved",
            query=query,
            matches=[airport],
            message=f"Resolved '{raw_query}' to {airport.name} ({airport.iata_code}).",
        )

    normalized = _clean_text(raw_query)
    if not normalized:
        return AirportResolutionResult(
            status="not_found",
            query=query,
            matches=[],
            message=f"No US airport matched '{raw_query}'.",
        )

    # 2. Multi-airport metropolitan area aliases (e.g., NYC, New York, Chicago, Washington DC, Bay Area)
    if normalized in _AMBIGUOUS_METRO_ALIASES:
        codes = _AMBIGUOUS_METRO_ALIASES[normalized]
        matches = [US_AIRPORTS[code] for code in codes]
        formatted = ", ".join(f"{a.iata_code} ({a.name})" for a in matches)
        return AirportResolutionResult(
            status="ambiguous",
            query=query,
            matches=matches,
            message=(
                f"'{raw_query}' is served by multiple airports: {formatted}. "
                "Please specify which airport you prefer."
            ),
        )

    # 3. Explicit single-airport aliases / nicknames
    if normalized in _SINGLE_AIRPORT_ALIASES:
        airport = US_AIRPORTS[_SINGLE_AIRPORT_ALIASES[normalized]]
        return AirportResolutionResult(
            status="resolved",
            query=query,
            matches=[airport],
            message=f"Resolved '{raw_query}' to {airport.name} ({airport.iata_code}).",
        )

    # 4. Exact city or "city state" match
    city_matches: list[Airport] = []
    for airport in _AIRPORT_LIST:
        city_norm = _clean_text(airport.city)
        city_state_norm = f"{city_norm} {airport.state.lower()}"
        if normalized in (city_norm, city_state_norm):
            city_matches.append(airport)

    if len(city_matches) == 1:
        airport = city_matches[0]
        return AirportResolutionResult(
            status="resolved",
            query=query,
            matches=[airport],
            message=f"Resolved '{raw_query}' to {airport.name} ({airport.iata_code}).",
        )
    if len(city_matches) > 1:
        formatted = ", ".join(f"{a.iata_code} ({a.name})" for a in city_matches)
        return AirportResolutionResult(
            status="ambiguous",
            query=query,
            matches=city_matches,
            message=(
                f"'{raw_query}' matches multiple airports: {formatted}. "
                "Please specify which airport you prefer."
            ),
        )

    # Check parenthetical or embedded IATA code like "San Francisco (SFO)"
    iata_in_parens = re.search(r"\b([A-Za-z]{3})\b", raw_query)
    if iata_in_parens and len(raw_query) > 3:
        for token in re.findall(r"\b([A-Za-z]{3})\b", raw_query):
            candidate = token.upper()
            if candidate in US_AIRPORTS:
                airport = US_AIRPORTS[candidate]
                return AirportResolutionResult(
                    status="resolved",
                    query=query,
                    matches=[airport],
                    message=f"Resolved '{raw_query}' to {airport.name} ({airport.iata_code}).",
                )

    # 5. Partial / substring match on airport name or metro area (for queries >= 4 chars)
    if len(normalized) >= 4:
        generic_words = {"airport", "international", "national", "regional", "air", "field"}
        query_tokens = [tok for tok in normalized.split() if tok not in generic_words]
        if query_tokens:
            name_matches: list[Airport] = []
            for airport in _AIRPORT_LIST:
                searchable = _clean_text(f"{airport.name} {airport.city}")
                if all(tok in searchable.split() or tok in searchable for tok in query_tokens):
                    name_matches.append(airport)

            if len(name_matches) == 1:
                airport = name_matches[0]
                return AirportResolutionResult(
                    status="resolved",
                    query=query,
                    matches=[airport],
                    message=f"Resolved '{raw_query}' to {airport.name} ({airport.iata_code}).",
                )
            if len(name_matches) > 1:
                formatted = ", ".join(f"{a.iata_code} ({a.name})" for a in name_matches)
                return AirportResolutionResult(
                    status="ambiguous",
                    query=query,
                    matches=name_matches,
                    message=(
                        f"'{raw_query}' matches multiple airports: {formatted}. "
                        "Please specify which airport you prefer."
                    ),
                )

        # 6. Fuzzy match against metro aliases, cities, and airport names (never 3-letter codes)
        fuzzy_Lookup: dict[str, list[Airport]] = {}
        for alias, codes in _AMBIGUOUS_METRO_ALIASES.items():
            if len(alias) >= 4:
                fuzzy_Lookup[alias] = [US_AIRPORTS[c] for c in codes]
        for alias, code in _SINGLE_AIRPORT_ALIASES.items():
            if len(alias) >= 4:
                fuzzy_Lookup[alias] = [US_AIRPORTS[code]]
        for airport in _AIRPORT_LIST:
            fuzzy_Lookup[_clean_text(airport.city)] = [
                a for a in _AIRPORT_LIST if _clean_text(a.city) == _clean_text(airport.city)
            ]
            fuzzy_Lookup[_clean_text(airport.name)] = [airport]

        close_keys = difflib.get_close_matches(
            normalized, list(fuzzy_Lookup.keys()), n=1, cutoff=0.8
        )
        if close_keys:
            matched_airports = fuzzy_Lookup[close_keys[0]]
            if len(matched_airports) == 1:
                airport = matched_airports[0]
                return AirportResolutionResult(
                    status="resolved",
                    query=query,
                    matches=[airport],
                    message=f"Resolved '{raw_query}' to {airport.name} ({airport.iata_code}).",
                )
            formatted = ", ".join(f"{a.iata_code} ({a.name})" for a in matched_airports)
            return AirportResolutionResult(
                status="ambiguous",
                query=query,
                matches=matched_airports,
                message=(
                    f"'{raw_query}' matches multiple airports: {formatted}. "
                    "Please specify which airport you prefer."
                ),
            )

    return AirportResolutionResult(
        status="not_found",
        query=query,
        matches=[],
        message=(
            f"Could not find a supported US airport matching '{raw_query}'. "
            "This service supports domestic flights across 30 major US airports "
            "(e.g., JFK, EWR, LGA, SFO, LAX, ORD, ATL, DFW, DEN, SEA, BOS, MIA, IAD)."
        ),
    )


def normalize_airline(airline: str | None) -> tuple[str, str] | None:
    """Normalize a US airline code or name/alias to (iata_code, canonical_name)."""
    if airline is None:
        return None
    cleaned = _clean_text(airline)
    if not cleaned or cleaned in {"any", "all", "none"}:
        return None

    # Direct code or alias match
    if cleaned in _AIRLINE_ALIASES:
        code = _AIRLINE_ALIASES[cleaned]
        return (code, US_AIRLINES[code])

    # Handle inputs like "United (UA)" or "UA - United Airlines"
    tokens = cleaned.split()
    for token in tokens:
        if len(token) == 2 and token in _AIRLINE_ALIASES:
            code = _AIRLINE_ALIASES[token]
            return (code, US_AIRLINES[code])

    for alias, code in _AIRLINE_ALIASES.items():
        if len(alias) >= 5 and alias in cleaned:
            return (code, US_AIRLINES[code])

    return None
