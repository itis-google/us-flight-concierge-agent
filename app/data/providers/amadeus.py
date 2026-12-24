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

"""Live flight provider backed by the Amadeus Self-Service Test API."""

from __future__ import annotations

import re
import time
from typing import Any

import httpx

from app.data.airports import US_AIRLINES, normalize_airline
from app.data.models import Flight
from app.data.providers.base import FlightDataProvider

AMADEUS_TEST_BASE_URL = "https://test.api.amadeus.com"

_AIRCRAFT_CODE_NAMES: dict[str, str] = {
    "223": "Airbus A220-300",
    "319": "Airbus A319",
    "320": "Airbus A320",
    "321": "Airbus A321",
    "32N": "Airbus A320neo",
    "32Q": "Airbus A321neo",
    "737": "Boeing 737",
    "738": "Boeing 737-800",
    "739": "Boeing 737-900ER",
    "73G": "Boeing 737-700",
    "7M8": "Boeing 737 MAX 8",
    "7M9": "Boeing 737 MAX 9",
    "752": "Boeing 757-200",
    "763": "Boeing 767-300ER",
    "772": "Boeing 777-200",
    "788": "Boeing 787-8 Dreamliner",
    "789": "Boeing 787-9 Dreamliner",
    "E75": "Embraer E175",
}

_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?)?$"
)


class LiveFlightApiError(Exception):
    """Raised when Amadeus authentication, transport, or HTTP calls fail."""


def _parse_iso_duration_minutes(raw_duration: str | None) -> int:
    """Convert an ISO-8601 duration such as 'PT5H45M' into integer minutes."""
    if not raw_duration:
        return 60
    match = _ISO_DURATION_RE.fullmatch(raw_duration.strip().upper())
    if not match:
        return 60
    days = int(match.group("days") or 0)
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    return max(1, days * 1440 + hours * 60 + minutes)


def _format_terminal(raw_terminal: Any) -> str:
    if not raw_terminal:
        return "TBD"
    text = str(raw_terminal).strip()
    if not text:
        return "TBD"
    if text.lower().startswith(("terminal", "concourse")):
        return text
    return f"Terminal {text}"


class AmadeusFlightProvider(FlightDataProvider):
    """Queries Amadeus Self-Service REST endpoints with cached OAuth2 tokens."""

    def __init__(
        self,
        client_id: str | None,
        client_secret: str | None,
        timeout_seconds: float = 8.0,
        base_url: str = AMADEUS_TEST_BASE_URL,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._client_id = (client_id or "").strip() or None
        self._client_secret = (client_secret or "").strip() or None
        self._timeout_seconds = timeout_seconds
        self._base_url = base_url.rstrip("/")
        self._external_client = http_client

        self._access_token: str | None = None
        self._token_expires_at: float = 0.0
        self._flight_cache: dict[tuple[str, str], Flight] = {}

    def _client_context(self) -> httpx.Client:
        if self._external_client is not None:
            return self._external_client
        return httpx.Client(
            base_url=self._base_url,
            timeout=httpx.Timeout(self._timeout_seconds),
        )

    def _get_access_token(self, client: httpx.Client) -> str:
        now = time.monotonic()
        if self._access_token and now < self._token_expires_at:
            return self._access_token

        if not self._client_id or not self._client_secret:
            raise LiveFlightApiError(
                "Amadeus OAuth2 credentials (AMADEUS_CLIENT_ID / AMADEUS_CLIENT_SECRET) are missing."
            )

        token_url = f"{self._base_url}/v1/security/oauth2/token"
        try:
            response = client.post(
                token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        except httpx.HTTPError as exc:
            raise LiveFlightApiError(
                f"Network error requesting Amadeus OAuth2 token: {exc}"
            ) from exc

        if response.status_code != 200:
            raise LiveFlightApiError(
                f"Amadeus OAuth2 authentication failed with HTTP {response.status_code}: "
                f"{response.text[:200]}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise LiveFlightApiError(
                "Amadeus OAuth2 token endpoint returned invalid JSON."
            ) from exc

        token = payload.get("access_token")
        if not token or not isinstance(token, str):
            raise LiveFlightApiError(
                "Amadeus OAuth2 response did not contain an access_token."
            )

        expires_in = float(payload.get("expires_in", 1799))
        self._access_token = token
        self._token_expires_at = time.monotonic() + max(30.0, expires_in - 30.0)
        return token

    def search_flights(
        self,
        origin_iata: str,
        destination_iata: str,
        date: str,
        airline_code: str | None = None,
    ) -> list[Flight]:
        params: dict[str, str | int] = {
            "originLocationCode": origin_iata.strip().upper(),
            "destinationLocationCode": destination_iata.strip().upper(),
            "departureDate": date.strip(),
            "adults": 1,
            "currencyCode": "USD",
            "max": 20,
        }
        if airline_code and airline_code.strip():
            normalized = normalize_airline(airline_code)
            resolved_code = (
                normalized[0]
                if normalized is not None
                else airline_code.strip().upper()
            )
            params["includedAirlineCodes"] = resolved_code

        url = f"{self._base_url}/v2/shopping/flight-offers"

        if self._external_client is not None:
            payload = self._execute_get(self._external_client, url, params)
        else:
            with self._client_context() as client:
                payload = self._execute_get(client, url, params)

        flights = self._map_flight_offers(payload, date.strip())
        return flights

    def get_flight_details(
        self,
        flight_number: str,
        date: str,
    ) -> Flight | None:
        compact = re.sub(r"\s+", "", (flight_number or "").strip().upper())
        clean_date = date.strip()
        if not compact:
            return None

        cached = self._flight_cache.get((compact, clean_date))
        if cached is not None:
            return cached

        match = re.fullmatch(r"([A-Z0-9]{2})(\d{1,4})", compact)
        if not match:
            return None
        carrier_code, number = match.group(1), match.group(2)

        url = f"{self._base_url}/v2/schedule/flights"
        params = {
            "carrierCode": carrier_code,
            "flightNumber": number,
            "scheduledDepartureDate": clean_date,
        }

        if self._external_client is not None:
            payload = self._execute_get(self._external_client, url, params)
        else:
            with self._client_context() as client:
                payload = self._execute_get(client, url, params)

        return self._map_schedule_flight(payload, carrier_code, number, clean_date)

    def _execute_get(
        self, client: httpx.Client, url: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        token = self._get_access_token(client)
        try:
            response = client.get(
                url,
                params=params,
                headers={"Authorization": f"Bearer {token}"},
            )
        except httpx.HTTPError as exc:
            raise LiveFlightApiError(
                f"Amadeus API request failed ({url}): {exc}"
            ) from exc

        if response.status_code == 401:
            self._access_token = None
            self._token_expires_at = 0.0
            raise LiveFlightApiError(
                "Amadeus API returned HTTP 401 Unauthorized."
            )

        if response.status_code < 200 or response.status_code >= 300:
            raise LiveFlightApiError(
                f"Amadeus API returned HTTP {response.status_code}: {response.text[:250]}"
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise LiveFlightApiError(
                "Amadeus API returned malformed JSON."
            ) from exc

        if not isinstance(data, dict):
            raise LiveFlightApiError("Amadeus API returned unexpected JSON root type.")
        return data

    def _map_flight_offers(
        self, payload: dict[str, Any], search_date: str
    ) -> list[Flight]:
        offers = payload.get("data") or []
        dictionaries = payload.get("dictionaries") or {}
        carrier_dict: dict[str, str] = dictionaries.get("carriers") or {}
        aircraft_dict: dict[str, str] = dictionaries.get("aircraft") or {}

        results: list[Flight] = []
        seen_keys: set[tuple[str, str, float]] = set()

        for offer in offers:
            itineraries = offer.get("itineraries") or []
            if not itineraries:
                continue
            first_itin = itineraries[0]
            segments = first_itin.get("segments") or []
            if not segments:
                continue

            first_seg = segments[0]
            last_seg = segments[-1]

            carrier_code = (
                first_seg.get("carrierCode")
                or (offer.get("validatingAirlineCodes") or ["XX"])[0]
            ).upper()
            seg_number = str(first_seg.get("number") or "").strip()
            flight_number = f"{carrier_code}{seg_number}"

            airline_name = US_AIRLINES.get(carrier_code)
            if not airline_name:
                raw_carrier = carrier_dict.get(carrier_code)
                airline_name = raw_carrier.title() if raw_carrier else carrier_code

            dep_info = first_seg.get("departure") or {}
            arr_info = last_seg.get("arrival") or {}

            origin_iata = str(dep_info.get("iataCode") or "").upper()
            destination_iata = str(arr_info.get("iataCode") or "").upper()
            departure_time = str(dep_info.get("at") or "")
            arrival_time = str(arr_info.get("at") or "")
            if not (origin_iata and destination_iata and departure_time and arrival_time):
                continue

            duration_minutes = _parse_iso_duration_minutes(first_itin.get("duration"))
            if not first_itin.get("duration"):
                duration_minutes = sum(
                    _parse_iso_duration_minutes(seg.get("duration")) for seg in segments
                )

            stops = max(0, len(segments) - 1) + sum(
                int(seg.get("numberOfStops") or 0) for seg in segments
            )

            aircraft_code = str(
                (first_seg.get("aircraft") or {}).get("code") or ""
            ).upper()
            aircraft_name = _AIRCRAFT_CODE_NAMES.get(aircraft_code)
            if not aircraft_name:
                dict_aircraft = aircraft_dict.get(aircraft_code)
                aircraft_name = (
                    dict_aircraft.title() if dict_aircraft else "Commercial Jet"
                )

            price_obj = offer.get("price") or {}
            raw_price = price_obj.get("grandTotal") or price_obj.get("total") or "0"
            try:
                price_usd = round(float(raw_price), 2)
            except (TypeError, ValueError):
                price_usd = 0.0

            dedupe_key = (flight_number, departure_time, price_usd)
            if dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)

            flight = Flight(
                flight_number=flight_number,
                airline_code=carrier_code,
                airline_name=airline_name,
                origin_iata=origin_iata,
                destination_iata=destination_iata,
                departure_time=departure_time,
                arrival_time=arrival_time,
                duration_minutes=duration_minutes,
                stops=stops,
                aircraft=aircraft_name,
                price_usd=price_usd,
                terminal_origin=_format_terminal(dep_info.get("terminal")),
                terminal_destination=_format_terminal(arr_info.get("terminal")),
                status="Scheduled",
            )
            results.append(flight)
            self._flight_cache[(flight.flight_number.upper(), search_date)] = flight

        return results

    def _map_schedule_flight(
        self,
        payload: dict[str, Any],
        carrier_code: str,
        number: str,
        date_str: str,
    ) -> Flight | None:
        items = payload.get("data") or []
        if not items:
            return None

        entry = items[0]
        points = entry.get("flightPoints") or []
        if len(points) < 2:
            return None

        dep_point = points[0]
        arr_point = points[-1]
        origin_iata = str(dep_point.get("iataCode") or "").upper()
        destination_iata = str(arr_point.get("iataCode") or "").upper()

        dep_timings = (dep_point.get("departure") or {}).get("timings") or []
        arr_timings = (arr_point.get("arrival") or {}).get("timings") or []
        departure_time = str(dep_timings[0].get("value")) if dep_timings else f"{date_str}T08:00:00"
        arrival_time = str(arr_timings[0].get("value")) if arr_timings else f"{date_str}T11:00:00"

        legs = entry.get("legs") or []
        duration_raw = legs[0].get("scheduledLegDuration") if legs else None
        duration_minutes = _parse_iso_duration_minutes(duration_raw)
        aircraft_code = str(
            ((legs[0].get("aircraftEquipment") or {}).get("aircraftType") if legs else "")
            or ""
        ).upper()
        aircraft = _AIRCRAFT_CODE_NAMES.get(aircraft_code, "Commercial Jet")

        flight_number = f"{carrier_code}{number}"
        flight = Flight(
            flight_number=flight_number,
            airline_code=carrier_code,
            airline_name=US_AIRLINES.get(carrier_code, carrier_code),
            origin_iata=origin_iata,
            destination_iata=destination_iata,
            departure_time=departure_time,
            arrival_time=arrival_time,
            duration_minutes=duration_minutes,
            stops=max(0, len(points) - 2),
            aircraft=aircraft,
            price_usd=0.0,
            terminal_origin="TBD",
            terminal_destination="TBD",
            status="Scheduled",
        )
        self._flight_cache[(flight_number.upper(), date_str)] = flight
        return flight
