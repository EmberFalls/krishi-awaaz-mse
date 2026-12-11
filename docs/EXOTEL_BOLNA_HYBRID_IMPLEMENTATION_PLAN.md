# Exotel → Bolna Hybrid Demo Implementation Plan

**Purpose:** Supervised 10–15 minute college demo. The developer acts as the farmer; consenting friends role-play buyers. The system gathers a confirmed crop listing through Exotel, asks Bolna to call the configured friends, validates and ranks the returned provisional quotes, and sends the result to Telegram.

## 1. Scope and demo boundaries

This plan uses **Exotel for the farmer's inbound phone call** and **Bolna for separate outbound calls to buyer-role friends**. The handoff between them is structured JSON over HTTPS after the farmer confirms the listing. It does not transfer call audio, live transcripts, or the buyer conversation between providers.

The result is delivered to one configured Telegram chat. It is not currently spoken back into the Exotel call, sent by SMS/WhatsApp, or routed to an arbitrary farmer-selected chat. The project uses synthetic market/scenario data and friends acting as buyers. Every result must be described as provisional; the system must not accept or book a sale.

The first version is limited to the configured onion scenario and at most three consenting, allowlisted friend numbers. It is a supervised demo, not a public farmer service.

## 2. Phase roadmap and ownership

Work in this order. The repository already contains much of the backend workflow, so Phase 1 is an audit and gap-fix phase rather than a rewrite. Keep all provider credentials in the local `.env`; never put real credentials in this plan, source files, or screenshots.

| Phase | Work area | Main outcome | Gate to continue |
|---|---|---|---|
| 0. Confirm the contract | Local code + Exotel capability check | Exact request fields, authentication, response behavior, and stable call-reference mapping are known | Exotel can invoke an authenticated JSON HTTPS action, or a supported bridge is chosen |
| 1. Finish local backend | Local code | Validated, durable, idempotent run; allowlisted Bolna dispatch; webhook processing; status and notification recovery | Local checks show one request creates at most one run and no external call is made with test configuration |
| 2. Prepare local runtime | Local runtime + HTTPS tunnel | PostgreSQL, app, public HTTPS route, and secrets are configured | Health check passes |
| 3. Prepare Bolna | Bolna dashboard + local environment | Buyer agent, extraction fields, API access, callback URL, and consenting buyer allowlist are configured | One controlled outbound call returns a parseable terminal result to the backend |
| 4. Prepare Exotel | Exotel dashboard | Farmer agent confirms listing and invokes the backend tool once with the exact contract | A safe authenticated sentinel request validates without starting buyer calls |
| 5. Connect services | Exotel + Bolna + runtime | Public endpoint and callbacks are configured together | Exotel action reaches the endpoint and returns the expected response |
| 6. Rehearse end to end | Exotel + Bolna + Telegram | One farmer call triggers allowlisted buyer calls and a result notification | One supervised rehearsal reaches Telegram with correct, clearly provisional results; no duplicate occurs during normal operation |
| 7. Failure rehearsal and demo readiness | All systems | No-answer, incomplete quote, duplicate event, deadline, and notification failure have understood outcomes | Runbook and fallback are ready; no failure is reported as a successful sale or message |

### What belongs in each work area

- **Local code:** request validation, authentication, idempotency, persistent run/call state, allowlisted destinations, Bolna API client, webhook parsing, quote validation/ranking, Telegram delivery, health/status endpoints, and recovery behavior.
- **Bolna account:** outbound-capable buyer agent, prompt and structured extraction schema, API key/agent ID, callback URL and webhook authentication, caller ID/trial eligibility, concurrency limits, and only the consenting demo buyers.
- **Exotel account:** inbound number-to-agent routing, farmer intake and read-back behavior, authenticated HTTP/custom-function action, exact JSON/header mapping, stable call reference, and tool success/error response handling.
- **Local runtime/configuration:** PostgreSQL, environment variables, one app worker, and a reachable HTTPS URL/tunnel. These connect the account settings to the code but are not provider-dashboard changes.

The farmer-call path in this plan is **Exotel → backend → Bolna buyer calls**. Do not configure a Bolna farmer agent or a Bolna farmer-call webhook for this hybrid version unless the architecture is deliberately changed.

## 3. Current implementation snapshot

### Present in the repository

- `telephony/bolna_routes.py` has a FastAPI Bolna service, a farmer-listing request schema, `POST /integrations/bolna/start-demo`, Bolna outbound-call requests, terminal execution webhooks, run status, offer validation/ranking, and Telegram delivery.
- The shared start handler is also exposed as `POST /integrations/exotel/start-demo`. Both routes authenticate with `BOLNA_TOOL_TOKEN` and use the same listing schema.
- The start handler stores the run in PostgreSQL, uses the inbound call reference for idempotency, and dispatches only phone numbers configured in `BOLNA_DEMO_BUYERS` that match buyers in the selected scenario.
- The queue supports at most three configured buyers and no more than two active calls by default. Bolna execution IDs and final outcomes are stored; repeated/nonterminal callbacks are handled; stale calls and pending notifications have recovery logic.
- Start requests persist a pending run and return its `run_id` before dispatch. Durable pending buyer-call rows are picked up by the background dispatcher and recovery loop after restart.
- Telegram delivery uses an atomic database claim and stores `message_id` when returned. The practical guarantee is at-least-once: a process crash after Telegram accepts a message but before the database records success can cause a duplicate on recovery.
- Completed buyer extractions are treated as untrusted input. The backend validates required quote terms and confidence, calculates/ranks offers using Python logic, and does not send the farmer's minimum price to the buyer agent.
- `notifications/telegram.py` sends the final result to the configured Telegram chat. `prompts/bolna_buyer_negotiation.md`, `prompts/bolna_farmer_intake.md`, and `prompts/exotel_farmer_handoff.md` define agent instructions and the handoff contract.
- `telephony/server.py` selects the Bolna app when `VOICE_PROVIDER=bolna`. `.env.example` contains the Bolna configuration placeholders.
- The user has reported a successful Exotel inbound call. Exotel's detailed call screen showed both call legs completed and 143 seconds of talk time. The screen had no recording and its displayed text was routing/WebSocket events, not a farmer transcript or saved listing.

### Not yet confirmed

- The Exotel Voice Agent's ability to make authenticated HTTP/custom-function calls to the project endpoint. The existing `/integrations/exotel/start-demo` route is ready to receive a request, but Exotel has not yet been configured to send one.
- The precise Exotel variable that can supply a stable call reference. It must be passed as `call_sid` for safe retry/idempotency.
- Bolna account configuration, buyer-agent readiness, verified friend numbers, allowed caller ID, webhook delivery, database configuration, public HTTPS reachability, and Telegram pairing.
- A real Exotel → backend → Bolna → Telegram run. No live hybrid end-to-end result has been confirmed.

## 4. Target architecture

```text
Farmer phone
  │ inbound voice call
  ▼
Exotel Voice Agent: Krishi Awaaz Bot
  │ gathers, reads back, and confirms all required fields
  │ authenticated HTTPS POST with structured JSON
  ▼
Krishi Awaaz FastAPI service (VOICE_PROVIDER=bolna)
  ├─ validate scenario, values, and inbound call reference
  ├─ persist run and buyer-call rows in PostgreSQL
  ├─ call only allowlisted friends through Bolna API (2 active; others queued)
  └─ receive Bolna terminal execution webhooks
       ├─ validate extracted buyer terms
       ├─ calculate costs and rank valid provisional offers
       └─ send one result to configured Telegram chat
```

The farmer's minimum price is sent from Exotel to the protected backend. It remains backend state and is excluded from each buyer agent's `user_data`.

## 5. Farmer intake request contract

Configure the Exotel agent to call:

```text
POST https://<public-host>/integrations/exotel/start-demo
Authorization: Bearer <BOLNA_TOOL_TOKEN>
Content-Type: application/json
```

Example body:

```json
{
  "call_sid": "<stable-exotel-call-reference>",
  "crop": "onion",
  "quantity_quintal": 10,
  "minimum_price_per_quintal": 1800,
  "village": "<confirmed-village>",
  "quality_grade": "<confirmed-grade>",
  "harvest_date": "2026-11-01",
  "pickup_preferred": true
}
```

The field names and constraints are defined by `FarmerListingInput` in `telephony/bolna_routes.py`. The current code accepts only the crop configured in `VOICE_SCENARIO_ID` (default `nashik-onion-001`), a positive quantity and price, village and grade strings, a valid harvest date no more than 10 years old and not in the future, and a boolean pickup preference. The tool must only run once after the farmer hears a read-back and explicitly confirms. It must not let spoken text choose buyer phone numbers, agent IDs, or endpoints.

On success, the endpoint returns `started` and a `run_id`; a retry with the same `call_sid` returns `already_started` and the existing run ID. A caller must not tell the farmer that buyer calls started if the action fails.

## 6. Detailed implementation phases

### Phase 0 — Freeze the integration contract and verify Exotel capability

**Local review:** inspect `telephony/bolna_routes.py`, `telephony/bolna_settings.py`, `telephony/server.py`, `db/database.py`, and the prompt files. Confirm the actual code matches the contract below and note any gaps before editing.

**Exotel check:** in the current Voice Agent account, determine whether its custom action can send authenticated JSON to an HTTPS endpoint, whether it exposes the action response to the agent, and which call/session variable remains stable when the action retries. Record the exact variable name, not a guessed `CallSid` alias.

**Decision:** if Exotel cannot call the endpoint directly, identify an Exotel-supported webhook/tool or an intermediary that can. Keep the same backend contract. Do not start buyer calls during this capability check.

**Deliverable / gate:** a written field/header mapping and a confirmed route for the action. The stable reference must be reusable across retries so backend idempotency works.

### Phase 1 — Finish and validate the local backend

The core implementation is already present according to the repository snapshot. Compare it to the requirements below and change only missing or incorrect behavior.

1. Confirm authenticated routes: Exotel start route and Bolna execution webhook reject missing/invalid tokens. The sentinel checks the bearer token before validating and needs no database or provider configuration.
2. Confirm the start route validates all fields and configured crop, stores one pending run, returns its `run_id` promptly, and dispatches asynchronously. The stable `call_sid` is the idempotency key. The sentinel `exotel-integration-test` validates only and never persists a real run or dials buyers.
3. Confirm only numbers in `BOLNA_DEMO_BUYERS` that match the selected scenario are callable. Voice input must not choose a phone number, agent ID, or endpoint.
4. Confirm buyer context excludes the farmer's minimum price and personal details not needed for the role-play.
5. Confirm webhook handling ignores nonterminal updates, fetches the execution from Bolna before trusting it, safely handles duplicate terminal updates, validates extracted terms, and cannot attach an unknown execution to a guessed run.
6. Confirm run status and health endpoints expose enough state to diagnose the rehearsal without returning secrets or unnecessary phone data.
7. Review recovery behavior for queued calls, stale calls, the 300-second default run deadline, app restarts, and Telegram send failures. The result must remain stored even when Telegram is unavailable.
8. Use the repository's existing automated checks for the changed components when implementation begins; do not make live provider calls as a substitute for local verification.

**Deliverable / gate:** local code passes its focused checks, `.env.example` documents names only, and sentinel/API checks make no outbound calls.

### Phase 2 — Prepare the local runtime and secrets

1. Create or update the local `.env` from `.env.example`; never commit it or paste secret values into chat.
2. Set `VOICE_PROVIDER=bolna`, `DATABASE_URL`, `VOICE_SCENARIO_ID=nashik-onion-001`, `BOLNA_API_KEY`, `BOLNA_BUYER_AGENT_ID`, `BOLNA_TOOL_TOKEN`, `BOLNA_WEBHOOK_TOKEN`, `BOLNA_DEMO_BUYERS`, `BOLNA_MAX_CONCURRENT_CALLS=2`, `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_CHAT_ID`. `BOLNA_FARMER_AGENT_ID` is not needed for this hybrid route.
3. Start PostgreSQL and the app with one worker. Expose port 8000 using a stable public HTTPS URL or a temporary tunnel kept open for the whole rehearsal.
4. Check `GET /healthz`. Fix every missing or unhealthy setting before connecting live callbacks.
5. Keep app logs available and use `run_id` as the main trace handle when diagnosing a transaction.

**Deliverable / gate:** healthy app and database reachable at the public URL; tokens are configured locally and not visible in the URL.

### Phase 3 — Configure Bolna buyer calls

1. Create or select an outbound-capable buyer agent and use `prompts/bolna_buyer_negotiation.md` as its instruction baseline.
2. Configure the exact extraction fields documented in `docs/BOLNA_SETUP_AND_EDGE_CASES.md`. Missing or uncertain values must remain missing; the buyer agent must not invent terms.
3. Add only friends who have explicitly agreed to role-play buyers. Put their E.164 phone numbers in `BOLNA_DEMO_BUYERS`, mapped to buyer IDs present in the selected scenario. Never let the voice agent supply arbitrary destinations.
4. Verify trial eligibility for each friend number, caller ID permissions, balance, India call routing, and account concurrency limits in Bolna. The code defaults to two simultaneous calls and queues a third configured friend.
5. Configure the buyer agent's execution webhook to `https://<public-host>/webhooks/bolna/executions`, with `X-Bolna-Webhook-Token: Bearer <BOLNA_WEBHOOK_TOKEN>`. Bolna docs support custom webhook headers. Optionally configure its documented IP allowlist fallback using `BOLNA_WEBHOOK_ALLOWED_IPS`. Confirm the real extraction payload shape before relying on it.
6. Pair the Telegram bot: the recipient must start the bot, and `TELEGRAM_CHAT_ID` must identify the demo recipient. Current delivery is to this fixed configured chat.

### Phase 4 — Configure the Exotel farmer agent action

1. Use `prompts/exotel_farmer_handoff.md` to update the existing farmer agent. It must disclose the AI/demo nature of the call, ask for one detail at a time, clarify unclear quantities/dates/units, and read back all required values.
2. Confirm the required fields are available from the conversation: crop, quantity in quintals, minimum price per quintal, village, quality grade, harvest date, and pickup preference.
3. Add an authenticated POST action pointing at `/integrations/exotel/start-demo`, map the fields exactly, and map Exotel's stable call ID/session ID to `call_sid`.
4. Keep the farmer's minimum price private from buyer conversations. The backend uses it for offer filtering; it is not included in Bolna buyer call context.
5. Do not ask for bank, UPI, OTP, password, or unrelated sensitive information. Do not promise a buyer, a price, a sale, payment, or pickup.

### Phase 5 — Connect and observe the services

1. Put the public HTTPS endpoint in Exotel's action URL and Bolna's execution webhook URL. If the public URL changes, update both locations.
2. Configure Exotel to send the bearer token and JSON content type exactly as specified. Configure Bolna's webhook authentication header exactly as the backend expects.
3. Run Exotel's API integration test using `call_sid=exotel-integration-test`, the tool bearer token, and otherwise valid demo values. Confirm it returns validation success without a `run_id`, saved request, or outbound call. This endpoint can validate without database/provider configuration.
4. Only after the sentinel test succeeds, make one controlled live request using the actual stable Exotel call reference and one consenting buyer.
5. Follow the run in the backend status endpoint, Bolna call history/webhook, database state, then Telegram. Capture timestamps and status values, not secrets.

**Deliverable / gate:** a single real listing reaches Bolna and the backend has enough information to trace each state transition.

### Phase 6 — End-to-end rehearsal and failure rehearsal

1. Begin with one consenting buyer; confirm the farmer read-back, backend acceptance, correct buyer prompt/context, terminal webhook, quote validation, and Telegram delivery.
2. Only after that succeeds, run with two or three consenting buyers within the configured concurrency cap.
3. Rehearse at least one no-answer outcome and one incomplete or below-floor quote. Confirm the system reports partial/no acceptable offer without inventing terms.
4. Re-submit the same stable call reference and replay a terminal webhook in a controlled check; confirm no duplicate buyer call or Telegram notification.
5. Test Telegram unavailable/unpaired behavior with a non-live method where practical; confirm the result remains stored and delivery failure is visible.
6. Use the fallback runbook if provider trial restrictions or network setup block calls. Label deterministic local results as simulated.

**Completion gate:** all completion criteria in Section 10 pass in one supervised rehearsal, or each remaining failure is accurately recorded and the demo fallback is chosen.

### Phase 7 — Monitor and diagnose

- Readiness: `GET /healthz`.
- Run result and buyer-call statuses: `GET /bolna/runs/{run_id}` with `Authorization: Bearer <BOLNA_TOOL_TOKEN>`.
- The start response includes `run_id`; store it during the rehearsal. The result endpoint reports each configured buyer status, run status, notification status, and final result.
- Check Exotel's call event, backend response, Bolna call history/webhooks, PostgreSQL run, and Telegram delivery in that order. A successful Exotel call alone does not prove the backend handoff occurred.

### Plan B — If Exotel cannot invoke an authenticated HTTP action

Do not implement this alternative until Phase 0 proves the current Exotel agent cannot make the required authenticated JSON request. Route the farmer's Exotel number to a Bolna farmer-intake agent instead. Configure that agent to collect and confirm the same listing fields, then submit them through Bolna's supported custom function or extraction webhook to the same backend contract. Keep the same `call_sid` idempotency rule where Bolna exposes a stable call reference; if not, document and approve a different safe key before enabling buyer calls. The backend, allowlist, buyer agent, quote validation, deadline, and Telegram workflow remain the same. The Exotel HTTP action and its provider-specific request mapping are replaced by Bolna's farmer-number routing and farmer-agent callback configuration.

## 7. Staged verification plan

Use test doubles or a non-dialing configuration before real calls. The following tests are planned; they have not all been run for the current hybrid route.

1. **Request validation:** valid confirmed listing starts a single run; missing/invalid values, unsupported crop, future harvest date, and malformed `call_sid` are rejected.
2. **Security and idempotency:** missing/wrong token is rejected; retrying the same `call_sid` does not launch duplicate buyer calls; arbitrary numbers/agent IDs in voice input cannot change destinations.
3. **Dispatch:** one buyer is queued; two buyers run concurrently; a third waits; API errors do not stop other buyers; friend numbers are never logged or disclosed unnecessarily.
4. **Webhook:** nonterminal callbacks are acknowledged without finalizing; repeated terminal callbacks do not duplicate offers or Telegram messages; unknown execution IDs are safely rejected/retried.
5. **Quote safety:** complete firm quote above the floor can be ranked; below-floor, low-confidence, incomplete, contradictory, off-topic, or private-data-seeking replies are not reported as valid offers.
6. **Recovery:** no-answer, busy, failed call, delayed callback, app restart, and notification retry produce a partial/no-offer result rather than an invented quote.
7. **Provider rehearsal:** after the above, do one inbound Exotel call with one consenting friend, then a controlled run with two or three friends. Verify the exact result in Telegram.

## 8. Edge cases and required behavior

| Case | Required behavior |
|---|---|
| Exotel agent misunderstands crop, quantity, unit, village, date, grade, or pickup | Ask a short clarification; do not submit until the farmer confirms the read-back. |
| Unsupported crop or invalid/future/old date | Backend rejects the request; Exotel agent explains the demo cannot start and does not claim buyers were called. |
| Exotel action times out or retries | Use the same stable `call_sid`; backend returns existing run instead of duplicate calls. |
| Wrong/missing tool token | Reject request; expose no secrets in the spoken response or logs. |
| Exotel does not provide a call ID or cannot call an HTTP tool | Stop at Gate A and configure a supported tool/intermediary before outbound tests. |
| Buyer is not on the allowlist or account blocks a number | Never dial an arbitrary destination; record failure and continue remaining allowlisted calls. |
| Buyer does not answer, is busy, declines, or reaches voicemail | Mark no offer for that buyer; never infer a price. |
| Buyer provides incomplete, unclear, low-confidence, non-firm, or below-floor terms | Exclude it from qualified ranking; report no complete acceptable offer if none remain. |
| Bolna call is still active or webhook is delayed | Keep run pending; recovery logic eventually marks stale work failed and continues queued calls. |
| Duplicate/nonterminal webhook | Do not re-rank or send duplicate results prematurely. |
| Telegram is unpaired, unavailable, or misconfigured | Keep the result/status in PostgreSQL and report notification failure; do not claim delivery succeeded. |
| Caller requests unrelated help, personal data, OTP/UPI/bank credentials, or a binding sale | Refuse/redirect once and end when persistent; never make a commitment for the farmer. |
| Caller hangs up after submitting listing | Buyer calls may proceed asynchronously; Telegram is the planned result channel. |
| Trial balance, verification, KYC, or India carrier route blocks calls | Stop live attempts, record provider status, and use the local simulation/backup demo rather than implying calls succeeded. |

## 9. Demo-day runbook and fallback

1. Start PostgreSQL, the one-worker Bolna service, and the HTTPS tunnel. Confirm `/healthz` is ready.
2. Confirm the buyer allowlist is limited to the consenting friends present for the demo; confirm Bolna balance/verification and Telegram `/start` pairing.
3. Call the Exotel number, explain the demo, provide the supported onion listing, and confirm the read-back.
4. Verify the backend returns a run ID before the Exotel agent says buyer calls started.
5. Have the friends answer in role and provide clear, consistent terms. Monitor Bolna call statuses and the run endpoint.
6. Show the final Telegram result. Explain that offers are provisional role-play quotes and no sale has been agreed.
7. If Exotel action, Bolna dialing, webhooks, or Telegram fail, stop repeating paid calls. Use the local deterministic simulation and clearly label it simulated. Keep a recorded backup rehearsal available.

## 10. Completion criteria

The hybrid demo is complete only when all of the following happen in one supervised rehearsal:

- Exotel collects and confirms all required farmer fields.
- Its authenticated action submits a valid request to `/integrations/exotel/start-demo` with a stable call reference.
- The backend persists one run and calls only the allowlisted friend numbers through Bolna.
- Bolna terminal callbacks produce structured buyer results; backend validation rejects incomplete or unsafe quotes and ranks only qualified provisional offers.
- The correct final or no-offer result is stored and delivered to the configured Telegram chat; the returned `message_id` is stored when present. Normal repeated callbacks do not duplicate sends. Delivery is at-least-once, not exactly-once, because a crash after remote acceptance but before local success persistence can cause a retry duplicate.
- Busy/no-answer, incomplete quote, repeated webhook, and Telegram failure behavior are understood and do not create false claims.

## 11. Known decision gates

- Confirm Exotel authenticated HTTP/custom-function support and its call-ID variable in the user's actual Voice Agent configuration. This is the immediate next account-side task.
- Confirm Bolna trial outbound verification, caller ID, concurrency, webhook, and account balance with the current account; prior chat observations are dated and account-specific.
- Confirm a reachable public HTTPS endpoint, working PostgreSQL, and paired Telegram bot.
- No provider claim or price in the earlier options research should be treated as current without checking the relevant account/dashboard.
