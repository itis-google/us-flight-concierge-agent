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

"""Application configuration loaded via Pydantic Settings."""

from __future__ import annotations

from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_VALUES = frozenset(
    {
        "",
        "your_amadeus_client_id_here",
        "your_amadeus_client_secret_here",
        "your-amadeus-client-id",
        "your-amadeus-client-secret",
    }
)


class AppConfig(BaseSettings):
    """Environment-backed runtime settings for the US Flight Concierge Agent."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    GOOGLE_GENAI_USE_VERTEXAI: bool = False
    GEMINI_MODEL: str = "gemini-2.5-flash"
    FLIGHT_API_PROVIDER: Literal["auto", "amadeus", "synthetic"] = "auto"
    AMADEUS_CLIENT_ID: str | None = None
    AMADEUS_CLIENT_SECRET: str | None = None
    AMADEUS_TIMEOUT_SECONDS: float = 8.0

    @field_validator("AMADEUS_CLIENT_ID", "AMADEUS_CLIENT_SECRET", mode="before")
    @classmethod
    def _empty_or_placeholder_to_none(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.lower() in _PLACEHOLDER_VALUES:
                return None
            return stripped
        return value

    @property
    def has_amadeus_credentials(self) -> bool:
        """Return True when both Amadeus OAuth2 credentials are present."""
        return bool(self.AMADEUS_CLIENT_ID and self.AMADEUS_CLIENT_SECRET)


Settings = AppConfig


def get_config() -> AppConfig:
    """Instantiate a fresh configuration from current environment / .env."""
    return AppConfig()


config = AppConfig()
settings = config
