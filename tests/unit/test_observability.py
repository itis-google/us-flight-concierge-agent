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

"""Unit tests for JsonLogFormatter and OpenTelemetry tracing in FlightService."""

from __future__ import annotations

import json
import logging
from unittest.mock import MagicMock

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.config import AppConfig
from app.data.providers.amadeus import LiveFlightApiError
from app.data.service import FlightService
from app.observability import JsonLogFormatter, get_tracer


@pytest.fixture()
def span_exporter() -> InMemorySpanExporter:
    """Attach an InMemorySpanExporter to the active SDK TracerProvider."""
    exporter = InMemorySpanExporter()
    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        provider = TracerProvider()
        trace.set_tracer_provider(provider)
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    exporter.clear()
    return exporter


def test_json_log_formatter_includes_trace_and_span_ids_and_extras(
    span_exporter: InMemorySpanExporter,
) -> None:
    _ = span_exporter
    formatter = JsonLogFormatter()
    tracer = get_tracer("test_logger_tracer")

    with tracer.start_as_current_span("unit_test.span") as span:
        ctx = span.get_span_context()
        expected_trace_id = f"{ctx.trace_id:032x}"
        expected_span_id = f"{ctx.span_id:016x}"

        record = logging.LogRecord(
            name="app.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=42,
            msg="Searching flights from %s to %s",
            args=("SFO", "EWR"),
            exc_info=None,
        )
        record.event = "custom_search_event"
        record.route = "SFO-EWR"

        formatted = formatter.format(record)

    payload = json.loads(formatted)
    assert payload["level"] == "INFO"
    assert payload["logger"] == "app.test"
    assert payload["message"] == "Searching flights from SFO to EWR"
    assert payload["trace_id"] == expected_trace_id
    assert payload["span_id"] == expected_span_id
    assert len(payload["trace_id"]) == 32
    assert len(payload["span_id"]) == 16
    assert payload["event"] == "custom_search_event"
    assert payload["route"] == "SFO-EWR"
    assert payload["timestamp"].endswith("Z")


def test_json_log_formatter_without_active_span_sets_null_ids() -> None:
    formatter = JsonLogFormatter()
    record = logging.LogRecord(
        name="app.test",
        level=logging.WARNING,
        pathname=__file__,
        lineno=10,
        msg="Standalone warning",
        args=(),
        exc_info=None,
    )
    payload = json.loads(formatter.format(record))
    assert payload["message"] == "Standalone warning"
    assert "trace_id" in payload
    assert "span_id" in payload
    assert payload["trace_id"] is None
    assert payload["span_id"] is None


def test_flight_service_search_and_details_emit_otel_spans(
    span_exporter: InMemorySpanExporter,
) -> None:
    service = FlightService(config=AppConfig(FLIGHT_API_PROVIDER="synthetic"))

    result = service.search_flights(
        origin_iata="SFO",
        destination_iata="EWR",
        date="2027-02-15",
        airline="United",
    )
    assert len(result.flights) >= 2

    target_fn = result.flights[0].flight_number
    detail = service.get_flight_details(target_fn, "2027-02-15")
    assert detail is not None

    spans = span_exporter.get_finished_spans()
    by_name = {s.name: s for s in spans}

    assert "flight_service.search_flights" in by_name
    search_attrs = dict(by_name["flight_service.search_flights"].attributes or {})
    assert search_attrs["flight.origin"] == "SFO"
    assert search_attrs["flight.destination"] == "EWR"
    assert search_attrs["flight.date"] == "2027-02-15"
    assert search_attrs["flight.airline_filter"] == "UA"
    assert search_attrs["flight.data_source"] == "synthetic"
    assert search_attrs["flight.fallback_triggered"] is False
    assert search_attrs["flight.result_count"] == len(result.flights)

    assert "flight_service.get_flight_details" in by_name
    detail_attrs = dict(by_name["flight_service.get_flight_details"].attributes or {})
    assert detail_attrs["flight.origin"] == "SFO"
    assert detail_attrs["flight.destination"] == "EWR"
    assert detail_attrs["flight.date"] == "2027-02-15"
    assert detail_attrs["flight.data_source"] == "synthetic"
    assert detail_attrs["flight.fallback_triggered"] is False
    assert detail_attrs["flight.result_count"] == 1


def test_flight_service_fallback_sets_fallback_triggered_span_attribute(
    span_exporter: InMemorySpanExporter,
) -> None:
    cfg = AppConfig(
        FLIGHT_API_PROVIDER="auto",
        AMADEUS_CLIENT_ID="cid",
        AMADEUS_CLIENT_SECRET="csecret",
    )
    failing_amadeus = MagicMock()
    failing_amadeus.search_flights.side_effect = LiveFlightApiError("HTTP 503")

    service = FlightService(config=cfg, amadeus_provider=failing_amadeus)
    res = service.search_flights("DEN", "ORD", "2027-03-10")

    spans = [
        s
        for s in span_exporter.get_finished_spans()
        if s.name == "flight_service.search_flights"
    ]
    assert len(spans) == 1
    attrs = dict(spans[0].attributes or {})
    assert attrs["flight.origin"] == "DEN"
    assert attrs["flight.destination"] == "ORD"
    assert attrs["flight.data_source"] == "synthetic_fallback"
    assert attrs["flight.fallback_triggered"] is True
    assert attrs["flight.result_count"] == len(res.flights)
