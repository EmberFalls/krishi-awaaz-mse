# Bolna provider contracts

This file records the public Bolna contract used by the Exotel → backend → Bolna buyer-call demo. It is based on Bolna's public docs, not a live API call or a payload from this account. Provider behavior not explicitly established below is marked **unverified** and must be checked with a saved dashboard webhook sample before production use.

## Outbound call request and response

The backend calls `POST https://api.bolna.ai/call` with bearer authentication and JSON. The documented required fields are `agent_id` and E.164 `recipient_phone_number`; optional `from_phone_number` selects a purchased number. The context guide documents `user_data` as the object for custom prompt variables. The documented queued response contains `message`, `status: "queued"`, and `execution_id`.

The implementation sends those fields plus its demo context in `user_data`, and requires the returned status to be `queued` with a UUID execution ID. It validates the response without logging it.

Sources: [API quickstart](https://www.bolna.ai/docs/quickstarts/api), [dynamic variables and `user_data`](https://www.bolna.ai/docs/prompting/using-context).

## Fetching an execution

Bolna documents `GET https://api.bolna.ai/executions/{execution_id}` with `Authorization: Bearer <token>`. The response includes `id`, `agent_id`, `status`, `conversation_duration`, `termination_reason`, and `extracted_data` among other fields. The webhook handler uses the execution ID from the webhook to fetch this record, requires the returned `id` to match, requires the configured buyer agent ID, and trusts the fetched terminal data rather than extracted fields in the incoming webhook.

Source: [Get execution API](https://www.bolna.ai/docs/api-reference/executions/get_execution).

## Webhook payload and status values

Bolna says the webhook sends the execution payload, matching the Get Execution response, on status changes. Relevant documented fields include `id`, `agent_id`, `status`, `conversation_duration`, `termination_reason`, and `extracted_data`. Documented statuses include `scheduled`, `queued`, `rescheduled`, `initiated`, `ringing`, `in-progress`, `call-disconnected`, `completed`, `balance-low`, `busy`, `no-answer`, `canceled`, `failed`, `stopped`, and `error`. Treat `call-disconnected` as nonterminal; completed execution data is finalized later. Final failure statuses are also documented.

Webhook delivery retries after a non-200 response are **unverified** in the public docs reviewed. The service responds 503 for a callback that cannot yet be mapped or verified. The short local lookup retry handles the API-response persistence race; whether Bolna redelivers an unacknowledged callback must be verified in the account's webhook delivery health and a saved sample.

Sources: [Receive call updates by webhook](https://www.bolna.ai/docs/post-call/polling-call-status-webhooks), [execution payload reference](https://www.bolna.ai/docs/post-call/execution-payload), [Get execution API](https://www.bolna.ai/docs/api-reference/executions/get_execution).

Bolna's current extraction documentation describes `extracted_data` as category → extraction name → result object, with `subjective`, `objective`, `confidence`, validation, and status metadata. The backend accepts the legacy flat extraction shape and normalizes the documented nested shape by taking `objective` when present (otherwise `subjective`), discarding skipped fields, and using the lowest available per-field confidence for quote validation. Extraction names must match the `BuyerReply` field names configured in the agent. A saved account webhook sample is still needed to confirm this exact agent's output.

Source: [Using Extractions in the Bolna dashboard](https://www.bolna.ai/docs/prompting/using-extractions).

## Does `user_data` appear in the webhook?

Bolna documents `user_data` as custom variable input for a call. Its execution payload reference documents `context_details` as injected custom variable data and shows `context_details.recipient_data` for batch recipient data. It does **not** clearly guarantee that single-call `/call` `user_data` is echoed in a stable webhook field/shape. Exact echo behavior is therefore **unverified**.

The backend does not use `user_data` to match callbacks. It matches only on the persisted `execution_id`, fetched and validated against Bolna. If a callback arrives before the call API response is saved, the handler waits briefly for that DB mapping, then returns retryable 503; it never guesses a run. Do not add `run_id`/`middleman_id` fallback matching until a real webhook sample confirms its location and shape.

Sources: [dynamic variables and `user_data`](https://www.bolna.ai/docs/prompting/using-context), [execution payload reference](https://www.bolna.ai/docs/post-call/execution-payload).

## Custom webhook headers and IP allowlisting

Bolna's webhook setup documentation says the Extractions Tab's Webhook Configuration supports an **Add headers** option for custom headers. The backend uses `X-Bolna-Webhook-Token: Bearer <BOLNA_WEBHOOK_TOKEN>` as its primary authentication mechanism. The same page documents Bolna webhook source IPs `13.203.39.153`, `13.126.9.249`, and `13.202.133.53`. The optional `BOLNA_WEBHOOK_ALLOWED_IPS` setting permits these IPs as an alternate auth path when the custom header is unavailable. Configure it only with the current official list; source-IP auth depends on the app seeing the original peer IP (do not trust arbitrary forwarded headers).

Source: [Bolna webhook setup and IP whitelist](https://www.bolna.ai/docs/post-call/polling-call-status-webhooks).

## Exotel request contract

This repo defines the Exotel action body in `FarmerListingInput`: `call_sid`, `crop`, `quantity_quintal`, `minimum_price_per_quintal`, `village`, `quality_grade`, `harvest_date`, and `pickup_preferred`. It requires an Authorization bearer token for both the normal action and the safe integration-test sentinel. Exotel's ability to submit authenticated JSON, expose the action response, and provide a stable call/session ID are **unverified** until checked in the actual account and recorded as a sample.
