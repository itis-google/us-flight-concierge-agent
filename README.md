# US Flight Concierge Agent

> **Track:** Concierge Agents — Built with [Google Agent Development Kit (ADK)](https://google.github.io/adk-docs/), Gemini, OpenTelemetry, and Agent Starter Pack / `agents-cli`.

## Overview

### The Problem
Searching and comparing domestic US flights often forces travelers to juggle multiple tabs and repeat context across turns: resolving multi-airport metropolitan areas (such as New York's JFK/EWR/LGA, Chicago's ORD/MDW, Washington D.C.'s IAD/DCA/BWI, or the San Francisco Bay Area's SFO/OAK/SJC), filtering for preferred carriers like United Airlines or comparing across all major US airlines, and manually pairing outbound and return legs to estimate total round-trip fares.

### The Solution
**US Flight Concierge Agent** (`us-flight-concierge-agent`) is a multi-agent domestic US flight concierge covering **30 major US airports** and **8 major US airlines** (`UA`, `DL`, `AA`, `WN`, `B6`, `AS`, `NK`, `F9`). It resolves airport codes, cities, nicknames, and multi-airport metros; remembers user travel preferences across turns; delegates one-way searches to a dedicated specialist; executes outbound and return round-trip leg searches **in parallel** before synthesizing curated itinerary pairings; and pairs live **Amadeus Self-Service API** integration with automatic, zero-downtime fallback to a Haversine-realistic deterministic synthetic flight engine.

---

## Architecture Diagram

```mermaid
flowchart TD
    User["Traveler (ADK Web UI / FastAPI / A2A Client)"]
    Guardrails["Guardrail & OTel Callbacks (before_model / before_tool / after_tool)"]
    Root["Root Orchestrator (flight_concierge_orchestrator)"]

    subgraph CoreTools["Orchestrator ADK Tools"]
        ResolveTool["resolve_us_airport (30 US Airports & Metro Disambiguation)"]
        PrefTools["save_user_preferences / get_user_preferences"]
        TripPlanTool["set_trip_plan (Round-Trip Validator)"]
    end

    State[("Session State & Memory (user:preferences, last_search, trip_plan)")]

    OneWay["One-Way Specialist (one_way_search_agent)"]

    subgraph RoundTripSeq["Round-Trip SequentialAgent (round_trip_workflow)"]
        subgraph ParallelLegs["ParallelAgent (parallel_leg_search)"]
            Outbound["outbound_search_agent (output_key: outbound_flights_summary)"]
            Return["return_search_agent (output_key: return_flights_summary)"]
        end
        Advisor["itinerary_advisor_agent (Curated Round-Trip Pairings)"]
    end

    FlightTools["Flight Tools (search_flights / get_flight_details)"]
    Service["FlightService (Provider Facade & Auto-Fallback)"]
    Amadeus["AmadeusFlightProvider (Live OAuth2 REST API)"]
    Synthetic["SyntheticFlightProvider (Deterministic Haversine Engine)"]
    Observability["OpenTelemetry Tracing, JsonLogFormatter, ADK Eval & GitHub Actions CI/CD"]

    User --> Guardrails --> Root
    Root --> CoreTools
    CoreTools <--> State
    Root -->|"One-Way / Flight Status"| OneWay
    Root -->|"Validated Round-Trip"| RoundTripSeq
    Outbound --> Advisor
    Return --> Advisor
    OneWay --> FlightTools
    Outbound --> FlightTools
    Return --> FlightTools
    FlightTools <--> State
    FlightTools --> Service
    Service -->|"Primary (auto / amadeus)"| Amadeus
    Service -->|"Fallback or synthetic mode"| Synthetic
    Guardrails -.->|"Trace IDs, Spans & JSON Logs"| Observability
    Service -.->|"flight.* Span Attributes"| Observability
```

---

## Key Capabilities

### 1. Tool & Interface Design
- **Typed Pydantic v2 Domain Contracts (`app/data/models.py`)**: Strict validation for `Airport`, `AirportResolutionResult`, `Flight`, and `FlightSearchResult` with explicit data provenance (`amadeus_live`, `synthetic_fallback`, or `synthetic`).
- **6 Schema-Rich ADK Tools (`app/tools/`)**:
  - `resolve_us_airport`: Exact IATA lookup, city/nickname resolution, fuzzy matching (`difflib`), non-US rejection, and multi-airport metro disambiguation (`NYC`, `Chicago`, `Washington DC`, `Bay Area`, `South Florida`).
  - `search_flights`: Validates US airports, strict non-past `YYYY-MM-DD` dates, US carrier normalization (`UA`, `DL`, `AA`, `WN`, `B6`, `AS`, `NK`, `F9`), `non_stop_only` filtering, and `departure_time` / `price` / `duration` sorting.
  - `get_flight_details`: Retrieves aircraft, terminal, duration, and status by flight number and date across instances via reversible flight-number encoding and live schedule lookup.
  - `set_trip_plan`: Validates round-trip airports, dates (`return_date >= departure_date`), and carrier filters prior to workflow handoff.
  - `save_user_preferences` & `get_user_preferences`: Persist and retrieve traveler defaults cleanly.
- **Graceful Error Envelopes**: Every tool returns structured `{status, message, ...}` dictionaries instead of raising unhandled exceptions to the model.

### 2. Context & Memory
- **Persistent User Preferences (`user:preferences`)**: Stores `home_airport_iata`, `preferred_airline` (normalized 2-letter IATA code), and `prefer_non_stop` in ADK session state so travelers never need to repeat standing preferences.
- **Conversational Follow-Up State (`last_search` & `trip_plan`)**: Automatically records the most recent search parameters and validated round-trip plan in `ToolContext.state`, enabling natural follow-ups such as *"Show only non-stop United options"* or *"Sort those by lowest price"*.

### 3. Orchestration & Logic
- **Hierarchical Multi-Agent Routing (`app/agent.py`, `app/agents/`)**:
  - `flight_concierge_orchestrator` (`LlmAgent`): Handles intent understanding, relative-to-ISO date conversion, preference management, and metro disambiguation before delegating.
  - `one_way_search_agent` (`LlmAgent`): Executes one-way searches and flight-number lookups, formatting results in clean Markdown tables with preferred-airline callouts and data-source attribution.
  - `round_trip_workflow` (`SequentialAgent`): Runs `parallel_leg_search` (`ParallelAgent` executing `outbound_search_agent` and `return_search_agent` concurrently) followed by `itinerary_advisor_agent`, which synthesizes `{outbound_flights_summary}` and `{return_flights_summary}` into 2–3 recommended round-trip pairings (*Preferred Airline / Best Overall*, *Fastest Non-Stop*, *Best Value*) with combined round-trip fares.
- **Model & Tool Guardrails (`app/callbacks/guardrails.py`)**: `before_model_callback` screens incoming prompts for prompt-injection attempts and returns a polite refusal without invoking the LLM; `before_tool_callback` enforces runtime date and route sanity checks.

### 4. Observability & Tracing
- **OpenTelemetry Instrumentation (`app/observability.py`, `app/data/service.py`)**: Custom spans (`flight_service.search_flights`, `flight_service.get_flight_details`) and callback span annotations capture `flight.origin`, `flight.destination`, `flight.date`, `flight.airline_filter`, `flight.data_source`, `flight.fallback_triggered`, `flight.result_count`, and `flight.latency_ms`.
- **Trace-Correlated Structured Logging**: `JsonLogFormatter` emits single-line JSON logs enriched with active OpenTelemetry `trace_id` and `span_id` fields for Cloud Logging / Cloud Trace correlation, plus optional `OTEL_CONSOLE_EXPORT=true` local span inspection.
- **ADK Evaluation Suite (`tests/eval/`)**: 5-scenario `flight_concierge.evalset.json` and `test_config.json` covering one-way United search, all-airline search, NYC metro disambiguation, parallel round-trip workflow, and 2-turn preference memory.

### 5. Infrastructure & CI/CD
- **Containerized FastAPI + A2A Server (`Dockerfile`, `app/fast_api_app.py`)**: Non-root Python 3.12 container image built with `uv sync --frozen`, exposing both ADK REST/SSE endpoints and Agent2Agent (A2A) protocol routes (`/a2a/app`).
- **GitHub Actions CI/CD (`.github/workflows/`)**:
  - `ci.yml`: Runs on every push and PR to `main` with zero secrets required (`ruff check`, 87 unit + eval-schema tests in deterministic `synthetic` mode, and `docker build` verification).
  - `pr_checks.yaml`, `staging.yaml`, `deploy-to-prod.yaml` & Terraform (`deployment/terraform/`): Provision Cloud Run, Artifact Registry, Cloud Logging/Trace, BigQuery telemetry sinks, and Workload Identity Federation.

---

## Project Structure

```text
us-flight-concierge-agent/
├── app/
│   ├── agent.py                     # Root orchestrator LlmAgent & ADK App export
│   ├── config.py                    # Pydantic Settings (AppConfig / env validation)
│   ├── observability.py             # JsonLogFormatter & OpenTelemetry tracer setup
│   ├── fast_api_app.py              # FastAPI + ADK Web + A2A server entrypoint
│   ├── agents/
│   │   ├── search_agents.py         # one_way, outbound, and return LlmAgents
│   │   ├── advisor_agent.py         # Round-trip itinerary synthesis LlmAgent
│   │   └── workflows.py             # ParallelAgent + SequentialAgent round-trip flow
│   ├── callbacks/
│   │   └── guardrails.py            # Prompt-injection guardrails & OTel tool metrics
│   ├── data/
│   │   ├── airports.py              # 30 US airports, metro aliases, 8 US airlines
│   │   ├── models.py                # Pydantic v2 domain models
│   │   ├── service.py               # FlightService live-to-synthetic fallback facade
│   │   └── providers/
│   │       ├── base.py              # FlightDataProvider ABC
│   │       ├── amadeus.py           # Live Amadeus Self-Service OAuth2 provider
│   │       └── synthetic.py         # Deterministic Haversine synthetic provider
│   └── tools/
│       ├── airport_tools.py         # resolve_us_airport
│       ├── flight_tools.py          # search_flights, get_flight_details, set_trip_plan
│       └── preference_tools.py      # save_user_preferences, get_user_preferences
├── tests/
│   ├── unit/                        # Pytest unit tests (airports, service, tools, guardrails, OTel)
│   ├── eval/                        # ADK EvalSet, test_config.json, and CI schema validator
│   ├── integration/                 # End-to-end ADK Runner & FastAPI server tests
│   └── load_test/                   # Locust load test suite
├── deployment/terraform/            # Single-project and CI/CD Terraform modules
├── .github/workflows/               # GitHub Actions CI, staging, and production pipelines
├── Dockerfile                       # Production Cloud Run container definition
└── pyproject.toml                   # Project metadata, dependencies, and Ruff/Pytest config
```

---

## Quick Start

### 1. Local Setup
Ensure Python 3.11+ and [`uv`](https://docs.astral.sh/uv/) are installed:

```bash
uv sync --extra lint --extra eval
cp .env.example .env
```

Add your Gemini API key in `.env` (or configure Vertex AI Application Default Credentials):

```dotenv
GOOGLE_API_KEY=your_google_api_key_here
FLIGHT_API_PROVIDER=synthetic
```

### 2. Run the Interactive ADK Web UI
Launch the interactive browser playground to chat with the agent and inspect tool calls, state transitions, and sub-agent transfers:

```bash
uv run adk web
```

*(Alternatively, if using `agents-cli`, run `agents-cli playground`.)*

### 3. Run Unit Tests & Linting
All unit tests and evaluation schema checks run deterministically offline without API keys:

```bash
uv run ruff check app tests
uv run pytest tests/unit tests/eval/test_eval_schema.py
```

### 4. Run ADK Evaluations
With a valid `GOOGLE_API_KEY` (or Vertex AI ADC) configured, execute the 5-case ADK evaluation suite:

```bash
uv run adk eval app tests/eval/flight_concierge.evalset.json \
  --config_file_path tests/eval/test_config.json
```

### 5. Optional Live Amadeus API Mode & Console Tracing
By default (`FLIGHT_API_PROVIDER=auto` or `synthetic`), the agent works out of the box using `SyntheticFlightProvider`. To query live schedules and fares from the [Amadeus Self-Service Test API](https://developers.amadeus.com/):

```dotenv
FLIGHT_API_PROVIDER=auto
AMADEUS_CLIENT_ID=your_amadeus_client_id
AMADEUS_CLIENT_SECRET=your_amadeus_client_secret
OTEL_CONSOLE_EXPORT=true
```

When `FLIGHT_API_PROVIDER=auto`:
- If `AMADEUS_CLIENT_ID` and `AMADEUS_CLIENT_SECRET` are set, `FlightService` queries Amadeus OAuth2 + Flight Offers Search (`data_source="amadeus_live"`).
- If credentials are omitted, expired, rate-limited, or unreachable, `FlightService` logs a structured warning and **automatically falls back** to `SyntheticFlightProvider` (`data_source="synthetic_fallback"` or `"synthetic"`).

---

## Example Conversation Prompts

1. **One-Way United Airlines Search**
   > *"Show me United Airlines flights from SFO to EWR on 2027-02-15, sorted by price."*
2. **All-Airlines Search by City Name**
   > *"Find all non-stop flights from Denver to Chicago O'Hare on 2027-03-10."*
3. **Multi-Airport Metro Disambiguation**
   > *"I want to fly from New York to Los Angeles on 2027-02-20."*
   > *(Resolves "New York" as ambiguous across `JFK`, `EWR`, and `LGA` and asks which departure airport you prefer before searching.)*
4. **Parallel Round-Trip Search & Curated Pairings**
   > *"Find round-trip United flights from EWR to SFO departing 2027-04-10 and returning 2027-04-15."*
   > *(Validates `trip_plan`, runs outbound and return searches concurrently via `ParallelAgent`, and recommends Best Overall, Fastest Non-Stop, and Best Value pairings with combined fares.)*
5. **Saved Traveler Preferences & Multi-Turn Follow-Up**
   > **Turn 1:** *"My home airport is EWR and I prefer non-stop United Airlines flights."*
   > **Turn 2:** *"What flights are available to Miami on 2027-05-01?"*
   > **Turn 3:** *"What about details for the morning flight?"*

---

## Deployment

This project is scaffolded with **Agent Starter Pack / `agents-cli`** for production deployment on Google Cloud. Store any API secrets (`AMADEUS_CLIENT_ID`, `AMADEUS_CLIENT_SECRET`) in **Google Cloud Secret Manager**.

### Option A: Cloud Run (Containerized FastAPI + ADK Web + A2A)
Deploy directly with `agents-cli` or build and deploy the included `Dockerfile`:

```bash
gcloud config set project YOUR_GCP_PROJECT_ID

# Single-command deploy via agents-cli
agents-cli deploy

# Or provision full Terraform infrastructure (Cloud Run, Cloud Trace/Logging, BigQuery, IAM)
agents-cli infra single-project
```

For multi-environment staging/production GitHub Actions pipelines with Workload Identity Federation:

```bash
agents-cli infra cicd
```

### Option B: Vertex AI Agent Engine
`app/agent.py` exports both `root_agent` and `app = App(root_agent=root_agent, name="app")`, and `app/app_utils/services.py` automatically switches to `VertexAiSessionService` when `GOOGLE_CLOUD_AGENT_ENGINE_ID` is set:

```bash
uv run adk deploy agent_engine \
  --project=YOUR_GCP_PROJECT_ID \
  --region=us-central1 \
  --staging_bucket=gs://YOUR_STAGING_BUCKET \
  app
```
