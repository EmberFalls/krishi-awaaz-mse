# Krishi Awaaz voice demo — handoff

## Demo goal
A farmer calls the demo number. The AI gathers crop-sale details, calls friends who role-play buyers/middlemen, negotiates or compares offers, then reports the best result to the farmer by SMS/Telegram if configured. This is a professor demo, not a real marketplace.

## User preferences
- Give simple, direct, sequential instructions.
- Move quickly; avoid repeated memory summaries.
- Guide one small setup step at a time when the user is in Exotel.

## Current setup and known facts
- We considered Bolna, but India number/KYC/trial uncertainty led to a pivot to Exotel.
- The first Exotel account had congestion/busy/ring-no-answer symptoms and blank call reports. A number also appeared to have an unrelated Truecaller label. Do not assume this was caused by the bot, and do not delete/rebuy numbers without a reason.
- User created a fresh Exotel account using another phone number and completed verification. A screenshot showed the account ON, 500 credits, and a Free trial banner. Trial calling permissions still need an actual test.
- Fresh account showed a trial ExoPhone and a custom app named `Krishi-Awaaz-Bot-voicebot-flow` (App ID 1372573). A separate `legit4 Landing Flow` also existed. Keep these account-specific facts distinct from the earlier account.
- Fresh voicebot endpoint was entered in the Voicebot applet. Do not copy endpoints, phone numbers, PINs, API credentials, or other secrets into this note.
- Basic app flow was saved as Call Start → Voicebot → Hangup. Number-to-flow mapping showed 0% for a long time; later screenshot showed the number associated with `Krishi-Awaaz-Bot-voicebot-flow`. Confirm the mapping again in Exotel before relying on it.
- Agent is named `Krishi Awaaz Bot`. Earlier configuration showed Gemma4-Gateway-Exotel, English and Hindi, Mishka voice, and crop-selling intent. Greeting states it is a demo and buyer offers are simulated. The user reported one successful conversation where the agent understood their requirement.
- The active/traffic version must be checked: an earlier screenshot showed v1 Live at 100% and v2 Paused at 0%. Do not assume edits in a paused version are serving live calls.
- SMS/Telegram delivery has not been confirmed. Never claim the farmer received a message unless that channel is configured and tested. For a demo fallback, have the agent speak the result or show it on screen.

## Next actions
1. In Exotel My Numbers, verify the fresh trial number is assigned to `Krishi-Awaaz-Bot-voicebot-flow`; refresh and check the Installed App/flow column.
2. Confirm the app's Voicebot applet has the current agent endpoint and the flow ends correctly. Confirm the intended agent version is receiving traffic in Rollout.
3. Make one inbound test call from a non-registered phone. Speak a simple crop-sale request; check that the bot answers, understands, and asks for missing details.
4. Check Exotel Call Logs/report after the call. Use a narrow time range and clear filters. Inbox is for messages/voicemail and may not show call records. If logs remain empty, note the call time and ask Exotel support to check the trial number and routing.
5. Separately test an outbound call to a friend who has agreed to role-play a buyer. Trial accounts may restrict outbound calls or destinations; verify with one test before promising the full demo.
6. Add and test SMS/Telegram only if time permits; otherwise use the spoken/on-screen result fallback.

## Agent scope and safety rules
- Handle only crop selling and arranging a demo buyer conversation. For unrelated requests, politely say it can only help with the crop-sale demo.
- Ask for crop/variety, quantity and unit, quality/grade, location, harvest/readiness date, farmer's expected or minimum price, preferred language, and callback/notification choice. Repeat key details for confirmation.
- Call only pre-approved, consenting friends acting as buyers. Identify the agent as AI and explain the interaction is a demo/simulation.
- Never invent buyer offers, market prices, availability, or a completed sale. Do not guarantee a sale or commit the farmer to a price, payment, transport, or contract. Present offers as role-play results and ask the farmer to decide.
- If the farmer has not given a minimum price, do not invent one. If details are unclear, ask again; if still unclear, stop and report what is missing.
- Respect refusal or requests to stop. Do not expose one person's private details to another. Do not leave crop, phone, or price details in voicemail.
- Keep attempts bounded. For busy, no-answer, voicemail, or failed calls, report that outcome accurately; do not repeatedly redial without permission.
- If messaging fails, say it was not sent and provide the result by the available demo fallback.

## Edge cases to rehearse
- Farmer gives incomplete, conflicting, or changing crop details.
- Hindi/English switching, accent, background noise, silence, interruption, or speech recognition errors.
- Caller is not the farmer, refuses consent, asks to stop, or goes off-topic.
- Buyer is busy, does not answer, reaches voicemail, refuses, gives a counteroffer, or offers below the farmer's minimum.
- Buyers give inconsistent terms or an offer is missing quantity, pickup, payment, or timing details.
- Trial plan blocks calls, number says busy/congestion, flow assignment stalls, call drops, or logs arrive late.
- SMS/Telegram delivery fails or destination is invalid.
- For every failure, be transparent, preserve the last confirmed facts, avoid claiming success, and offer a safe next step.

## Credentials and privacy
Never put Exotel PINs, API keys, full phone numbers, or secret endpoints in chat notes, screenshots shared publicly, or source control. Store credentials only in the project's local environment/configuration as appropriate.
