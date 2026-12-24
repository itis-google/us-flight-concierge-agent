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

"""Pydantic v2 domain models for US airports and domestic flight search."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Airport(BaseModel):
    """Metadata for a major US commercial airport."""

    model_config = ConfigDict(frozen=True)

    iata_code: str = Field(..., min_length=3, max_length=3, description="3-letter IATA airport code")
    name: str = Field(..., description="Official airport name")
    city: str = Field(..., description="Primary city served")
    state: str = Field(..., min_length=2, max_length=2, description="2-letter US state/territory code")
    metro_area: str | None = Field(default=None, description="Shared metropolitan area name, if any")
    timezone: str = Field(..., description="IANA timezone identifier")
    lat: float = Field(..., ge=-90.0, le=90.0, description="Latitude in decimal degrees")
    lon: float = Field(..., ge=-180.0, le=180.0, description="Longitude in decimal degrees")


class AirportResolutionResult(BaseModel):
    """Outcome of resolving a free-text user location or airport query."""

    status: Literal["resolved", "ambiguous", "not_found"]
    query: str
    matches: list[Airport] = Field(default_factory=list)
    message: str


class Flight(BaseModel):
    """Normalized flight itinerary option or flight status record."""

    flight_number: str
    airline_code: str
    airline_name: str
    origin_iata: str
    destination_iata: str
    departure_time: str
    arrival_time: str
    duration_minutes: int = Field(..., gt=0)
    stops: int = Field(..., ge=0)
    aircraft: str
    price_usd: float = Field(..., ge=0.0)
    terminal_origin: str
    terminal_destination: str
    status: str = "Scheduled"


class FlightSearchResult(BaseModel):
    """Envelope returned by FlightService with provenance metadata."""

    origin_iata: str
    destination_iata: str
    date: str
    airline_filter: str | None = None
    flights: list[Flight] = Field(default_factory=list)
    data_source: Literal["amadeus_live", "synthetic_fallback", "synthetic"]
    fallback_reason: str | None = None
