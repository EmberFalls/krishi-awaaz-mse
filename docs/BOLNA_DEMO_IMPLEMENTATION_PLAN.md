# Bolna Voice Demo: Research and Implementation Plan

**Research checked:** 1 November 2026  
**Scope:** a short, supervised college demo: the developer calls as a farmer, Bolna collects the listing, Bolna calls consenting friends acting as buyers, the backend ranks the resulting provisional offers, and the farmer receives a Telegram message. This document is a plan; no Bolna account has been connected and no live call has been made.

> **Implementation status:** The initial code path, prompts, persistent call state, Telegram delivery, and edge-case guide have now been added. The Bolna account still needs dashboard setup and a real-number rehearsal. Follow [BOLNA_SETUP_AND_EDGE_CASES.md](BOLNA_SETUP_AND_EDGE_CASES.md) for exact setup steps. The original provider and KYC decision gates below remain account-level checks; code cannot confirm your number is provisioned or your trial allows calls.

## Recommendation

Use **Bolna as the managed telephony and voice layer**, with the existing Python application remaining the authority for intake validation, negotiation policy, costs, and ranking. It is the best fit for the requested demo if Bolna confirms an inbound Indian number can be activated for this account. It provides documented inbound assignment, outbound call API, custom functions, webhooks, and Sarvam speech integrations, which keeps us from building a new PSTN audio stack. It is lower engineering effort than Exotel/Plivo plus a self-hosted streaming agent.

The recommendation has one account-side gate: the public docs confirm Indian outbound provider choices and inbound number setup, but do not establish that this student account can obtain an inbound +91 number without separate KYC or provider approval. Bolna's general number-buying claims should not be treated as proof of a number available to this account. Ask Bolna to confirm number type, inbound reachability, KYC and India call routing before designing the demo around a dedicated number. Bolna docs list Plivo and Vobiz for India, and setup requires assigning a number to the inbound agent. [Supported telephony providers](https://www.bolna.ai/docs/telephony-integrations) · [Inbound setup](https://www.bolna.ai/docs/inbound/receiving-calls)

**Fallback:** use the already-present KooKoo recorded-turn inbound path for the farmer and keep Bolna only for outbound buyer calls, if the Bolna number is the blocker and the Bolna account can dial the friends. If Bolna outbound is also unavailable, the last-resort demo is the code's local simulated-buyer flow with a recorded screen/video. KooKoo has its own account and outbound eligibility constraints, so it is a fallback to verify, not a guaranteed free phone service. [KooKoo documentation and pricing](https://kookoo.cxone.ozonetel.com/index.php/kookoo-docs) · [KooKoo pricing](https://kookoo.cxone.ozonetel.com/index.php/pricing)

## What the current repository already has

- **Runtime:** Python 3.11+, FastAPI/Uvicorn, Pydantic, SQLAlchemy/PostgreSQL. The core workflow is ordinary Python, not an LLM framework or long-running agent service.
- **Brain:** `orchestration/workflow.py` runs the deterministic scenario negotiation and ranking. `agents/intake.py`, `agents/negotiation.py`, and `agents/models.py` hold typed intake and decision logic. Synthetic scenarios live in `data/scenarios.json`.
- **Speech and phone adapters:** `telephony/sarvam.py` has recorded-audio STT and TTS. Twilio and KooKoo inbound recording webhooks are present in `telephony/webhook_routes.py` and `telephony/kookoo_routes.py`; `telephony/live.py` coordinates those call turns.
- **Existing live-buyer work:** `agents/live_market.py` defines a bounded negotiation policy and synchronous `BuyerExchangePort`. It is scaffolding for live buyer exchange, not a Bolna adapter. Bolna queues calls and returns results later via execution polling/webhooks, so the integration needs durable asynchronous coordination. The synchronous in-process port cannot own the Bolna lifecycle as-is.
- **Concurrency/state:** the ordinary workflow can run independent simulated buyer tasks, but live call sessions in `telephony/live.py` are held in memory. Bolna callbacks may arrive minutes later or after a process restart; persist every demo run and each Bolna execution ID rather than relying on in-memory state.
- **Delivery:** no Telegram sender or farmer-to-Telegram mapping exists. A Telegram bot can send `sendMessage` to a chat ID after the user has started the bot; the demo should pair the developer's phone/run with one configured chat ID. [Telegram Bot API](https://core.telegram.org/bots/api) · [Telegram bot tutorial](https://core.telegram.org/bots/tutorial)
- **Market data:** current market and buyer details are demo fixtures. Results must be called simulated/provisional. Do not present the demo as contacting real market traders or reporting live mandi prices.

## Demo flow and architecture

```text
Farmer handset
  └─ inbound +91 call → Bolna Farmer Intake agent (Hindi/Marathi/English as verified)
                          └─ custom function: start_demo_run
                               └─ FastAPI backend validates + persists run
                                    ├─ POST Bolna /call → Buyer Agent → friend A
                                    ├─ POST Bolna /call → Buyer Agent → friend B (bounded concurrency)
                                    ├─ POST Bolna /call → Buyer Agent → friend C (queue if trial limit)
                                    └─ Bolna terminal webhooks → persist offers → rank in Python brain
                                                                    └─ Telegram sendMessage → farmer
```

For this first demo, the farmer should hear a brief confirmation and hang up while the buyer calls run; the final ranked result goes by Telegram. This avoids holding an inbound call open through several separate PSTN calls. Ask the farmer to open the demo Telegram bot and press Start before the demo, then store the resulting chat ID for this one demo operator. Do not assume a phone number alone identifies a Telegram chat.

### Enforceable negotiation boundary

Keep the authoritative bargaining state and farmer's private minimum price in the backend. Do not place the minimum price in Bolna's `user_data`, buyer prompt, or outbound call context. The buyer agent should receive only what it needs to identify the crop, quantity, quality, collection area, and permitted quote discussion.

Preferred implementation is a Bolna custom function that submits a typed buyer reply to the backend; the backend applies the existing bounded policy and returns the next permitted utterance/action. Bolna's docs support custom API functions whose responses are returned to the agent. [Custom function calls](https://www.bolna.ai/docs/tool-calling/custom-function-calls) The function must be called with an opaque execution/call identifier; the backend looks up the private floor and state itself. Validate every extracted price and term server-side, cap rounds and call duration, and store any buyer utterance as a **provisional quote** only. Do not let a buyer call approve a sale or booking, reveal private farmer details, request bank/UPI credentials, or cause the agent to answer unrelated questions.

The exact Bolna behavior for terminating a running outbound call from a custom-function response is not established in the docs reviewed. Before implementing the live policy bridge, verify how the agent hangs up after the backend returns a terminal action. If no programmatic hangup action exists, use the documented agent hangup logic and a hard maximum call duration; test it with a verified friend number before the demo. Do not assume a prompt alone guarantees a hard security boundary.

## Phased implementation checklist

### Phase 0 — provider/account proof (do this before writing the Bolna adapter)

1. Create/verify a Bolna account and generate an API key from the Developers area; keep it in local environment configuration only. [Bolna API authentication](https://docs.bolna.ai/api-reference/introduction)
2. Ask Bolna support: Can this account receive inbound calls on an Indian number? Which provider supplies it (Bolna/shared, Plivo, Vobiz, other)? What KYC/entity documents are required? Is the number voice-enabled and reachable from Indian mobile carriers? Can the same account place Indian outbound calls to the friends' numbers?
3. Confirm trial restrictions. Bolna's outbound page states trial accounts are limited to two simultaneous calls and verified destination numbers; paid accounts start at ten concurrent calls. Plan for **two concurrent calls maximum** and verify each destination number. With three friends, queue the third call after one finishes. Disable automatic retries for a live demo or set the smallest safe retry count so friends do not receive surprise repeat calls. [Outbound calling](https://www.bolna.ai/ai-outbound-calling)
4. Confirm the chosen telephony provider's KYC and price for the actual destination/provider. Plivo India number rental/calling has document requirements including GST, incorporation certificate, or Udyam; this makes a Plivo-based number a potential blocker for an unregistered student team. [Plivo India number requirements](https://docs.plivo.com/docs/numbers/rent-india-numbers)
5. Create a Bolna API agent for farmer intake and a separate outbound buyer agent. Configure inbound assignment and test inbound from the developer's handset before proceeding. [Inbound setup](https://www.bolna.ai/docs/inbound/receiving-calls)

**Stop/go gate:** if Bolna cannot provide an inbound number/account path in the available timeframe, activate the KooKoo inbound fallback instead of spending the demo schedule debugging number provisioning.

### Phase 1 — typed demo data and pairing

- Add `data/demo_buyers.json` containing 2–3 consenting friends' E.164 numbers, stable buyer IDs, language, and demo role. Keep real contact numbers out of committed fixtures; load them from local `.env`/ignored configuration or a non-committed local file.
- Add settings for Bolna API URL/key, farmer and buyer agent IDs, public webhook base URL, Telegram bot token/chat ID, max buyers, concurrency (default 2), call timeout, retry policy, and demo run expiry. Validate missing credentials at startup with actionable messages.
- Add a short setup document: create bot with BotFather, open it and press Start, capture the private chat ID, and configure it locally. The Telegram bot cannot initiate a first private conversation until the user has contacted it. [Telegram bot tutorial](https://core.telegram.org/bots/tutorial)

### Phase 2 — Bolna client and safe endpoints

- Add `telephony/bolna_client.py`: authenticated async HTTP client, request timeouts, bounded retries for rate limits/transient errors, and typed responses. Use the current call API `POST https://api.bolna.ai/call` with `agent_id`, E.164 `recipient_phone_number`, and only minimal `user_data`. It returns an `execution_id`; use it as the stable external identifier. The current docs describe `/call` plus execution lookup; agent creation/configuration uses V2 API. [Make a call API](https://www.bolna.ai/docs/api-reference/calls/make) · [V2 agent API overview](https://www.bolna.ai/docs/api-reference/agent/v2/overview)
- Register narrow FastAPI endpoints, for example `POST /integrations/bolna/start-demo` and `POST /webhooks/bolna/executions`. The first endpoint accepts only the farmer intake fields and validates required fields; it must not let voice-provided text select arbitrary phone numbers, agent IDs, URLs, or provider settings.
- Configure Bolna's custom function URL to an allowlisted project endpoint; validate schemas and use an opaque run/execution ID. Add a shared secret/header if Bolna supports configurable function headers; separately confirm webhook authentication/signature options and verify authenticity before processing. Docs identify fixed Bolna webhook source IPs, but IP filtering alone should be defense-in-depth, not the sole validation mechanism. [Function calls](https://www.bolna.ai/docs/tool-calling/custom-function-calls) · [Post-call webhooks and polling](https://www.bolna.ai/docs/post-call/polling-call-status-webhooks)
- Treat execution webhook events as at-least-once: dedupe by execution ID and event/status, accept final offer data only from terminal `completed`/failed states, and ignore nonterminal repeats. Bolna says terminal payloads carry the final data and “completed” by itself does not prove a human answered; check `termination_reason` and positive `conversation_duration`. [Execution payload](https://www.bolna.ai/docs/post-call/execution-payload)

### Phase 3 — persistent async orchestration and negotiation

- Add `orchestration/live_runs.py` to own the run state machine: `intake_confirmed → calls_queued → collecting → completed | partial | no_offers | failed`.
- Add DB rows (likely in `db/database.py`) for `DemoRun` and `BuyerCallExecution`: run ID, farmer's confirmed listing, private floor, Telegram recipient, buyer IDs, Bolna execution IDs, status, structured extracted offer, timestamps, and webhook deduplication keys. Store credentials nowhere in the database. Avoid retaining audio unless explicitly needed; do not persist raw recordings by default.
- Validate intake and confirmation before starting any buyer call. Current listing fields provide crop, quantity, quality, village, floor, urgency, pickup; the requested **harvest date** should be added to `FarmerIntakeDraft`/listing only if needed for demo, rather than silently inventing it from the existing `harvest_age_days` fixture.
- Select only contacts from the static demo buyer allowlist. Submit calls with language, crop, quantity, quality, pickup area, and a run/buyer correlation ID. Do not expose the farmer's name/phone, Telegram ID, or private price floor to buyer calls.
- Run at most two calls concurrently on trial; queue a third. Gather post-call structured extractions and feed them through typed `BuyerReply`/`BuyerOffer` validation and existing `agents/live_market.py` constraints. If the custom-function bridge cannot be made reliable in Bolna, keep negotiation prompt strictly limited and treat its extracted offer as untrusted input; Python validates and ranks it, never letting the LLM itself decide the final winner or exceed the farmer floor.
- Compute the final ranked result with existing `agents/negotiation.py` and workflow functions. If no offer satisfies the floor or required fields, report no acceptable offer; never manufacture a fallback quote.

### Phase 4 — Telegram result and run status

- Add `notifications/telegram.py` with a small HTTP client for Bot API `sendMessage`; use `chat_id` from the already-paired demo configuration and format a concise message with buyer role/ID, quoted price per quintal, estimated costs/net, pickup/payment terms, and status. [Telegram `sendMessage`](https://core.telegram.org/bots/api#sendmessage)
- Add explicit labels: “AI demo”, “friend role-play buyer”, “simulated market data”, and “provisional quote; no sale or booking.” Redact phone numbers and avoid sending full transcripts in the result.
- Send one message per run after all calls finish or a bounded timeout occurs. For partial completion, clearly label results as partial and identify calls that did not connect. Persist delivery status and make Telegram sends idempotent so webhook retries do not send duplicate results.
- If Telegram cannot deliver, retain the result in the local run status/dashboard/log and provide the prepared result for a manually presented demo; do not silently mark delivery successful.

### Phase 5 — scripts, prompts, configuration and rehearsal

- Add local placeholders to `.env.example`, never real secrets. Add a Bolna server/provider selector in `telephony/server.py` or a dedicated app factory. Keep Twilio/KooKoo code paths separately selectable.
- Store the complete farmer and buyer agent prompt text under `prompts/` or versioned config, with matching copy in the Bolna dashboard. Prompts must say this is a demo, scope is crop-lot intake or provisional quote negotiation only, ask for clarification on uncertain fields, refuse unrelated requests, never reveal the floor/private details, never promise a transaction, and end after bounded rounds/time. The backend enforces numeric and state constraints even if the prompt fails.
- Document start command (expected to remain the existing `python -m telephony.server` after adding an explicit provider selection), database migration/setup, and secure public HTTPS webhook configuration. Exact environment names and commands should be finalized during implementation based on `telephony/settings.py` and current CLI conventions.
- Use Sarvam Saaras v4 transcription and Bulbul v4 Flash synthesis only after the Bolna UI/account confirms those models and language codes are offered for this agent. Bolna docs describe Sarvam STT language selection and code-switching; exposed languages/models can differ from Sarvam's standalone coverage. [Sarvam transcriber](https://www.bolna.ai/docs/sarvam-transcriber) · [Sarvam voice](https://www.bolna.ai/docs/sarvam-voice)

## Guardrails to make observable in the demo

1. Both farmer and buyer calls disclose that the agent is AI and the call is a supervised demo.
2. Farmer agent's only job is to collect and confirm crop, quantity, harvest timing, pickup location, and minimum acceptable price; it ends the intake after starting the run.
3. Buyer agent only discusses the one listed lot and a provisional offer. It has no tools for arbitrary calls, transfers, purchases, payments, messages, or external actions except the allowlisted quote submission.
4. Private floor stays in backend state. The tool returns only the next allowed utterance/action, never the floor itself.
5. Backend rejects malformed, missing, out-of-range, duplicate, or below-floor replies and caps negotiation rounds and duration. Keep at least the existing counter schedule's strictly-above-floor behavior, and explicitly accept/decline against the floor in final ranking.
6. No sale, booking, dispatch, payment, UPI/PIN/OTP, bank detail, or private farmer contact information can be exchanged or confirmed.
7. Outbound calls only go to the configured consenting demo contacts. No retries by default. Hard cap at 2 concurrent calls for a trial account and 3 total buyer numbers.
8. Treat buyer speech and farmer speech as untrusted input; prompt injection or an off-topic request returns a bounded redirect and ends the leg.

## Verification plan (for implementation; not run as part of this research)

- Unit-test Bolna request shaping, E.164 allowlisting, configuration validation, webhook schema parsing, execution/event idempotency, and terminal/nonterminal status handling.
- Test the async run state machine with fake Bolna and Telegram clients: intake confirmation → two concurrent calls → one repeated webhook → one failure/one completion → ranking → exactly one Telegram result.
- Test guardrails: floor never leaves backend context, below-floor offers rejected, no unauthorized phone destination, over-limit call rejected, unrelated request cannot start tools, no-offer result stays no-offer, timeout creates a partial result.
- Rehearse with the developer and two or three consenting friends on verified numbers: farmer inbound leg; farmer hangs up; friend calls arrive; friends follow a simple role card; result lands in Telegram. Repeat once with one friend not answering and once with one call returning an unacceptable quote.
- Before demo day, check provider balance, number reachable from the actual carrier, webhook endpoint healthy, Telegram bot chat paired, DB running, friends warned about caller ID/time, and a backup local simulation video ready.
- Only claim provider success after a real account call. Mocked tests validate our code but cannot prove number provisioning, KYC, carrier routing, audio quality, or provider webhook delivery.

## Risks, costs and provider questions

- **India number and KYC:** biggest go/no-go question. Ask whether Bolna itself supplies the number or requires Plivo/Vobiz credentials and business KYC. Plivo's official India page lists accepted business documents; approval eligibility for this team is unknown.
- **Trial cap:** public Bolna page states trial calls are limited to two simultaneous and verified numbers. Confirm account-specific caps, number verification, outbound caller ID, and whether the friend calls are permitted. Queueing calls is safer than assuming three-way concurrency.
- **Price:** published price is a combination of STT, LLM, TTS, per-minute carrier billing, and Bolna platform fee. Bolna docs currently state a flat $0.02/min platform charge; telephony and model charges are additional and account/provider dependent. Check dashboard estimate and account credits before demo; do not budget from the platform fee alone. [Bolna pricing](https://docs.bolna.ai/pricing)
- **Tool-driven hangup:** confirm the exact mechanism to end a buyer call when Python returns terminal action, and whether tool calls can fire on every negotiation turn.
- **Webhook integrity/retries:** confirm signature/header support and delivery retry policy. Build idempotency regardless.
- **Reachability:** confirm Bolna's assigned inbound number can be called from the operator's Indian mobile network; a shared outbound caller ID is not automatically an inbound number.
- **Language quality:** run actual Hindi/Marathi mixed speech on both STT and TTS paths; don't infer quality solely from a provider's language list.
- **Data retention:** ask retention and deletion behavior for recordings/transcripts. The plan stores minimal structured outputs only unless a demo need is established.
- **Regulatory/policy status:** this is a controlled demo with friends and explicit AI disclosure. Public platform claims do not substitute for account-specific compliance guidance for a public/production service.

## Proposed files

| Area | Add/change | Purpose |
|---|---|---|
| Bolna API | `telephony/bolna_client.py` | Async outbound calls, execution retrieval, error handling |
| Webhooks/functions | `telephony/bolna_routes.py` | Intake tool, buyer-turn tool, execution callbacks |
| Orchestration | `orchestration/live_runs.py` | Durable run state, bounded fan-out, ranking trigger |
| Persistence | `db/database.py` | Demo run and per-buyer execution tables |
| Telegram | `notifications/telegram.py` | Idempotent result delivery |
| Contact config | `data/demo_buyers.example.json` + `.env.example` | Safe demo contact setup without committed phone numbers |
| Prompts | `prompts/bolna_farmer.md`, `prompts/bolna_buyer.md` | Versioned bounded agent instructions |
| Startup | `telephony/settings.py`, `telephony/server.py` | Config validation and explicit Bolna app selection |
| Intake | `agents/intake.py`, `agents/models.py` | Confirmed fields, including harvest date if required |
| Docs | `README.md`, setup page | Account checklist and run/rehearsal steps |

### Implementation order

1. Complete Phase 0 account proof.
2. Add env/settings validation, safe contact allowlist, typed Bolna client, and durable run schema.
3. Implement farmer intake function and verify with Bolna's test/webcall mode before assigning the live number.
4. Implement one buyer call end-to-end with the tool-governed negotiation and terminal webhook.
5. Add bounded multi-buyer scheduling and ranking from actual structured reply fields.
6. Add Telegram delivery, duplicate suppression, status visibility, and failure message.
7. Rehearse the full demo and verify fallback path.

