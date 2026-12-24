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

"""Deterministic synthetic flight data provider for US domestic routes."""

from __future__ import annotations

import datetime as dt
import hashlib
import random
import re
from zoneinfo import ZoneInfo

from app.data.airports import (
    US_AIRLINES,
    US_AIRPORTS,
    haversine_miles,
    normalize_airline,
)
from app.data.models import Airport, Flight
from app.data.providers.base import FlightDataProvider

# Ordered airport pairs (30 * 29 = 870 pairs) for collision-free reversible flight numbers.
_AIRPORT_CODES: tuple[str, ...] = tuple(US_AIRPORTS.keys())
_ORDERED_ROUTES: tuple[tuple[str, str], ...] = tuple(
    (orig, dest)
    for orig in _AIRPORT_CODES
    for dest in _AIRPORT_CODES
    if orig != dest
)
_ROUTE_TO_INDEX: dict[tuple[str, str], int] = {
    pair: idx for idx, pair in enumerate(_ORDERED_ROUTES)
}

# Bijection constants over 0..8899 (gcd(3739, 8900) == 1) for 4-digit flight numbers 1000..9899.
_MODULUS = 8900
_MULTIPLIER = 3739
_INV_MULTIPLIER = pow(_MULTIPLIER, -1, _MODULUS)
_MAX_SLOTS_PER_ROUTE = 10

_AIRCRAFT_BY_AIRLINE: dict[str, dict[str, tuple[str, ...]]] = {
    "UA": {
        "short": ("Boeing 737-800", "Airbus A319", "Boeing 737 MAX 8"),
        "medium": ("Boeing 737 MAX 8", "Boeing 737-900ER", "Airbus A321neo"),
        "long": ("Boeing 757-200", "Boeing 787-9 Dreamliner", "Airbus A321neo"),
    },
    "DL": {
        "short": ("Airbus A220-300", "Boeing 737-800", "Airbus A319"),
        "medium": ("Boeing 737-900ER", "Airbus A321", "Airbus A220-300"),
        "long": ("Airbus A321neo", "Boeing 757-200", "Boeing 767-300ER"),
    },
    "AA": {
        "short": ("Boeing 737-800", "Airbus A319", "Airbus A320"),
        "medium": ("Boeing 737 MAX 8", "Airbus A321", "Boeing 737-800"),
        "long": ("Airbus A321neo", "Airbus A321T", "Boeing 787-8 Dreamliner"),
    },
    "WN": {
        "short": ("Boeing 737-700", "Boeing 737-800", "Boeing 737 MAX 8"),
        "medium": ("Boeing 737-800", "Boeing 737 MAX 8"),
        "long": ("Boeing 737 MAX 8", "Boeing 737-800"),
    },
    "B6": {
        "short": ("Airbus A220-300", "Airbus A320"),
        "medium": ("Airbus A320", "Airbus A321"),
        "long": ("Airbus A321 Mint", "Airbus A321neo"),
    },
    "AS": {
        "short": ("Boeing 737-800", "Boeing 737-900ER"),
        "medium": ("Boeing 737 MAX 9", "Boeing 737-900ER"),
        "long": ("Boeing 737 MAX 9", "Boeing 737-900ER"),
    },
    "NK": {
        "short": ("Airbus A320neo", "Airbus A319"),
        "medium": ("Airbus A320neo", "Airbus A321"),
        "long": ("Airbus A321neo", "Airbus A320neo"),
    },
    "F9": {
        "short": ("Airbus A320neo", "Airbus A321neo"),
        "medium": ("Airbus A320neo", "Airbus A321neo"),
        "long": ("Airbus A321neo", "Airbus A320neo"),
    },
}

_HUB_TERMINALS: dict[tuple[str, str], str] = {
    ("SFO", "UA"): "Terminal 3",
    ("EWR", "UA"): "Terminal C",
    ("ORD", "UA"): "Terminal 1",
    ("IAH", "UA"): "Terminal C",
    ("DEN", "UA"): "Concourse B",
    ("IAD", "UA"): "Concourse C",
    ("LAX", "UA"): "Terminal 7",
    ("ATL", "DL"): "Terminal South",
    ("JFK", "DL"): "Terminal 4",
    ("LAX", "DL"): "Terminal 3",
    ("DTW", "DL"): "McNamara Terminal",
    ("MSP", "DL"): "Terminal 1",
    ("SLC", "DL"): "Concourse A",
    ("BOS", "DL"): "Terminal A",
    ("DFW", "AA"): "Terminal C",
    ("CLT", "AA"): "Concourse B",
    ("MIA", "AA"): "North Terminal",
    ("ORD", "AA"): "Terminal 3",
    ("PHX", "AA"): "Terminal 4",
    ("PHL", "AA"): "Terminal B",
    ("JFK", "B6"): "Terminal 5",
    ("BOS", "B6"): "Terminal C",
    ("FLL", "B6"): "Terminal 3",
    ("SEA", "AS"): "North Satellite",
    ("MDW", "WN"): "Concourse B",
    ("LAS", "WN"): "Terminal 1",
    ("BWI", "WN"): "Concourse A",
}

_DEFAULT_TERMINALS: tuple[str, ...] = (
    "Terminal 1",
    "Terminal 2",
    "Terminal 3",
    "Terminal 4",
    "Terminal A",
    "Terminal B",
    "Terminal C",
)


def _deterministic_seed(*parts: str) -> int:
    digest = hashlib.sha256(":".join(parts).encode("utf-8")).hexdigest()
    return int(digest[:16], 16)


def _parse_iso_date(date_str: str) -> dt.date:
    try:
        return dt.date.fromisoformat(date_str.strip())
    except ValueError as exc:
        raise ValueError(
            f"Invalid date '{date_str}'. Expected YYYY-MM-DD format."
        ) from exc


def _encode_flight_number(
    airline_code: str, route_idx: int, slot_idx: int, date_str: str
) -> str:
    offset = _deterministic_seed(airline_code, date_str) % _MODULUS
    x = route_idx * _MAX_SLOTS_PER_ROUTE + slot_idx
    num = ((x * _MULTIPLIER + offset) % _MODULUS) + 1000
    return f"{airline_code}{num}"


def _decode_flight_number(
    flight_number: str, date_str: str
) -> tuple[str, str, str] | None:
    match = re.fullmatch(r"([A-Za-z0-9]{2})\s*(\d{4})", flight_number.strip())
    if not match:
        return None
    airline_code = match.group(1).upper()
    if airline_code not in US_AIRLINES:
        return None
    num = int(match.group(2))
    if not (1000 <= num < 1000 + _MODULUS):
        return None

    offset = _deterministic_seed(airline_code, date_str) % _MODULUS
    x = ((num - 1000 - offset) * _INV_MULTIPLIER) % _MODULUS
    route_idx, _slot_idx = divmod(x, _MAX_SLOTS_PER_ROUTE)
    if 0 <= route_idx < len(_ORDERED_ROUTES):
        orig, dest = _ORDERED_ROUTES[route_idx]
        return (airline_code, orig, dest)
    return None


class SyntheticFlightProvider(FlightDataProvider):
    """Generates repeatable, distance-accurate US domestic flight schedules."""

    def __init__(self) -> None:
        self._route_cache: dict[tuple[str, str, str], list[Flight]] = {}
        self._flight_index: dict[tuple[str, str], Flight] = {}

    def search_flights(
        self,
        origin_iata: str,
        destination_iata: str,
        date: str,
        airline_code: str | None = None,
    ) -> list[Flight]:
        orig = origin_iata.strip().upper()
        dest = destination_iata.strip().upper()
        flight_date = _parse_iso_date(date)
        normalized_date = flight_date.isoformat()

        if orig not in US_AIRPORTS:
            raise ValueError(f"Unsupported or non-US origin airport: '{origin_iata}'.")
        if dest not in US_AIRPORTS:
            raise ValueError(
                f"Unsupported or non-US destination airport: '{destination_iata}'."
            )
        if orig == dest:
            raise ValueError("Origin and destination airports must be different.")

        all_flights = self._get_or_build_route(orig, dest, normalized_date)

        if airline_code is None or not airline_code.strip():
            return list(all_flights)

        normalized = normalize_airline(airline_code)
        target_code = (
            normalized[0] if normalized is not None else airline_code.strip().upper()
        )
        return [flight for flight in all_flights if flight.airline_code == target_code]

    def get_flight_details(
        self,
        flight_number: str,
        date: str,
    ) -> Flight | None:
        if not flight_number or not flight_number.strip():
            return None
        flight_date = _parse_iso_date(date)
        normalized_date = flight_date.isoformat()
        compact_fn = re.sub(r"\s+", "", flight_number.strip().upper())

        cached = self._flight_index.get((compact_fn, normalized_date))
        if cached is not None:
            return cached

        decoded = _decode_flight_number(compact_fn, normalized_date)
        if decoded is None:
            return None

        _airline_code, orig, dest = decoded
        self._get_or_build_route(orig, dest, normalized_date)
        return self._flight_index.get((compact_fn, normalized_date))

    def _get_or_build_route(
        self, orig: str, dest: str, normalized_date: str
    ) -> list[Flight]:
        cache_key = (orig, dest, normalized_date)
        if cache_key in self._route_cache:
            return self._route_cache[cache_key]

        origin_airport = US_AIRPORTS[orig]
        dest_airport = US_AIRPORTS[dest]
        flight_date = dt.date.fromisoformat(normalized_date)
        rng = random.Random(_deterministic_seed(orig, dest, normalized_date))
        route_idx = _ROUTE_TO_INDEX[(orig, dest)]

        distance_miles = haversine_miles(origin_airport, dest_airport)
        base_nonstop_minutes = self._estimate_nonstop_minutes(
            origin_airport, dest_airport, distance_miles
        )
        haul_bucket = (
            "short"
            if distance_miles < 600
            else ("medium" if distance_miles < 1600 else "long")
        )

        # Deterministic multi-airline slot templates spanning morning, afternoon, and evening.
        # UA has 3 guaranteed slots (morning nonstop, afternoon, evening nonstop) alongside
        # DL, AA, WN, B6, AS, and a rotating value carrier (NK/F9).
        budget_carrier = rng.choice(("NK", "F9"))
        slot_specs: list[tuple[str, int, int]] = [
            # (airline_code, base_departure_hour, stops)
            ("UA", 6, 0),    # Morning United non-stop
            ("DL", 7, 0),    # Morning Delta non-stop
            ("AA", 9, 0),    # Morning American non-stop
            ("WN", 10, 1 if distance_miles > 900 else 0),  # Late-morning Southwest
            ("UA", 12, 1 if distance_miles > 500 else 0),  # Midday United (1-stop on longer routes)
            ("B6", 14, 0),   # Afternoon JetBlue non-stop
            ("AS", 15, 1),   # Afternoon Alaska 1-stop
            ("UA", 17, 0),   # Evening United non-stop
            ("DL", 19, 1),   # Evening Delta 1-stop
            (budget_carrier, 20, 0 if distance_miles < 1400 else 1),  # Night value option
        ]

        flights: list[Flight] = []
        origin_tz = ZoneInfo(origin_airport.timezone)
        dest_tz = ZoneInfo(dest_airport.timezone)

        for slot_idx, (airline_code, base_hour, stops) in enumerate(slot_specs):
            dep_minute = rng.choice((0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55))
            dep_hour = min(23, max(5, base_hour + rng.choice((0, 0, 1))))

            duration_jitter = rng.randint(-6, 9)
            layover_minutes = rng.randint(70, 125) if stops == 1 else 0
            duration_minutes = max(
                45, base_nonstop_minutes + duration_jitter + layover_minutes
            )

            dep_dt = dt.datetime(
                flight_date.year,
                flight_date.month,
                flight_date.day,
                dep_hour,
                dep_minute,
                tzinfo=origin_tz,
            )
            arr_dt = (dep_dt + dt.timedelta(minutes=duration_minutes)).astimezone(
                dest_tz
            )

            aircraft_choices = _AIRCRAFT_BY_AIRLINE[airline_code][haul_bucket]
            aircraft = rng.choice(aircraft_choices)

            price_usd = self._calculate_price_usd(
                distance_miles=distance_miles,
                airline_code=airline_code,
                stops=stops,
                dep_hour=dep_hour,
                rng=rng,
            )

            flight_number = _encode_flight_number(
                airline_code=airline_code,
                route_idx=route_idx,
                slot_idx=slot_idx,
                date_str=normalized_date,
            )

            term_orig = self._pick_terminal(orig, airline_code, rng)
            term_dest = self._pick_terminal(dest, airline_code, rng)

            flight = Flight(
                flight_number=flight_number,
                airline_code=airline_code,
                airline_name=US_AIRLINES[airline_code],
                origin_iata=orig,
                destination_iata=dest,
                departure_time=dep_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                arrival_time=arr_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                duration_minutes=duration_minutes,
                stops=stops,
                aircraft=aircraft,
                price_usd=price_usd,
                terminal_origin=term_orig,
                terminal_destination=term_dest,
                status="On Time" if rng.random() < 0.85 else "Scheduled",
            )
            flights.append(flight)
            self._flight_index[(flight.flight_number, normalized_date)] = flight

        flights.sort(key=lambda f: (f.departure_time, f.price_usd))
        self._route_cache[cache_key] = flights
        return flights

    @staticmethod
    def _estimate_nonstop_minutes(
        origin: Airport, destination: Airport, distance_miles: float
    ) -> int:
        cruise_mph = 415.0 if distance_miles < 400 else 495.0
        air_minutes = (distance_miles / cruise_mph) * 60.0
        taxi_and_climb = 36.0

        # Subtle prevailing-wind adjustment across US longitudes (west -> east faster)
        lon_delta = destination.lon - origin.lon
        wind_adjustment = -lon_delta * 0.30  # ~ -15 min SFO->JFK, +15 min JFK->SFO
        wind_adjustment = max(-20.0, min(22.0, wind_adjustment))

        return max(45, round(air_minutes + taxi_and_climb + wind_adjustment))

    @staticmethod
    def _calculate_price_usd(
        *,
        distance_miles: float,
        airline_code: str,
        stops: int,
        dep_hour: int,
        rng: random.Random,
    ) -> float:
        base = 79.0 + distance_miles * 0.115
        carrier_factor = {
            "UA": 1.06,
            "DL": 1.08,
            "AA": 1.04,
            "AS": 1.01,
            "B6": 0.98,
            "WN": 0.95,
            "NK": 0.72,
            "F9": 0.74,
        }.get(airline_code, 1.0)

        stop_factor = 0.86 if stops > 0 else 1.0
        peak_factor = 1.08 if dep_hour in (7, 8, 9, 17, 18) else 0.97
        noise = rng.uniform(-18.0, 26.0)
        raw_price = max(59.0, base * carrier_factor * stop_factor * peak_factor + noise)
        return round(raw_price, 2)

    @staticmethod
    def _pick_terminal(
        airport_iata: str, airline_code: str, rng: random.Random
    ) -> str:
        hub_terminal = _HUB_TERMINALS.get((airport_iata, airline_code))
        if hub_terminal:
            return hub_terminal
        idx = _deterministic_seed(airport_iata, airline_code) % len(_DEFAULT_TERMINALS)
        _ = rng  # keep rng sequence untouched
        return _DEFAULT_TERMINALS[idx]
