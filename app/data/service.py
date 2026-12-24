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

"""FlightService orchestrating live Amadeus queries with synthetic fallback."""

from __future__ import annotations

from app.config import AppConfig, get_config
from app.data.airports import normalize_airline
from app.data.models import Flight, FlightSearchResult
from app.data.providers.amadeus import AmadeusFlightProvider, LiveFlightApiError
from app.data.providers.base import FlightDataProvider
from app.data.providers.synthetic import SyntheticFlightProvider
from app.observability import get_logger, get_tracer

logger = get_logger(__name__)


class FlightService:
    """High-level facade for domestic flight search and flight details lookup."""

    def __init__(
        self,
        config: AppConfig | None = None,
        *,
        amadeus_provider: FlightDataProvider | None = None,
        synthetic_provider: FlightDataProvider | None = None,
    ) -> None:
        self.config = config if config is not None else get_config()
        self._amadeus_injected = amadeus_provider is not None
        self.synthetic_provider: FlightDataProvider = (
            synthetic_provider
            if synthetic_provider is not None
            else SyntheticFlightProvider()
        )
        self.amadeus_provider: FlightDataProvider = (
            amadeus_provider
            if amadeus_provider is not None
            else AmadeusFlightProvider(
                client_id=self.config.AMADEUS_CLIENT_ID,
                client_secret=self.config.AMADEUS_CLIENT_SECRET,
                timeout_seconds=self.config.AMADEUS_TIMEOUT_SECONDS,
            )
        )

    @property
    def _can_use_amadeus(self) -> bool:
        return self._amadeus_injected or self.config.has_amadeus_credentials

    @staticmethod
    def _resolve_airline_code(
        airline_code: str | None, airline: str | None
    ) -> str | None:
        raw = airline_code if airline_code is not None else airline
        if raw is None or not raw.strip():
            return None
        normalized = normalize_airline(raw)
        if normalized is not None:
            return normalized[0]
        return raw.strip().upper()

    def search_flights(
        self,
        origin_iata: str,
        destination_iata: str,
        date: str,
        airline_code: str | None = None,
        *,
        airline: str | None = None,
    ) -> FlightSearchResult:
        """Search domestic flights using configured provider and fallback strategy."""
        orig = origin_iata.strip().upper()
        dest = destination_iata.strip().upper()
        clean_date = date.strip()
        resolved_airline = self._resolve_airline_code(airline_code, airline)
        mode = self.config.FLIGHT_API_PROVIDER

        tracer = get_tracer()
        with tracer.start_as_current_span("flight_service.search_flights") as span:
            span.set_attribute("flight.origin", orig)
            span.set_attribute("flight.destination", dest)
            span.set_attribute("flight.date", clean_date)
            span.set_attribute("flight.airline_filter", resolved_airline or "ALL")

            result = self._execute_search(
                orig=orig,
                dest=dest,
                clean_date=clean_date,
                resolved_airline=resolved_airline,
                mode=mode,
            )

            span.set_attribute("flight.data_source", result.data_source)
            span.set_attribute(
                "flight.fallback_triggered",
                result.data_source == "synthetic_fallback",
            )
            span.set_attribute("flight.result_count", len(result.flights))
            return result

    def _execute_search(
        self,
        *,
        orig: str,
        dest: str,
        clean_date: str,
        resolved_airline: str | None,
        mode: str,
    ) -> FlightSearchResult:
        if mode == "synthetic" or (mode == "auto" and not self._can_use_amadeus):
            flights = self.synthetic_provider.search_flights(
                origin_iata=orig,
                destination_iata=dest,
                date=clean_date,
                airline_code=resolved_airline,
            )
            return FlightSearchResult(
                origin_iata=orig,
                destination_iata=dest,
                date=clean_date,
                airline_filter=resolved_airline,
                flights=flights,
                data_source="synthetic",
                fallback_reason=None,
            )

        if mode == "amadeus":
            if not self._can_use_amadeus:
                raise LiveFlightApiError(
                    "FLIGHT_API_PROVIDER is 'amadeus', but Amadeus credentials are not configured."
                )
            flights = self.amadeus_provider.search_flights(
                origin_iata=orig,
                destination_iata=dest,
                date=clean_date,
                airline_code=resolved_airline,
            )
            return FlightSearchResult(
                origin_iata=orig,
                destination_iata=dest,
                date=clean_date,
                airline_filter=resolved_airline,
                flights=flights,
                data_source="amadeus_live",
                fallback_reason=None,
            )

        # mode == "auto" with Amadeus available: try live first, fall back cleanly on LiveFlightApiError
        try:
            flights = self.amadeus_provider.search_flights(
                origin_iata=orig,
                destination_iata=dest,
                date=clean_date,
                airline_code=resolved_airline,
            )
            return FlightSearchResult(
                origin_iata=orig,
                destination_iata=dest,
                date=clean_date,
                airline_filter=resolved_airline,
                flights=flights,
                data_source="amadeus_live",
                fallback_reason=None,
            )
        except LiveFlightApiError as exc:
            reason = str(exc)
            logger.warning(
                "Live Amadeus flight search failed; falling back to synthetic provider: %s",
                reason,
                extra={
                    "event": "flight_api_fallback",
                    "origin_iata": orig,
                    "destination_iata": dest,
                    "date": clean_date,
                    "airline_filter": resolved_airline,
                    "fallback_reason": reason,
                },
            )
            flights = self.synthetic_provider.search_flights(
                origin_iata=orig,
                destination_iata=dest,
                date=clean_date,
                airline_code=resolved_airline,
            )
            return FlightSearchResult(
                origin_iata=orig,
                destination_iata=dest,
                date=clean_date,
                airline_filter=resolved_airline,
                flights=flights,
                data_source="synthetic_fallback",
                fallback_reason=reason,
            )

    def get_flight_details(
        self,
        flight_number: str,
        date: str,
    ) -> Flight | None:
        """Look up details for a specific flight number on a given date."""
        clean_fn = flight_number.strip().upper()
        clean_date = date.strip()
        mode = self.config.FLIGHT_API_PROVIDER
        airline_prefix = clean_fn[:2] if len(clean_fn) >= 2 else ""

        tracer = get_tracer()
        with tracer.start_as_current_span("flight_service.get_flight_details") as span:
            span.set_attribute("flight.flight_number", clean_fn)
            span.set_attribute("flight.date", clean_date)
            span.set_attribute("flight.airline_filter", airline_prefix or "ALL")

            flight, data_source, fallback_triggered = self._execute_get_flight_details(
                clean_fn=clean_fn,
                clean_date=clean_date,
                mode=mode,
            )

            span.set_attribute(
                "flight.origin", flight.origin_iata if flight is not None else ""
            )
            span.set_attribute(
                "flight.destination",
                flight.destination_iata if flight is not None else "",
            )
            span.set_attribute("flight.data_source", data_source)
            span.set_attribute("flight.fallback_triggered", fallback_triggered)
            span.set_attribute("flight.result_count", 1 if flight is not None else 0)
            return flight

    def _execute_get_flight_details(
        self,
        *,
        clean_fn: str,
        clean_date: str,
        mode: str,
    ) -> tuple[Flight | None, str, bool]:
        if mode == "synthetic" or (mode == "auto" and not self._can_use_amadeus):
            return (
                self.synthetic_provider.get_flight_details(clean_fn, clean_date),
                "synthetic",
                False,
            )

        if mode == "amadeus":
            if not self._can_use_amadeus:
                raise LiveFlightApiError(
                    "FLIGHT_API_PROVIDER is 'amadeus', but Amadeus credentials are not configured."
                )
            return (
                self.amadeus_provider.get_flight_details(clean_fn, clean_date),
                "amadeus_live",
                False,
            )

        # mode == "auto" with Amadeus available
        try:
            live_flight = self.amadeus_provider.get_flight_details(clean_fn, clean_date)
            if live_flight is not None:
                return (live_flight, "amadeus_live", False)
            return (
                self.synthetic_provider.get_flight_details(clean_fn, clean_date),
                "synthetic",
                False,
            )
        except LiveFlightApiError as exc:
            logger.warning(
                "Live Amadeus flight details lookup failed; falling back to synthetic provider: %s",
                exc,
                extra={
                    "event": "flight_details_fallback",
                    "flight_number": clean_fn,
                    "date": clean_date,
                    "fallback_reason": str(exc),
                },
            )
            return (
                self.synthetic_provider.get_flight_details(clean_fn, clean_date),
                "synthetic_fallback",
                True,
            )
