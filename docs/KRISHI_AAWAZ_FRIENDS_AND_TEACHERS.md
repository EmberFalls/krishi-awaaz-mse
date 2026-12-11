# Krishi Awaaz — Friends and Teachers’ Explainer

This is a short companion to [the complete project guide](KRISHI_AAWAZ_COMPLETE_PROJECT_GUIDE.md). It explains the idea without requiring the reader to know software architecture.

## The problem

A farmer may have several possible buyers, but comparing them takes time. A buyer may quote a high price while asking the farmer to pay for transport, accept deductions, or wait for payment. A farmer may not know which nearby market or trader handles their crop and lot size.

## The idea

Krishi Awaaz lets a farmer explain a crop lot by phone in a familiar language. It organizes the details, finds suitable buyer options, asks several buyers for comparable terms, estimates costs, ranks the offers, and sends a short result to the farmer on Telegram. The farmer remains in charge of the decision.

### Example

Imagine a farmer has 40 quintals of onions. One trader offers ₹1,600 per quintal but the farmer must pay ₹8,000 for transport. Another offers ₹1,550 per quintal and picks up the onions. Before other deductions, the totals are:

| Option | Price × quantity | Transport paid by farmer | Estimated amount before other deductions |
|---|---:|---:|---:|
| Trader A | ₹64,000 | ₹8,000 | ₹56,000 |
| Trader B | ₹62,000 | ₹0 | ₹62,000 |

The second option has a lower quoted price but a higher estimated amount after transport. The system should also show payment timing, other deductions, reliability information and uncertainty, instead of hiding them inside one score.

## How one request moves through the project

1. The farmer calls and gives permission to continue.
2. The intake agent asks about crop, quantity, quality, location, timing, minimum price and pickup.
3. The system repeats the details back so the farmer can correct them.
4. The backend looks for matching nearby markets and suitable traders.
5. It asks eligible traders for price and terms, with several calls happening at the same time when capacity allows.
6. The backend checks each response and estimates net amounts after costs.
7. The system sends the farmer a ranked list on Telegram.
8. The farmer decides whether to contact a trader. A computer-generated recommendation is not a sale agreement.

## What is built and what is still an assumption?

The repository contains working Python code for a simulated farmer-to-buyer workflow, multilingual example conversations, typed data validation, deterministic offer calculations, PostgreSQL persistence, speech-provider adapters, phone webhook foundations, a Bolna buyer-call demo path, and a Telegram message sender.

The complete vision assumes live APMC/trader discovery, real trader availability, route-based transport estimates, and many farmers calling many traders concurrently. Those production features need real data agreements, verified trader contacts, transport pricing, a durable job system, field testing and operations work. The current buyer examples and market prices are fictional fixtures. The live provider paths require accounts, credentials and rehearsal.

## What does AI do here?

“Agent” means a software component with a specific job, such as collecting details or asking a trader for a quote. The current core does not use a large language model to decide which offer wins. It uses explicit Python rules and calculations, which are easier to inspect. Sarvam speech adapters are present for speech recognition and speech generation. The Bolna demo can run an externally configured buyer agent; its exact underlying model depends on the Bolna account setup and is not fixed in this repository.

## Technology in everyday terms

- **Python** runs the application and its rules.
- **FastAPI** receives messages from phone and agent providers.
- **Sarvam AI** adapters turn recorded speech into text and text into speech.
- **Bolna** can place the demo's buyer calls and return extracted quote details.
- **PostgreSQL** stores requests, offers, call events and delivery status.
- **Telegram Bot API** sends the result message.
- **Docker Compose** starts a local PostgreSQL database for development.

The system does not currently connect to a live APMC trader registry, live transport marketplace, payment service, or live market-price feed.

## Important safeguards

- The farmer should confirm the listing before buyer calls begin.
- Each buyer should hear only the information needed to quote; the farmer's private minimum price should not be shared.
- Unknown costs or unclear buyer terms should be shown as unknown, not guessed.
- The farmer must make the final decision and confirm all terms directly.
- Phone numbers, voice recordings and transcripts need consent, access controls and deletion rules.
- If no suitable offer is found, the system should say that clearly.

## A 30-second presentation

“Krishi Awaaz is a voice-first assistant that helps farmers compare crop buyers. A farmer describes a lot in their language, the system checks which buyers match, asks them for price and delivery terms, estimates what remains after costs, and sends the options to the farmer on Telegram. Our current code demonstrates the workflow with simulated market data and has foundations for phone, speech, buyer-call and Telegram integrations. Live trader discovery and large-scale operation are the next steps. The system provides recommendations; the farmer always decides.”

## Questions teachers may ask

**Does the highest price always win?**  
No. Transport, handling, payment delay, reliability and uncertainty affect the comparison.

**Does the system sell the crop automatically?**  
No. Offers are provisional. The farmer chooses and confirms any real transaction.

**Are the traders and prices in the demo real?**  
No. The repository's scenarios are fictional test data.

**Which AI model makes the decision?**  
No LLM makes the current core ranking decision. The code uses deterministic rules. The configured model behind an external Bolna agent must be checked in that provider account.

**Can it already handle many farmers and calls at once?**  
The target design supports that goal, but the checked-in demo has small concurrency limits. Production requires durable queues and shared rate limits.

**What makes the project useful?**  
It makes buyer terms easier to compare by showing estimated net value and the assumptions behind it, while leaving the decision with the farmer.
