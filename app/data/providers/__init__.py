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

"""Flight data provider implementations (synthetic and live Amadeus)."""

from app.data.providers.amadeus import AmadeusFlightProvider, LiveFlightApiError
from app.data.providers.base import FlightDataProvider
from app.data.providers.synthetic import SyntheticFlightProvider

__all__ = [
    "AmadeusFlightProvider",
    "FlightDataProvider",
    "LiveFlightApiError",
    "SyntheticFlightProvider",
]
