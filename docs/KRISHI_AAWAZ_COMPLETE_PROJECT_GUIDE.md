# Krishi Awaaz — Complete Project Guide

**Audience:** farmers' groups, classmates, teachers, reviewers, and future developers  
**Document purpose:** explain the working prototype and the assumed end-state product in plain language and technical detail.  
**Status:** architecture and implementation guide; this is not a claim that a production service is already deployed.

> **How to read status labels**  
> **Implemented** means code exists in this repository. **Configured / unverified** means an integration path exists but requires provider accounts, credentials, network setup, and a real rehearsal. **Target assumption** means the completed-product behavior described for this project; it is not currently proven by this repository. **Recommendation** means an implementation choice for a future production version.

## 1. The project in one minute

Krishi Awaaz is a multilingual, voice-first assistant for helping a farmer compare ways to sell a crop lot. A farmer describes the crop, quantity, quality, location, timing, minimum acceptable price, and pickup preference. The system checks potential markets and traders, contacts eligible traders, collects their terms, estimates what the farmer would actually receive after transport and other costs, and sends an ordered list of provisional options to the farmer on Telegram. The farmer chooses whether to contact a trader or proceed; the software does not make a binding sale.

The core idea is to compare **net value and practical terms**, rather than selecting the biggest price written on a quote. This document assumes the future system can serve many farmers and contact many eligible traders concurrently. The current repository is a prototype with deterministic simulation plus several integration foundations; read [current implementation](#4-what-is-actually-in-this-repository) before presenting it as a live service.

## 2. Product goals and boundaries

### Goals

- Let farmers use a familiar language and phone-first interaction.
- Collect enough structured information to describe one sale lot.
- Search for traders who deal in that crop and can handle that quantity, quality, and pickup radius.
- Prefer nearby APMC markets relevant to the farmer and crop.
- Ask multiple eligible traders for comparable terms, with bounded parallelism.
- Estimate transport, handling, fees, payment delay, and reliability effects.
- Send the farmer a readable, ranked, non-binding result and explain why options rank as they do.
- Keep an auditable record of inputs, source timestamps, calls, extracted terms, calculations, errors, and delivery status.

### Not goals without a later product decision

- The AI does not accept an offer or commit the farmer to a sale.
- A detected or scraped trader listing is not proof that the trader is active, trustworthy, or authorized.
- A historical market price is not a guaranteed buyer quote.
- A route-distance estimate is not a freight quote.
- The system does not promise the top-ranked option will be the best after inspection, weighing, deductions, or final negotiation.

## 3. End-to-end experience (assumed completed product)

1. Farmer calls the service or starts an approved intake channel.
2. The system explains that it is an AI-assisted service, tells the farmer what data is collected, and asks permission to continue and process the call.
3. The intake agent speaks the farmer's language and gathers the lot details. It reads them back; the farmer confirms or corrects them.
4. The backend validates units, crop/category, date, quantity, location, price floor, and pickup preference. If anything material is missing or uncertain, it asks a follow-up rather than guessing.
5. The market finder identifies APMC markets near the farmer, filters to the crop/category, and retrieves timestamped reference prices and registered/verified trader records where available.
6. The buyer selector filters traders by crop, market, current availability, capacity, quality, location/radius, and operating status. It removes duplicates and blocks unapproved or stale contacts.
7. The orchestrator creates one independent quote request for each eligible trader. It dispatches calls concurrently under global, per-market, provider, and per-farmer limits.
8. Each buyer agent asks for a firm but non-binding quote and clarifies quantity, grade, pickup, transport payer, handling/deductions, payment timing, and quote validity. The agent does not disclose the farmer's private minimum price.
9. Structured buyer replies are validated. Missing or ambiguous terms are marked unknown and cannot be silently filled in. Calls that fail, time out, or produce unsafe/off-topic requests are recorded and closed safely.
10. The ranking service computes gross value, estimated costs, estimated net value, uncertainty, and risk-adjusted value. It retains the source and formula for each estimate.
11. The result formatter creates a short list in the farmer's language, with each trader's name/market, price, total estimate, cost assumptions, pickup/payment terms, timestamp, confidence/unknowns, and a reminder that the quote is provisional.
12. The Telegram delivery adapter sends the result to a verified farmer chat mapping. Delivery status and provider message ID are stored. If Telegram fails, the job retries safely and can fall back to an approved voice/SMS channel.
13. The farmer can ask for a repeat, request a callback, or independently contact a preferred trader. A human confirms the real-world sale outside this automated recommendation step.

## 4. What is actually in this repository

The codebase currently implements a deterministic simulation core and several voice/integration paths. The scenario fixtures are fictional and must not be described as live mandi prices or real trader offers.

| Capability | Repository status | Evidence / boundary |
|---|---|---|
| Farmer request models and validation | Implemented | `agents/models.py` uses Pydantic models and Decimal amounts. |
| Multilingual scripted fixtures | Implemented | `data/scenarios.json`; four example scenarios and simulated middlemen. |
| Rule-based intake from transcripts | Implemented | `agents/intake.py`; intentionally conservative, not an LLM. |
| Synthetic market net comparison | Implemented | `agents/negotiation.py`; fixture prices, distances, fees, transport estimates. |
| Buyer qualification and deterministic quote simulation | Implemented | Crop, quantity, capacity, quality and availability rules; simulated responses. |
| Concurrent negotiation within one simulation | Implemented | `asyncio.gather` in `orchestration/workflow.py`. |
| Ranking and risk adjustment | Implemented | Deterministic calculations in `agents/negotiation.py`. |
| PostgreSQL persistence | Implemented | SQLAlchemy models/store in `db/database.py`; PostgreSQL required. |
| Twilio and KooKoo inbound voice foundations | Implemented, provider setup unverified | Webhook adapters; live credentials and actual phone tests are not included. |
| Sarvam speech adapters | Implemented, provider setup unverified | STT `saaras:v3`, TTS `bulbul:v3` in `telephony/sarvam.py`. |
| Bolna buyer-call demo workflow | Implemented, provider setup unverified | Bolna API, execution webhooks, buyer allowlist, validation and result handling in `telephony/bolna_routes.py`. Demo limits currently cap configured buyers at three and concurrency at two calls. |
| Exotel handoff and Edesy intake receiver | Implemented, provider setup unverified | Exotel sends confirmed structured farmer fields to the Bolna service; Edesy stages validated intake and forwards complete confirmed records. |
| Telegram result sender | Implemented, provider setup unverified | `notifications/telegram.py` sends a Telegram Bot API message; Bolna flow persists notification status. It is not a general farmer identity/onboarding system. |
| Live APMC/trader discovery | Target assumption | No live APMC registry, trader directory, or market-data API is currently integrated. |
| Road routing and live freight quotes | Target assumption | Current fixtures use supplied distances/cost estimates; no routing or transport provider is integrated. |
| Many farmers × many traders at production scale | Target assumption | Current Bolna demo limits are small; no distributed queue or global concurrency coordinator exists. |
| LLM-based reasoning agent | Not used in current decision core | No OpenAI, Gemini, Anthropic, or local LLM API is called by the core. The word “agent” describes workflow roles, not necessarily an LLM. |

For additional repository details, see [project status and architecture](PROJECT_STATUS_AND_ARCHITECTURE.md), [Bolna setup](BOLNA_SETUP_AND_EDGE_CASES.md), [provider contracts](PROVIDER_CONTRACTS.md), and [README](../README.md).

## 5. System architecture

### Logical component map

```text
Farmer phone / voice channel
  └─ Intake provider (Exotel, Edesy, Twilio/KooKoo; selected deployment path)
      └─ STT/TTS adapter (Sarvam in current code)
          └─ Intake and confirmation service
              └─ Validated FarmerRequest
                  ├─ Market data service: nearest relevant APMC + dated price reference [target]
                  ├─ Trader directory: crop/category, market, capacity, radius, verification [target]
                  └─ Workflow orchestrator
                      ├─ eligibility filters
                      ├─ bounded parallel buyer-call jobs (Bolna demo adapter exists)
                      ├─ structured response validation
                      └─ net-value and risk ranker
                          └─ result formatter / localization
                              └─ Telegram Bot API (sender exists)
                                  └─ delivery status, audit log, farmer follow-up

Shared services: FastAPI HTTP endpoints, PostgreSQL, secrets/configuration,
logs/metrics, retry/dead-letter handling [production requirements]
```

### Current technology stack

| Layer | Technology / provider | Current use |
|---|---|---|
| Language/runtime | Python 3.11+ | Application and command-line workflows. |
| Data validation | Pydantic 2 | Typed farmer requests, provider responses, scenario data. |
| API server | FastAPI + Uvicorn | Webhooks and health endpoints. |
| Phone integrations | Twilio, KooKoo; Bolna outbound; Exotel/Edesy handoff paths | Provider-specific adapters exist; accounts and live configuration are external. |
| Speech | Sarvam AI | Saaras v3 transcription; Bulbul v3 speech synthesis. |
| Buyer conversation runtime | Bolna | External configured agent can conduct buyer call and return structured extractions. No model ID is hard-coded in this repository; the actual model is selected/configured in the Bolna account and must be recorded during deployment. |
| Workflow concurrency | Python `asyncio` | `asyncio.gather` for local negotiation simulation. Production fan-out needs a durable job queue and shared limits. |
| Persistence | PostgreSQL, SQLAlchemy 2, psycopg 3 | Durable relational records and JSONB fields. |
| Notifications | Telegram Bot API over HTTPX | Sends ranked result text to configured chat ID. |
| Local infrastructure | Docker Compose, PostgreSQL container | Developer database. |
| Quality tooling | pytest, Ruff | Existing project tooling. Do not infer production reliability from tool presence alone. |

### Providers explicitly not integrated as of this guide

No live Agmarknet/data.gov.in feed, APMC trader registry, map-routing engine, freight marketplace, weather service, payment rail, Redis/Celery/Kafka, cloud object storage, hosted dashboard, or AI/LLM API is connected by the checked-in core. A future deployment must select and verify providers instead of implying they are already being used.

## 6. Detailed workflow and data transformations

### 6.1 Intake and consent

The phone provider supplies a call identifier and audio/recording callback. The speech adapter returns a transcript and, when available, language/confidence metadata. The intake layer turns explicit statements into a draft listing. The draft may contain crop, local crop name, variety, quantity (quintals in current core models), quality, location, minimum acceptable price, urgency/harvest date, preferred language, and pickup arrangement.

Before calls are dispatched, required fields must be present and the farmer must confirm the read-back. Unclear units or terms trigger a question. For the completed product, use a canonical crop/category dictionary and explicit unit conversion (for example kg ↔ quintal); retain original utterance and normalized value where consent and retention rules permit.

Current implementation notes: local free-form extraction is rule-based. Edesy requires a specific ISO harvest date, explicit `farmer_confirmed: true`, and a Boolean pickup preference to hand off. The existing Bolna demo is scenario-bound and presently expects the configured demo crop/scenario. Do not imply generalized crop coverage from these demo routes.

### 6.2 Market and trader discovery (target design)

1. Geocode or resolve the farmer's village to coordinates with an explicit confidence score.
2. Query market locations and filter to markets that report the requested crop/category and have usable, fresh reference data.
3. Compute road route distance/time (straight-line distance is only a fallback and must be labeled).
4. Retrieve eligible traders from a verified directory with market membership, crop/category, capacity, quality preferences, operating status, and contact authorization.
5. Filter trader results to selected nearby markets and configured maximum radius. Apply freshness/availability checks and deduplicate trader identity and phone number.
6. Persist the source, retrieval time, market/trader identifiers, and why each candidate was included or excluded.

**Target assumptions requiring a real data plan:** APMC markets do not necessarily expose a complete, normalized, current public trader directory or live buyer availability. The team must define lawful data access, trader onboarding/verification, update frequency, correction/removal flow, and how an unavailable market is handled. A directory entry alone is not consent to receive automated calls.

### 6.3 Trader eligibility

A trader can be called only if all configured gates pass: correct crop/category; market in the selected nearby set; requested quantity within minimum and available capacity; compatible grade/variety where supplied; pickup radius covers farm or transport plan is known; trader marked active and contact verified; contact is authorized for calls; no blocklist or opt-out; and global/provider concurrency capacity is available.

The current deterministic simulator applies crop, quantity/capacity, availability, and quality checks. It does not search all APMC markets or prove real trader availability.

### 6.4 Fan-out and independent buyer conversations

Each eligible trader gets a separate job with a stable `run_id` and `buyer_call_id`. The orchestrator places calls concurrently up to the configured limit, records provider execution IDs, and handles each result independently. One timeout must not cancel successful calls to other traders. Retries use idempotency keys so a callback retry cannot start duplicate calls or send duplicate farmer messages.

Each buyer context includes only the lot facts needed to quote (crop, quantity, grade, pickup area, timing, and conversation language). It excludes the farmer phone, unnecessary identity data, and private minimum price. The agent asks comparable questions and does not claim to be a human or claim a sale is final. Buyer replies are extracted into typed fields; unknown or contradictory values are not accepted as facts.

Current Bolna demo specifics: buyer phone numbers must be explicitly allowlisted in `BOLNA_DEMO_BUYERS`; configuration supports at most three demo buyers; `BOLNA_MAX_CONCURRENT_CALLS` is restricted to one or two. It is designed for a supervised demo, not arbitrary mass calling.

### 6.5 Cost calculation and ranking

Use Decimal currency arithmetic and retain every input/source. At a minimum:

```text
gross_total = quoted_price_per_quintal × confirmed_quantity_quintal
farmer_transport = 0 if buyer pickup is confirmed; otherwise use an explicit estimate/quote
estimated_net = gross_total − farmer_transport − handling − market/other farmer-paid fees
estimated_net_per_quintal = estimated_net ÷ quantity
```

The current simulator's market comparison is `modal_price × quantity − synthetic transport − synthetic fees`. Its simulated buyer offer evaluation subtracts farmer transport (unless buyer pickup) and handling cost, then applies deterministic reliability and payment-delay penalties. This is a demonstration formula, not a validated credit-risk model.

For the target product, distinguish **quoted costs** from **estimated costs**. Road distance alone does not give a freight price: estimate using a maintained rate card or obtain a carrier quote using distance, vehicle class, load, tolls, loading/unloading, seasonal constraints, and access to the farm. Show a range and freshness when uncertain. Use market price only as context, not as a substitute for a direct buyer offer.

Recommended ranking sequence:

1. Reject incomplete, expired, non-firm, or below-farmer-floor quotes from the “qualified” list; keep them in an audit view with reason.
2. Calculate estimated net and net-per-quintal.
3. Adjust/annotate for documented reliability history, payment timing, pickup certainty, quote validity, and data confidence. Avoid double-counting correlated risk.
4. Sort qualified results by a transparent policy (for example risk-adjusted net total, then reliability, then earlier payment), and show the raw net alongside the adjusted score.
5. If no offer qualifies, say so plainly and do not fabricate a recommendation.

The farmer's floor is a private constraint for eligibility/ranking; do not reveal it to traders. Explain that any adjustment is an estimate and allow the farmer to inspect the raw terms.

### 6.6 Telegram result delivery

Current code has a `TelegramSender` that calls Telegram Bot API `sendMessage` with a configured chat ID and text. The Bolna settings require a bot token and one configured chat ID. A real farmer-scale service needs a secure enrollment/mapping process (farmer identity/reference → Telegram chat), verified account linking, consent, opt-out, and protection against sending one farmer's result to another farmer.

Suggested message content: run reference and time; crop/quantity; ranked offers with trader/business and market; price per quintal and gross total; transport/pickup, deductions, payment delay, validity; estimated net and estimate caveat; call/verification status; contact/callback route; and explicit “provisional—confirm directly after inspection” language. Avoid exposing full phone numbers or unnecessary personal data in Telegram. Telegram delivery itself is not guaranteed to be read by the farmer.

Delivery should be a durable state machine (`pending → sent` or `retrying → failed`) with the Telegram `message_id`, bounded exponential retry, deduplication key, and an approved alternate channel. Current sender raises for HTTP/API failures; retry orchestration/fallback must be designed at production scale.

## 7. Data model and storage

Current PostgreSQL schema is defined in `db/database.py`; schema creation currently uses SQLAlchemy metadata and small additive updates. A deployed system should use versioned Alembic migrations.

| Entity/table | Purpose |
|---|---|
| `farmers` | Farmer profile and location fixture/record. Minimize identifying fields in a real rollout. |
| `produce_listings` | Crop lot, quantity, floor, quality, urgency and pickup constraints. |
| `market_snapshots` | Market price snapshot, distance, transport and fees; current records are synthetic fixtures. |
| `middlemen` | Simulated buyer/trader attributes and constraints. Production directory needs verified source, consent and freshness fields. |
| `simulation_runs` | Run state/result for the current workflow. |
| `conversation_messages` | Dialogue/transcript records and metadata. Requires consent, access control and retention policy for real calls. |
| `offers` | Quote values, costs, rank, status and risk-adjusted total. |
| `voice_calls`, `voice_call_messages`, `voice_audio` | Call session state, messages and development audio persistence. Audio in PostgreSQL is not a recommended large-scale production store. |
| `bolna_demo_runs`, `bolna_demo_buyer_calls` | Farmer run state, dispatched buyer calls, extractions, delivery state and errors. |
| `edesy_intake_events` | Signed webhook intake events and handoff status. |

Target schema additions likely needed: canonical `markets`, `traders`, `trader_crop_capabilities`, verified contact/consent history, price observations with source and observed-at timestamp, geocoding/routing estimates, durable `farmer_runs`, `buyer_call_jobs`, normalized `quotes`, `delivery_attempts`, opt-outs, idempotency keys, and audit events. Do not put secrets in database rows or logs.

## 8. Automation and concurrency

### Existing automation

- Python workflow calls deterministic nodes in order.
- `asyncio.gather` runs the independent simulated buyer negotiations together.
- FastAPI endpoints receive provider webhooks and Bolna/Edesy integrations.
- Bolna execution webhook handling is designed to process final status updates idempotently.
- A process-local concurrency limit exists for the supervised Bolna demo.
- Voice call data retention cleanup is implemented for the relevant live voice path, using the configured retention setting described in README.

### Target production automation

Use a durable queue (for example Celery/RQ/Arq with Redis, or a managed queue selected by the deployment team) for buyer-call dispatch and notification retries. A database-backed transactional outbox prevents committing a run without also scheduling its jobs. A global limiter must coordinate across server instances; an in-process semaphore is insufficient. Define per-provider and per-farmer limits, call windows, retry policy, run deadline, cancellation, dead-letter handling, and operational pause switch. Queue technology is not currently in use.

### Operational states (recommended)

`intake_started → awaiting_confirmation → confirmed → discovery_running → calls_queued → calls_in_progress → ranking → delivery_pending → delivered`

Terminal or exception states: `cancelled`, `no_eligible_traders`, `no_qualified_quotes`, `partial_results`, `provider_failed`, `delivery_failed`, `expired`. Each transition should be timestamped and auditable. A partial result can be sent only under an explicit product rule that says how long to wait and how to label late quotes.

## 9. AI models and what “AI agent” means here

The current ranking and negotiation logic is ordinary deterministic Python. It does not call an LLM. The current speech provider adapters name Sarvam Saaras v3 (speech-to-text) and Bulbul v3 (text-to-speech). The Bolna buyer agent's underlying LLM/model is account configuration, not specified by repository code; the exact model/version must be captured from the deployed agent configuration before the team claims a particular model is used.

In the target system, “agent” can mean a workflow role with tools and narrow responsibilities. Recommended design:

- Intake agent: speech understanding and question asking; outputs a schema-validated draft.
- Market/trader lookup service: deterministic database/API queries, not free-form model memory.
- Buyer-call agent: conversation constrained to collecting quote terms; outputs typed extraction.
- Ranking service: deterministic formulas and policies, not an LLM choosing an unexplained winner.
- Reporting agent/template: localizes and explains validated results without changing numbers.

If an LLM is added, select a provider/model only after language/latency/cost evaluation. Require structured output, validate all fields, retain confidence/provenance, reject unsupported values, protect against prompt injection, and keep calculations in code. Record provider, model ID/version, prompt version, and call metadata for reproducibility. Never invent model names in school presentations.

## 10. Configuration and secrets

Configuration is currently read from environment variables. `.env.example` is a checklist; README notes that the application does not automatically load `.env`.

Current variables include `DATABASE_URL`, voice provider settings, Twilio credentials, `SARVAM_API_KEY`, Bolna API/agent IDs and tokens, `BOLNA_DEMO_BUYERS`, `BOLNA_MAX_CONCURRENT_CALLS`, `VOICE_PUBLIC_BASE_URL`, Telegram bot token/chat ID, and Edesy webhook secret. See provider-specific guides for exact setup.

Production recommendations: use a secrets manager; separate development/staging/production credentials; rotate tokens; avoid logging authorization headers, phone numbers, full transcripts, or audio; use one narrowly scoped secret per integration; and monitor credential expiry. Do not commit real `.env` files.

## 11. Privacy, safety, and reliability requirements

- Ask for informed consent before recording/transcription and explain the purpose, providers, retention, and how to stop.
- Collect only fields needed for a sale inquiry. Never ask for OTP, UPI PIN, bank password, or unrelated financial credentials.
- Encrypt traffic (HTTPS) and production storage; restrict staff access and audit reads/exports.
- Set retention periods for recordings, transcripts, phone mappings, and provider payloads. Implement deletion and opt-out workflows.
- Authenticate and validate provider webhooks; verify signatures/tokens; apply size limits, replay protection and idempotency.
- Verify a farmer's Telegram chat linkage before sending commercial details. Handle shared phones and changed numbers carefully.
- Treat extracted prices/terms as untrusted until typed validation and confirmation. Preserve unknowns and contradictions.
- Provide a human support path and explain no qualified offer or partial result clearly.
- Monitor queue depth, call outcomes, webhook failures, latency, provider spend, malformed extractions, duplicate dispatch, notification errors and data freshness.
- Keep an auditable explanation for every filter, cost estimate and ranking decision.

This is a project design guide, not legal advice. Before real farmer traffic, the team must review applicable Indian privacy, telecom, telemarketing, consumer, agricultural-market, and data-provider requirements with qualified guidance.

## 12. Deployment model

### Current local/demo model

Python app plus PostgreSQL; PostgreSQL can run through Docker Compose. Voice providers need an HTTPS-reachable callback; a temporary tunnel is suitable only for rehearsal. The demo assumes one Uvicorn worker for process-local concurrency behavior. It is not a high-availability service.

### Target hosted model (recommendation)

- Containerized FastAPI application behind HTTPS reverse proxy/load balancer.
- Managed PostgreSQL with backups, migrations, encryption and connection limits.
- Durable queue and shared concurrency controls.
- Encrypted object storage for audio only when audio retention is necessary.
- Separate worker processes for dispatch, webhook reconciliation and notifications.
- Central secrets manager, structured logs, metrics, traces and alerting.
- Staging environment with provider sandbox/test numbers and synthetic data.
- Runbooks for provider outage, duplicate events, stuck calls, queue backlog, data deletion and farmer support.

Cloud vendor, region, deployment platform, object store, queue, and monitoring product have not been selected in this repository.

## 13. Minute-by-minute demonstration plan

This script helps friends and teachers understand the system. It demonstrates the intended logic; use the local simulation for the repeatable version and clearly label live provider steps as configured demos.

| Time | Presenter action | What the audience should learn |
|---|---|---|
| 0:00–1:00 | State the problem: comparing buyers is time-consuming and headline price hides costs. | The project is a decision-support tool for market access. |
| 1:00–2:00 | Explain prototype vs target product and show status labels in this guide. | The team distinguishes working code from future assumptions. |
| 2:00–3:00 | Play or read a farmer intake example; show crop, quantity, quality, location, price floor and pickup preference. | Voice is converted into a typed listing, with confirmation before calls. |
| 3:00–4:00 | Show how nearby market/trader filters should work; use fixtures if no live source is configured. | Crop category, distance, capacity and availability decide who is contacted. |
| 4:00–5:00 | Show several buyer-call jobs running concurrently and explain each gets the same essential lot facts. | Independent calls save elapsed time; bounded limits protect the system. |
| 5:00–6:00 | Compare sample quotes: gross price vs transport/handling/payment terms. | Higher quoted price may produce lower net value. |
| 6:00–7:00 | Walk through risk/qualification and a no-offer or partial-result case. | The system should be honest about uncertainty and avoid fabricated recommendations. |
| 7:00–8:00 | Show the Telegram result layout and provisional language. | Farmer receives options and remains the decision maker. |
| 8:00–9:00 | Show architecture, providers and PostgreSQL records/audit trail. | Each external provider has a narrow responsibility; backend owns validation/calculation. |
| 9:00–10:00 | Close with limitations and next steps: trader verification, live data, routing costs, scale and privacy. | A simulation is a foundation, not proof of production readiness. |

## 14. Suggested project development sequence

1. Agree on target user flow, consent script, supported languages/crops, and what Telegram result means.
2. Decide official sources and permission model for APMC market/trader data; create a verified trader onboarding/update process.
3. Choose geocoding/routing and transport-cost sources; validate estimates against local carriers.
4. Define canonical units, crop taxonomy, quality vocabulary, and quote schema.
5. Expand provider workflow from demo caps to durable jobs, global rate limits, idempotency and safe retries.
6. Connect market/trader directory and live price sources with timestamps and stale-data behavior.
7. Establish farmer enrollment and secure Telegram mapping, plus alternate delivery/support channels.
8. Create multilingual evaluation data and measure intake extraction, call completion, quote extraction, and comprehension before increasing traffic.
9. Add migrations, role-based access, retention/deletion, monitoring, deployment, incident runbooks and backup restore checks.
10. Run a small, consented pilot with human review; compare computed estimates with actual quotes and final settlement outcomes before expanding.

## 15. Glossary

| Term | Plain-language meaning |
|---|---|
| APMC | Agricultural Produce Market Committee/regulated market context; exact data availability differs by market and state. |
| Mandi | Local agricultural wholesale market. |
| Quintal | 100 kilograms; the current core uses quintals for listing quantities and per-quintal prices. |
| Gross total | Quoted price multiplied by quantity before costs. |
| Estimated net | Gross total after listed farmer-paid transport, handling and other deductions. |
| Risk-adjusted value | A comparison score that accounts for documented reliability/payment uncertainty; it is an estimate, not guaranteed income. |
| STT / TTS | Speech-to-text / text-to-speech. |
| Webhook | An HTTP request a provider sends to the application when an event occurs. |
| Idempotency | Repeating the same event does not create another call or duplicate message. |
| Farmer floor | The farmer's private minimum acceptable price. |
| Provisional quote | An initial offer that still needs direct confirmation, inspection and agreement. |

## 16. Repository map

```text
agents/          Typed models, intake extraction, localization, negotiation and live-market policy
data/            Fictional scenarios and fixture loader
db/              PostgreSQL SQLAlchemy schema/store
notifications/   Telegram message sender
orchestration/   Workflow nodes, CLI and configuration
telephony/       Voice contracts/adapters, webhook routes, Bolna and Edesy integrations
prompts/         Provider-agent prompts and handoff examples
docs/            Setup notes, provider contracts, architecture and this guide
tests/           Unit, route, workflow and database integration tests
compose.yaml     Local PostgreSQL service
```

## 17. Honest one-sentence project description

**Krishi Awaaz is a working Python prototype for multilingual farmer intake and simulated multi-buyer offer comparison, with voice-provider, Bolna buyer-call, PostgreSQL, and Telegram integration foundations; live APMC trader discovery, live route-cost estimation, and large-scale concurrent farmer service are target capabilities that still require data sources, production orchestration, and field validation.**
