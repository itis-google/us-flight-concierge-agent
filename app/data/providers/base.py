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

"""Abstract base interface for flight data providers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.data.models import Flight


class FlightDataProvider(ABC):
    """Contract implemented by live and synthetic domestic flight providers."""

    @abstractmethod
    def search_flights(
        self,
        origin_iata: str,
        destination_iata: str,
        date: str,
        airline_code: str | None = None,
    ) -> list[Flight]:
        """Search flights between two US airports on an ISO-8601 date (YYYY-MM-DD)."""

    @abstractmethod
    def get_flight_details(
        self,
        flight_number: str,
        date: str,
    ) -> Flight | None:
        """Retrieve details for a specific flight number (e.g. 'UA1428') on a date."""
