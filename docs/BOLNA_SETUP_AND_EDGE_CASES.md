# Bolna demo setup and operating guide

This guide is for the supervised college demo: a farmer confirms an onion listing, the system calls consenting friends acting as buyers, and a Telegram message reports any complete provisional quotes. The farmer can call a Bolna number directly, or the existing Exotel farmer agent can submit the confirmed listing to this backend. The number and market records are for a demo; this does not make a sale.

## What is implemented

- A Bolna inbound tool starts one durable run after the farmer confirms the listing.
- Buyer calls go only to phone numbers explicitly listed in `BOLNA_DEMO_BUYERS` and matching the scenario's buyer IDs. No farmer phone number, name, or price floor is sent to a buyer agent.
- At most two buyer calls are active at once. A third friend waits in the queue. Bolna API failures, no-answer, busy, missing callbacks, and incomplete quotes are recorded rather than presented as offers.
- The backend accepts only complete, firm, high-confidence quotes. It computes costs and ranking itself and excludes offers below the farmer's floor from the recommendation.
- A final status/result is stored in PostgreSQL and sent to the configured Telegram chat.

## Use Exotel for farmer intake and Bolna for buyer calls

The Python app now accepts the same confirmed listing at either `POST /integrations/bolna/start-demo` or `POST /integrations/exotel/start-demo`. Both paths start the same allowlisted Bolna buyer-call workflow. The Exotel route is an HTTP handoff for structured intake; it does not carry the Exotel call audio or transcript into Bolna.

Configure the Exotel farmer agent to call `https://<public-host>/integrations/exotel/start-demo` once the farmer has confirmed all fields. Send JSON with `call_sid` (a stable Exotel call reference), `crop`, `quantity_quintal`, `minimum_price_per_quintal`, `village`, `quality_grade`, `harvest_date` (`YYYY-MM-DD`), and `pickup_preferred`. Send `Authorization: Bearer <BOLNA_TOOL_TOKEN>` and `Content-Type: application/json`. The request contract and example farmer instructions are in [exotel_farmer_handoff.md](../prompts/exotel_farmer_handoff.md).

For Exotel's required API integration test, use the exact sentinel `call_sid` value `exotel-integration-test` and otherwise valid demo listing values. The endpoint validates the listing and returns `status: validated` without storing data or placing calls. The sentinel is recognized only on the Exotel route; real farmer calls must use Exotel's actual stable call reference and the bearer token.

For this hybrid setup, use the Bolna buyer agent and skip the Bolna farmer-number assignment steps below. `BOLNA_FARMER_AGENT_ID` can be left blank; the app no longer requires it. The Exotel agent must support an authenticated HTTP/custom-function call. If it does not, the Exotel-side tool/bridge still needs to be configured before this route can receive a listing.

The Exotel agent must have a way to make an authenticated HTTP/custom-function request. If its current Voice Agent configuration does not support that, this endpoint alone cannot connect the systems; configure an Exotel-supported webhook/tool or add a small intermediary that can receive the agent's confirmed fields and call this endpoint. Keep `BOLNA_TOOL_TOKEN` private and set the same value in the Exotel tool configuration and app environment.

The response includes a `run_id`; `started` means the run was durably saved and background dispatch began, and `already_started` means the same call reference already has a run. Calls may still be pending or fail to dispatch. The result is delivered to the configured Telegram chat after buyer calls finish or the five-minute run deadline expires. This handoff does not currently speak the buyer result back into the Exotel call.

**Important limit:** the buyer agent's conversation and three-counter limit are set by its prompt in Bolna. This integration does not listen to and approve every sentence or choose every spoken counter in Python. The backend does enforce the destination allowlist, protects the floor by never sending it to the buyer agent, and rejects unsafe/incomplete results at extraction and ranking time. Keep the demo supervised and use role-play friends only.

## After purchasing the number

1. **Check the purchased number.** Your screenshot showed the US number at **$5/month**, renewing automatically until deleted. Confirm it supports inbound voice. Allow up to three minutes after purchase for activation. Do not enable Truecaller verification or impression billing.
2. **Check trial limits.** Bolna displays that trial outbound calls are limited to verified phone numbers. Add and verify each friend's number in Bolna if the dashboard requires it. Keep the demo to two simultaneous calls. A bought number alone does not remove trial outbound restrictions or guarantee calls to unverified people.
3. **Make the farmer agent.** Create a Hindi/English (and Marathi if the account supports it) inbound agent. Use `prompts/bolna_farmer_intake.md`. Configure its custom function from `prompts/bolna_farmer_function.example.json`: method POST, endpoint `/integrations/bolna/start-demo`, header `Authorization: Bearer <BOLNA_TOOL_TOKEN>`, and the function parameters exactly as shown. Define or pass Bolna's `call_sid` context variable as the `call_sid` field. Save and copy the agent ID.
4. **Assign the number.** In Bolna Agent Studio, open the farmer intake agent → Calling → enable inbound calling → select the purchased number → save. This makes the agent answer calls that reach the number; verify from the actual Indian carrier/network you will use in the presentation.
5. **Make the buyer agent.** Create an outbound-capable agent using `prompts/bolna_buyer_negotiation.md`. Configure it to receive the provided `user_data` context fields. In Extractions, define these exact keys and types: `price_per_quintal` number; `pickup_available` boolean; `farmer_transport_cost_total` number or null; `handling_cost_total` number; `payment_delay_days` integer; `confirms_quantity_and_grade` boolean; `accepts_agent_counter` boolean; `firm_quote` boolean; `confidence` number from 0 to 1; `intent` string limited to `offer_terms`, `clarify_terms`, `off_topic`, `requests_private_information`, `requests_binding_commitment`, `unclear`. Missing/unclear terms must be empty/null, never guessed. Copy the buyer agent ID.
6. **Point both agents to the app.** Run the app on a computer/server with PostgreSQL and expose it using a stable public HTTPS URL. A temporary tunnel is fine for rehearsal, but keep it running. Set the function URL to `https://<public-host>/integrations/bolna/start-demo`. In the buyer agent's Extractions webhook, use `https://<public-host>/webhooks/bolna/executions`, add header `X-Bolna-Webhook-Token: Bearer <BOLNA_WEBHOOK_TOKEN>`, and send all execution status updates. Bolna can send repeated updates; the backend ignores non-final status updates, fetches the execution record for terminal updates, and handles repeats idempotently. Public docs do not confirm retry behavior after non-200 webhook responses, so callback redelivery is unverified; check Bolna's webhook delivery health during rehearsal.
7. **Set up Telegram.** Create a Telegram bot with BotFather, open its chat from the account that should receive demo results, and send `/start`. Set the bot token and that chat's numeric chat ID. Telegram bots cannot initiate a private chat until the user starts them.
8. **Configure local environment.** Copy `.env.example` to `.env` (never commit secrets). Set:

   ```dotenv
   VOICE_PROVIDER=bolna
   DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DB
   VOICE_PUBLIC_BASE_URL=https://<public-host>
   VOICE_SCENARIO_ID=nashik-onion-001
   BOLNA_API_KEY=<Bolna API key>
   BOLNA_FARMER_AGENT_ID=<farmer agent id, only for direct Bolna farmer intake>
   BOLNA_BUYER_AGENT_ID=<buyer agent id>
   BOLNA_OUTBOUND_FROM_NUMBER=+1... # optional; use the purchased number if Bolna lets your account use it for outbound
   BOLNA_TOOL_TOKEN=<random secret, 24+ characters>
   BOLNA_WEBHOOK_TOKEN=<different random secret, 24+ characters>
   BOLNA_DEMO_BUYERS=middleman-vilas-patil=+1...,middleman-rafiq-shaikh=+1...
   BOLNA_MAX_CONCURRENT_CALLS=2
   TELEGRAM_BOT_TOKEN=<bot token>
   TELEGRAM_CHAT_ID=<chat id>
   ```

   Use only friends who agreed to take the role-play calls. Phone numbers must include `+` and country code. There can be at most three configured friends. The current scenario only accepts onion, so keep `VOICE_SCENARIO_ID=nashik-onion-001`.
9. **Start the service.** Start PostgreSQL, install the project's `voice` dependency group, then load `.env` into your shell and run `python -m telephony.server` from the repository (for zsh: `set -a; source .env; set +a`). The app creates the required tables and seeds the scenario when it starts. Use **one server worker** for this demo. The app logs a warning if `BOLNA_WORKERS`, `WEB_CONCURRENCY`, or `UVICORN_WORKERS` is greater than one because call limiting is process-local. Check `GET /healthz`; it should say `status: ok` and show the configured buyer count. Keep the app and HTTPS tunnel running.
10. **Do a short rehearsal.** First call the farmer number yourself. Use a clear positive quantity, harvest date, village, grade, floor, and pickup preference; correct any misheard field and confirm the read-back. Then answer the buyer call as a friend and state a firm price per quintal, whether you accept the full lot/grade, pickup, all deductions, and payment timing. Check Telegram for the result. Test one no-answer or incomplete quote before the professor demo.
11. **After the demo.** Delete/unsubscribe the US number in Bolna if you no longer need it so the monthly renewal stops. Remove the friends' numbers/secrets from the local environment and rotate exposed tokens. Do not enable Truecaller.

## Expected behavior for edge cases

| Situation | Expected behavior |
|---|---|
| Farmer calls before the number is assigned, or number is not reachable | The call will not reach the agent. Finish Bolna inbound assignment and test from the actual carrier. |
| Trial blocks an outbound friend call | That call is recorded as failed; remaining allowlisted calls proceed. Verify the friend in Bolna or add funds/upgrade only if required by the account. |
| Bolna says the newly bought caller ID is still activating | Wait up to three minutes after purchase, then rehearse again. This version records an API rejection as a failed buyer call; it does not automatically retry a paid call. |
| Friend does not answer, is busy, declines, or voicemail answers | No offer is created for that friend. Other calls continue; final Telegram message can be partial or say no complete offer. |
| Buyer gives a price but omits unit, pickup, deductions, payment timing, full quantity/grade acceptance, or firmness | Quote is rejected; it is not ranked or reported as an offer. |
| Buyer quote is below farmer's minimum | It cannot be recommended. The floor is kept in backend state and is not passed to buyer agent context. |
| Buyer or farmer gives unclear number/date/unit, wrong crop, future harvest date, or date over 10 years old | Intake tool rejects it; agent should clarify and reconfirm instead of guessing. Current demo supports the configured onion scenario only. |
| Farmer repeats the tool call or Bolna retries it | Inbound Bolna call ID is an idempotency key; the backend returns the already-created run rather than starting another set of calls. |
| App restarts with calls still pending | The recovery loop redispatches durable pending calls after startup, respecting the run deadline. A process crash after the provider accepts a call but before its execution ID is stored remains an ambiguous dispatch; inspect Bolna Call History before starting another run. |
| Bolna sends non-final or duplicate webhook updates | Non-final updates are acknowledged without finalizing. Duplicate terminal updates do not replace a completed result. |
| Webhook arrives before the API execution ID is saved | Endpoint returns retryable 503 and never guesses the run. Bolna redelivery after a non-200 response is unverified; periodic execution-ID recovery handles callbacks that were already mapped to a placed call. |
| Bolna never sends a final callback | Every 20 seconds, recovery fetches unresolved execution IDs and processes verified terminal responses through the same result-storage/finalization path as webhooks. At the five-minute run deadline it fetches again; a still-active execution or a fetch that exhausts three attempts is marked timed out, then the run is finalized with any verified offers. Fetch failures never create offers. |
| PostgreSQL or app is temporarily down | Bolna tool/webhook requests fail visibly; restore the service and repeat the intake/rehearsal. Run one app worker so in-process locks and recovery don't compete. |
| App crashes after Bolna accepts a call but before its execution ID is saved | That call may still reach the friend, while the backend has no execution ID to fetch or safely match to the run. It will not redispatch a `launching` call after restart. Check Bolna Call History and the friend's call before manually restarting. |
| Telegram bot has not been started, chat ID is wrong, or Telegram is unavailable | Result remains stored with notification failure status; fix the pairing/config and inspect the run endpoint. A notification retry can be triggered by replaying a terminal webhook after the fix. |
| App stops while sending a Telegram result | Notification delivery is at least once. The database atomically claims each send and stores Telegram's `message_id` when returned. The recovery loop retries a send left in progress for over two minutes; if Telegram accepted it before the app stored success, the recipient could get a duplicate message. |
| Caller asks for unrelated advice, private data, OTP/UPI/bank details, arbitrary calls, or a sale/booking | Prompts instruct the agents to refuse, redirect once, and end if persistent. No such action exists as a backend tool. Stop the demo call if an agent continues out of scope. |
| Friends or market fixtures are mistaken for real traders/prices | Both agents and the Telegram message disclose the role-play/demo status; introduce the demo to the professor as synthetic. |

## Troubleshooting checklist

- `GET /healthz` shows missing configuration: complete the listed `.env` values and restart.
- `No configured demo buyers match this scenario`: use one of the three scenario IDs listed in `.env.example` and an E.164 number for each.
- Tool returns unauthorized: the Bolna custom function's bearer token must match `BOLNA_TOOL_TOKEN` exactly.
- Webhook returns unauthorized: configure the exact `X-Bolna-Webhook-Token` header with the other secret.
- Buyer call is blocked: check account balance, trial verified-number list, and that the friends' numbers are reachable.
- Run finishes but Telegram does not arrive: confirm `/start`, chat ID, bot token, and that the server has outbound HTTPS access.
- If you change the public tunnel URL, update both Bolna's function URL and webhook URL.

## Pre-demo checklist

These checks require the Exotel and Bolna dashboards or the intended devices; repository tests cannot verify them:

- Confirm the Exotel voice agent supports an authenticated HTTPS action and identify the stable call-ID variable it sends as `call_sid`.
- Confirm Bolna's webhook custom-header setting works with `X-Bolna-Webhook-Token`, or configure the current official Bolna source IP allowlist in `BOLNA_WEBHOOK_ALLOWED_IPS`.
- Verify each configured buyer phone is an explicitly consenting friend, is in Bolna's trial verified-number list if required, and maps to a scenario buyer ID.
- Send `/start` to the Telegram bot from the destination account and verify the configured chat pairing.
- Confirm the app and webhook endpoints use a reachable public HTTPS URL and that the Exotel/Bolna dashboards point to that URL.
- Confirm the server is running one worker; concurrency limiting is process-local.
- Rehearse one completed quote and one no-answer/incomplete quote before the presentation.

## Offline local smoke checks

The smoke script calls only localhost and uses the fixed dummy tool token `smoke-test-tool-token-not-secret`. Start the app against a throwaway database with `SMOKE_TEST_MODE=1`; that environment-only mode clears provider clients and buyer configuration and refuses real-looking Bolna or Telegram credentials. Then run:

```sh
SMOKE_TEST_MODE=1 \
DATABASE_URL='postgresql+psycopg://krishi:krishi@localhost:5433/krishi_test' \
SMOKE_BASE_URL='http://127.0.0.1:8000' \
python3 scripts/smoke_local.py
```

The script prints a PASS/FAIL line for health, sentinel validation with no run row, missing/wrong-token rejection, unsupported crop, whitespace village, and future harvest date. It refuses non-local base URLs and real-looking provider credentials.

## Optional PostgreSQL integration tests

They are excluded from the default suite. A throwaway local container can be started with:

```sh
docker run --rm --name krishi-awaaz-test-pg \
  -e POSTGRES_USER=krishi -e POSTGRES_PASSWORD=krishi \
  -e POSTGRES_DB=krishi_test -p 5433:5432 -d postgres:16
```

Then run `RUN_POSTGRES_TESTS=1 DATABASE_URL='postgresql+psycopg://krishi:krishi@localhost:5433/krishi_test' pytest -q tests/test_postgres_integration.py`. Tests create and remove their own random schema; use a disposable database regardless. Stop the container with `docker stop krishi-awaaz-test-pg` when finished.
