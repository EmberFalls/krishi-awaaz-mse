# Krishi Awaaz — Project Memory

## Goal
A farmer calls an AI agent to describe produce for sale. The agent gathers crop, quantity, location, quality/readiness, timing, and target price; contacts middlemen; compares offers; then reports options to the farmer by message/Telegram. For the professor demo, clearly label any simulated buyer/offers.

## Current setup and confirmed status (2026-11-01)
- Intended hybrid: Exotel handles the farmer's inbound call; Bolna calls consenting friends acting as buyers for negotiation. The farmer listing is passed as structured data over HTTPS, not as bridged call audio.
- Exotel Voice Agent: **Krishi Awaaz Bot**. App flow: **Krishi-Awaaz-Bot-voicebot-flow**.
- The user reports the call finally connected and the AI understood their requirement. This confirms basic inbound voice and requirement understanding only.
- Code now exposes `/integrations/exotel/start-demo` to hand a confirmed listing to the existing Bolna buyer-call workflow. That workflow persists runs, schedules allowlisted calls, validates/ranks extracted offers, and sends a result to Telegram.
- The Exotel tool/action, Bolna agents/account, buyer allowlist, database, public HTTPS endpoint, execution webhook, and Telegram still need configuration and live rehearsal. No end-to-end hybrid run is confirmed yet.
- Exotel call logs confirmed one inbound session connected to the VoiceBot for 143 seconds. Exotel showed no recording; its displayed transcription was routing/websocket events, not the conversation or extracted farm details.
- A fresh Exotel account showed 500 credits and a verified number. An earlier flow attachment remained at 0%; check current Exotel number-to-flow assignment and call logs if needed.
- Earlier “busy”, network congestion, and blank reports refer to a previous setup and may be stale. Diagnose from current account, number, flow, and call logs.

## Recovered integration decision history
- Original demo is a supervised 10–15 minute college/professor demo: Parth acts as farmer; consenting friends role-play middlemen; the system gathers a crop lot, calls buyers, collects terms, compares net returns including transport/logistics, and sends a ranked result by Telegram/message. Keep scope small (one scenario, 2–3 friends), real calls if account access permits, with local simulation as fallback.
- Original options brief compared: (1) managed Bolna; (2) Exotel/Plivo plus own Pipecat/LiveKit voice stack; (3) Vapi/Retell over an Indian SIP trunk; (4) Twilio trial with a US number; (5) browser/callback/missed-call demo. Initial recommendation was Bolna for low setup effort, with KooKoo shared-line inbound as fallback. The then-current repo already had KooKoo/Twilio recorded-turn inbound but simulated buyers only.
- Bolna's India number purchase flow offered Plivo or Vobiz; screenshots showed Plivo compliance/KYC unavailable and Vobiz also blocked on KYC. A US (+1) number was listed at $5/month and required a $10 wallet minimum in the UI. Bolna support had not confirmed inbound reachability from Indian phones or how to verify friend numbers. Trial rules were reported as verified outbound numbers and at most two simultaneous calls. Do not treat old prices/trial terms as current without checking.
- KooKoo account screenshots showed no dedicated numbers and outbound disabled; a shared developer line/PIN might exist but access was never confirmed. Exotel was then selected under time pressure. Its direct voice-agent flow was configured, and the later call log confirmed a successful 143-second VoiceBot connection. That log had no audio recording and only routing/websocket event text.
- Exotel-to-Bolna means structured HTTP handoff after farmer confirmation, not transferring/bridging the audio. The currently added `/integrations/exotel/start-demo` endpoint accepts the same schema as Bolna's intake tool and starts the Bolna buyer-call pipeline. The Exotel agent still must be configured to call it; account-side HTTP/custom-function support is unverified. This hybrid does not speak the result back through Exotel; it sends the result to the configured Telegram chat.

## Current code behavior and boundaries
- The base brain is Python 3.11+ with typed models and deterministic synthetic-market scenarios. Separate Bolna orchestration calls the Bolna outbound API per allowlisted friend, runs up to two at once (max three configured), stores runs/execution IDs in PostgreSQL, processes terminal webhooks idempotently, validates completed extracted buyer quotes and ranks them in Python, then sends one result to the configured Telegram chat.
- Farmer handoff requires confirmed crop (configured scenario currently onion), quantity in quintals, minimum price per quintal, village, quality grade, harvest date, pickup preference, and stable inbound `call_sid`. It is authenticated by `BOLNA_TOOL_TOKEN`. `BOLNA_FARMER_AGENT_ID` is optional for Exotel intake; `BOLNA_BUYER_AGENT_ID` is required.
- Buyer agent prompts handle the spoken role-play/counters; Python does not approve each spoken sentence turn-by-turn. Python keeps the farmer's minimum price out of buyer context and rejects incomplete, non-firm, low-confidence, or invalid extracted quotes. Calls are only to explicit consenting-friend allowlist entries. Demo fixtures and quotes must be labeled simulated/provisional; no sale is accepted or booked.
- Run/status, database persistence, call dispatch, Telegram delivery, and failure recovery code exist. They are not proof that Bolna account settings or live calls work. The result is Telegram-only today; no SMS/WhatsApp delivery or Exotel spoken-result callback is implemented.
- The latest code handoff and documentation edits were not exercised with a Bolna/Exotel account or automated tests. Do not claim the hybrid is end-to-end complete until one farmer call triggers friend calls, validated offers, and a delivered Telegram result. No secrets, PINs, or credentials belong in this memory.

## Agent scope and safety
- Stay focused on crop-selling intake and offer negotiation; redirect unrelated requests.
- State that this is an AI demo; clearly identify simulated offers.
- Never invent buyer replies, prices, or availability. If no real offer is obtained, say so.
- Confirm crop details and any offer terms; do not accept or commit to a sale without the farmer’s explicit approval.
- Handle unclear speech, language mismatch, noise, silence, call drops, unavailable buyers, refusals, conflicting offers, and message-delivery failures by asking a brief clarification, reporting the limitation, or offering a safe retry.

## Working preferences
Use simple, direct language and guide the user one step at a time. Avoid repeating questions already answered. Never store API keys, passwords, PINs, or other secrets in this file.
