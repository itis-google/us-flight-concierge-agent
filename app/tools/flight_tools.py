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

"""ADK tools for searching US domestic flights and retrieving flight details."""

from __future__ import annotations

import datetime
import re
from typing import Any

from google.adk.tools import ToolContext

from app.data.airports import US_AIRLINES, get_airport, normalize_airline
from app.data.models import Flight
from app.data.providers.amadeus import LiveFlightApiError
from app.data.service import FlightService

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_VALID_SORT_FIELDS = frozenset({"departure_time", "price", "duration"})
_UNFILTERED_AIRLINE_TOKENS = frozenset({"any", "all", "none"})

_flight_service: FlightService | None = None


def get_flight_service() -> FlightService:
    """Return the shared FlightService instance (lazily initialized)."""
    global _flight_service
    if _flight_service is None:
        _flight_service = FlightService()
    return _flight_service


def _parse_strict_iso_date(raw_date: str) -> datetime.date | None:
    """Parse a strict YYYY-MM-DD date string, returning None if malformed."""
    cleaned = (raw_date or "").strip()
    if not _ISO_DATE_RE.fullmatch(cleaned):
        return None
    try:
        return datetime.date.fromisoformat(cleaned)
    except ValueError:
        return None


def _sort_flights(flights: list[Flight], sort_by: str) -> list[Flight]:
    """Return flights sorted by the requested criterion with deterministic tie-breakers."""
    if sort_by == "price":
        return sorted(
            flights,
            key=lambda f: (f.price_usd, f.duration_minutes, f.departure_time),
        )
    if sort_by == "duration":
        return sorted(
            flights,
            key=lambda f: (f.duration_minutes, f.price_usd, f.departure_time),
        )
    return sorted(
        flights,
        key=lambda f: (f.departure_time, f.price_usd, f.duration_minutes),
    )


def _supported_airlines_summary() -> str:
    return ", ".join(f"{code} ({name})" for code, name in US_AIRLINES.items())


def search_flights(
    origin_iata: str,
    destination_iata: str,
    departure_date: str,
    airline: str | None = None,
    non_stop_only: bool = False,
    sort_by: str = "departure_time",
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Search domestic US flights between two 3-letter IATA airport codes on a specific date.

    Supports filtering across all major US airlines or narrowing to a specific US
    carrier (such as United Airlines ``"UA"``), filtering for non-stop itineraries
    only, and sorting by departure time, fare in USD, or total flight duration.
    Before calling this tool with ambiguous city/metro names (e.g., "NYC" or
    "Chicago"), resolve them to exact 3-letter IATA codes with ``resolve_us_airport``.

    Args:
        origin_iata: 3-letter IATA code of the departure US airport (e.g., "SFO", "EWR").
        destination_iata: 3-letter IATA code of the arrival US airport (e.g., "JFK", "ORD").
        departure_date: Departure date in strict ``YYYY-MM-DD`` format (today or future).
        airline: Optional US airline code or name filter (e.g., "UA", "United",
            "Delta", "AA", "Southwest", "JetBlue", "Alaska", "Spirit", "Frontier").
            Omit or pass ``None`` to search across all US airlines.
        non_stop_only: When ``True``, exclude connecting flights and return only
            non-stop (0-stop) options. Defaults to ``False``.
        sort_by: Sort order for returned flights. Must be one of ``"departure_time"``,
            ``"price"``, or ``"duration"``. Defaults to ``"departure_time"``.

    Returns:
        A dictionary containing ``status`` (``"success"`` or ``"error"``), ``message``,
        and on success: ``origin_iata``, ``destination_iata``, ``departure_date``,
        ``airline_filter``, ``data_source``, ``fallback_reason``, ``total_count``,
        and ``flights`` (list of flight dicts).
    """
    orig = (origin_iata or "").strip().upper()
    dest = (destination_iata or "").strip().upper()

    if get_airport(orig) is None:
        return {
            "status": "error",
            "message": (
                f"Unsupported or unrecognized origin airport '{origin_iata}'. "
                "Please provide a valid 3-letter IATA code from our 30 supported major US "
                "airports (use resolve_us_airport first if given a city or metro name)."
            ),
        }

    if get_airport(dest) is None:
        return {
            "status": "error",
            "message": (
                f"Unsupported or unrecognized destination airport '{destination_iata}'. "
                "Please provide a valid 3-letter IATA code from our 30 supported major US "
                "airports (use resolve_us_airport first if given a city or metro name)."
            ),
        }

    if orig == dest:
        return {
            "status": "error",
            "message": (
                f"Origin and destination airports must be different (both were '{orig}')."
            ),
        }

    parsed_date = _parse_strict_iso_date(departure_date)
    if parsed_date is None:
        return {
            "status": "error",
            "message": (
                f"Invalid departure_date '{departure_date}'. "
                "Expected a valid calendar date in YYYY-MM-DD format."
            ),
        }

    today = datetime.date.today()
    if parsed_date < today:
        return {
            "status": "error",
            "message": (
                f"Departure date '{parsed_date.isoformat()}' is in the past "
                f"(today is {today.isoformat()}). Please choose today or a future date."
            ),
        }
    clean_date = parsed_date.isoformat()

    normalized_airline_code: str | None = None
    if airline is not None and airline.strip():
        if airline.strip().lower() not in _UNFILTERED_AIRLINE_TOKENS:
            normalized_pair = normalize_airline(airline)
            if normalized_pair is None:
                return {
                    "status": "error",
                    "message": (
                        f"Unsupported airline '{airline}'. Supported US airlines are: "
                        f"{_supported_airlines_summary()}."
                    ),
                }
            normalized_airline_code = normalized_pair[0]

    clean_sort = (sort_by or "").strip().lower() or "departure_time"
    if clean_sort not in _VALID_SORT_FIELDS:
        return {
            "status": "error",
            "message": (
                f"Invalid sort_by '{sort_by}'. Supported sort fields are: "
                "'departure_time', 'price', 'duration'."
            ),
        }

    service = get_flight_service()
    try:
        result = service.search_flights(
            origin_iata=orig,
            destination_iata=dest,
            date=clean_date,
            airline_code=normalized_airline_code,
        )
    except (LiveFlightApiError, ValueError) as exc:
        return {
            "status": "error",
            "message": f"Flight search failed: {exc}",
        }

    flights = list(result.flights)
    if non_stop_only:
        flights = [flight for flight in flights if flight.stops == 0]
    flights = _sort_flights(flights, clean_sort)

    if tool_context is not None:
        tool_context.state["last_search"] = {
            "origin_iata": orig,
            "destination_iata": dest,
            "departure_date": clean_date,
            "airline": normalized_airline_code,
            "non_stop_only": bool(non_stop_only),
            "sort_by": clean_sort,
        }

    flight_dicts = [flight.model_dump() for flight in flights]
    carrier_note = f" on {US_AIRLINES[normalized_airline_code]}" if normalized_airline_code else ""
    nonstop_note = " non-stop" if non_stop_only else ""
    message = (
        f"Found {len(flight_dicts)}{nonstop_note} flight(s) from {orig} to {dest} "
        f"on {clean_date}{carrier_note}."
    )

    return {
        "status": "success",
        "message": message,
        "origin_iata": orig,
        "destination_iata": dest,
        "departure_date": clean_date,
        "airline_filter": normalized_airline_code,
        "data_source": result.data_source,
        "fallback_reason": result.fallback_reason,
        "total_count": len(flight_dicts),
        "flights": flight_dicts,
    }


def get_flight_details(
    flight_number: str,
    departure_date: str,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Look up schedule, aircraft, terminal, and status details for a specific flight number.

    Args:
        flight_number: Carrier code + flight number (e.g., ``"UA1428"``, ``"DL2150"``).
        departure_date: Scheduled departure date in strict ``YYYY-MM-DD`` format.

    Returns:
        A dictionary with ``status="success"`` and ``flight`` metadata when found,
        ``status="not_found"`` when no matching flight exists on that date, or
        ``status="error"`` when inputs are malformed.
    """
    _ = tool_context
    clean_fn = re.sub(r"\s+", "", (flight_number or "").strip().upper())
    if not clean_fn:
        return {
            "status": "error",
            "message": "Please provide a non-empty flight_number (e.g., 'UA1428').",
        }

    parsed_date = _parse_strict_iso_date(departure_date)
    if parsed_date is None:
        return {
            "status": "error",
            "message": (
                f"Invalid departure_date '{departure_date}'. "
                "Expected a valid calendar date in YYYY-MM-DD format."
            ),
        }
    clean_date = parsed_date.isoformat()

    service = get_flight_service()
    try:
        flight = service.get_flight_details(clean_fn, clean_date)
    except (LiveFlightApiError, ValueError) as exc:
        return {
            "status": "error",
            "message": f"Flight details lookup failed: {exc}",
        }

    if flight is None:
        return {
            "status": "not_found",
            "message": f"No flight '{clean_fn}' was found for departure date {clean_date}.",
        }

    return {
        "status": "success",
        "message": (
            f"Retrieved details for {flight.airline_name} flight {flight.flight_number} "
            f"({flight.origin_iata} -> {flight.destination_iata}) on {clean_date}."
        ),
        "flight": flight.model_dump(),
    }


def set_trip_plan(
    origin_iata: str,
    destination_iata: str,
    departure_date: str,
    return_date: str,
    airline: str | None = None,
    non_stop_only: bool = False,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Validate and store a round-trip US domestic flight plan in session state.

    Always call this tool BEFORE delegating to ``round_trip_workflow`` so that
    ``outbound_search_agent`` and ``return_search_agent`` can read the validated
    outbound and return parameters from ``session.state["trip_plan"]``.

    Args:
        origin_iata: 3-letter IATA code of the origin US airport (e.g., ``"SFO"``).
        destination_iata: 3-letter IATA code of the destination US airport (e.g., ``"JFK"``).
        departure_date: Outbound departure date in strict ``YYYY-MM-DD`` format
            (today or future).
        return_date: Return departure date in strict ``YYYY-MM-DD`` format
            (must be on or after ``departure_date``).
        airline: Optional US airline code or name filter (e.g., ``"UA"``, ``"United"``).
            Omit or pass ``None`` to include all supported US airlines.
        non_stop_only: When ``True``, restrict both legs to non-stop flights only.
            Defaults to ``False``.

    Returns:
        A dictionary containing ``status`` (``"success"`` or ``"error"``),
        ``message``, and on success ``trip_plan`` with normalized fields.
    """
    orig = (origin_iata or "").strip().upper()
    dest = (destination_iata or "").strip().upper()

    if get_airport(orig) is None:
        return {
            "status": "error",
            "message": (
                f"Unsupported or unrecognized origin airport '{origin_iata}'. "
                "Please provide a valid 3-letter IATA code from our 30 supported major US "
                "airports (use resolve_us_airport first if given a city or metro name)."
            ),
        }

    if get_airport(dest) is None:
        return {
            "status": "error",
            "message": (
                f"Unsupported or unrecognized destination airport '{destination_iata}'. "
                "Please provide a valid 3-letter IATA code from our 30 supported major US "
                "airports (use resolve_us_airport first if given a city or metro name)."
            ),
        }

    if orig == dest:
        return {
            "status": "error",
            "message": (
                f"Origin and destination airports must be different (both were '{orig}')."
            ),
        }

    parsed_dep = _parse_strict_iso_date(departure_date)
    if parsed_dep is None:
        return {
            "status": "error",
            "message": (
                f"Invalid departure_date '{departure_date}'. "
                "Expected a valid calendar date in YYYY-MM-DD format."
            ),
        }

    parsed_ret = _parse_strict_iso_date(return_date)
    if parsed_ret is None:
        return {
            "status": "error",
            "message": (
                f"Invalid return_date '{return_date}'. "
                "Expected a valid calendar date in YYYY-MM-DD format."
            ),
        }

    today = datetime.date.today()
    if parsed_dep < today:
        return {
            "status": "error",
            "message": (
                f"Departure date '{parsed_dep.isoformat()}' is in the past "
                f"(today is {today.isoformat()}). Please choose today or a future date."
            ),
        }

    if parsed_ret < today:
        return {
            "status": "error",
            "message": (
                f"Return date '{parsed_ret.isoformat()}' is in the past "
                f"(today is {today.isoformat()}). Please choose today or a future date."
            ),
        }

    if parsed_ret < parsed_dep:
        return {
            "status": "error",
            "message": (
                f"Return date '{parsed_ret.isoformat()}' cannot be earlier than "
                f"departure date '{parsed_dep.isoformat()}'."
            ),
        }

    normalized_airline_code: str | None = None
    if airline is not None and airline.strip():
        if airline.strip().lower() not in _UNFILTERED_AIRLINE_TOKENS:
            normalized_pair = normalize_airline(airline)
            if normalized_pair is None:
                return {
                    "status": "error",
                    "message": (
                        f"Unsupported airline '{airline}'. Supported US airlines are: "
                        f"{_supported_airlines_summary()}."
                    ),
                }
            normalized_airline_code = normalized_pair[0]

    trip_plan: dict[str, Any] = {
        "origin_iata": orig,
        "destination_iata": dest,
        "departure_date": parsed_dep.isoformat(),
        "return_date": parsed_ret.isoformat(),
        "airline": normalized_airline_code,
        "non_stop_only": bool(non_stop_only),
    }

    if tool_context is not None:
        tool_context.state["trip_plan"] = trip_plan

    return {
        "status": "success",
        "trip_plan": trip_plan,
        "message": (
            f"Saved round-trip plan: {orig} -> {dest} on {parsed_dep.isoformat()}, "
            f"returning {dest} -> {orig} on {parsed_ret.isoformat()}."
        ),
    }
