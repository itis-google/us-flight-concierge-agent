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

"""Flight data models, US airport/airline catalogs, providers, and service layer."""

from app.data.airports import (
    US_AIRLINES,
    US_AIRPORTS,
    get_airport,
    haversine_miles,
    normalize_airline,
    resolve_airport,
)
from app.data.models import (
    Airport,
    AirportResolutionResult,
    Flight,
    FlightSearchResult,
)

__all__ = [
    "US_AIRLINES",
    "US_AIRPORTS",
    "Airport",
    "AirportResolutionResult",
    "Flight",
    "FlightSearchResult",
    "get_airport",
    "haversine_miles",
    "normalize_airline",
    "resolve_airport",
]
