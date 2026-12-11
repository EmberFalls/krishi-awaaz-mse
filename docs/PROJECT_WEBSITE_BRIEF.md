# Krishi Awaaz — project and website design brief

This document gives a product-level description of Krishi Awaaz for designing its website. It combines the intended purpose with what the repository currently implements. Treat anything labeled **prototype**, **simulated**, or **needs verification** accordingly in public-facing copy.

## 1. Project at a glance

**Krishi Awaaz** is a voice-first agricultural market-assistance prototype. Its goal is to help a farmer describe a crop lot in a familiar language, compare possible selling terms, and understand a provisional recommendation before deciding what to do.

The project explores a simple idea: a farmer should be able to speak the details of a crop sale instead of navigating a complex form, then see more than just the headline price. A useful comparison can include quantity, buyer capacity, pickup, transport and handling costs, payment timing, and reliability assumptions.

The current repository is a supervised demo and research prototype. It is **not a production marketplace**, does not have verified live market feeds, and does not complete or book a sale.

### Short description

> Krishi Awaaz explores how multilingual voice AI can help farmers describe a crop lot and compare provisional selling options using transparent terms—not price alone.

### Suggested tagline

> Speak about your harvest. Compare the terms. Decide with clarity.

Use the tagline as a design direction, not as a claim that the current prototype is available to farmers or provides verified live-market advice.

## 2. The problem the project explores

Farmers may have to make selling decisions while facing fragmented price information, different buyer terms, transport costs, payment delays, and language or digital-access barriers. Comparing two offers can be difficult when one buyer quotes a price but leaves other conditions unclear.

Krishi Awaaz is designed to explore whether a conversational, voice-first interface can make it easier to:

- state crop, quantity, location, quality, readiness, and sale preferences conversationally;
- compare potential outlets after likely costs and terms are considered;
- identify missing or unclear details before presenting a comparison; and
- give the farmer an understandable summary while leaving the decision with them.

These are the project's design goals. The code and scenarios do not establish that the system has improved farmer prices, income, bargaining power, or access to markets.

## 3. Who the project is for

### Intended primary user

An Indian farmer who wants to describe a crop lot by voice, preferably in a familiar language, and review possible selling terms in a clear format.

### Current demo participants

- A student or presenter acting as the farmer.
- Consenting friends who may role-play buyers in the Exotel-to-Bolna demo.
- A reviewer, teacher, or project collaborator observing the workflow.

The demo's configured buyer calls go only to explicitly allowlisted participants. They should be described as role-play calls, not a network of real traders.

### Website audience

The website can explain the idea to farmers, educators, potential collaborators, and reviewers. The repository does not currently include a farmer sign-up, account system, public dashboard, or self-serve marketplace; avoid designing copy that implies those services already exist.

## 4. How the product is intended to work

1. **The farmer describes a lot.** The system gathers crop and variety, quantity, village, grade or quality, harvest timing, minimum acceptable price, and pickup preference.
2. **The details are confirmed.** Missing or unclear information should trigger a clarification instead of a guess.
3. **Possible outlets are compared.** The prototype evaluates synthetic market fixtures and/or structured buyer terms, considering factors such as transport, fees, capacity, pickup, deductions, payment timing, and reliability assumptions.
4. **Terms are checked and ranked.** In the simulation, Python validates and calculates the result. In the Bolna demo, an AI buyer agent speaks with an allowlisted role-play buyer; extracted terms are treated as untrusted and checked by the backend.
5. **The farmer receives a summary.** The demo can produce a non-binding report; the Exotel/Bolna hybrid currently sends its result to a configured Telegram chat rather than speaking it back into the Exotel call.
6. **The farmer decides.** No sale, reservation, delivery, payment, or contract is accepted by the system.

## 5. What is in the repository today

### Local deterministic simulation

The Python workflow demonstrates intake, market comparison, buyer eligibility checks, simulated negotiation, offer ranking, and a farmer-facing report. It can run locally without contacting real buyers. Scenario prices and buyer details are fictional test data.

The scenario catalog contains four sample settings: onions in Nashik, wheat in Ludhiana, tomatoes in Madurai, and dried chillies in Guntur. Each scenario has fictional farmer, market, and middleman data. The scripted farmer scenarios demonstrate Marathi, Punjabi, Tamil, and Telugu. The rule-based extractor also recognizes English, Hindi, Marathi, Punjabi, Tamil, Telugu, and mixed-language crop, quantity, and price phrases.

### Voice and provider paths

- A local voice-demo path replays scripted speech and uses deterministic local speech adapters.
- The repository has recorded-turn telephony code for Twilio and KooKoo, with Sarvam speech-to-text and text-to-speech adapters.
- The Exotel-to-Bolna path is implemented in code: Exotel can submit a confirmed listing over authenticated HTTPS, the backend persists a run, and Bolna can place outbound calls to configured role-play buyers. The backend validates extracted terms, ranks offers, and sends a Telegram result.
- The Exotel handoff transfers structured fields, not the Exotel call audio or transcript. The result is not currently spoken back through Exotel.

**Integration status:** account-side configuration and an end-to-end Exotel → backend → Bolna → Telegram rehearsal are still required. Code and offline tests do not prove that provider accounts, numbers, dashboards, webhook delivery, or live calls are working.

### Current scope and boundaries

- The Exotel/Bolna demo currently accepts the configured onion scenario.
- The backend can configure up to three role-play buyers and limits active calls to the configured demo maximum (default two).
- Buyer phone destinations come from server configuration, not farmer input.
- The farmer's minimum price is kept in backend state and is not sent in buyer-agent context.
- Offers are provisional, validated in Python, and must not be presented as accepted sales.
- The market and buyer fixtures are simulated; no live market feed is connected.
- Results from the Exotel/Bolna route are sent to one configured Telegram chat.
- There is no production farmer app or public dashboard in the repository yet.

## 6. Product principles and trust commitments

These principles should be visible in the website's wording and interaction design:

- **Voice-first and language-aware:** make spoken interaction a first-class design path, while being clear about which languages are demonstrated today.
- **Clarity over automation claims:** explain what the system compares and what information is simulated.
- **Farmer remains in control:** present options and trade-offs; never imply that the AI accepts a deal for the farmer.
- **No invented terms:** unclear buyer terms should remain incomplete, not be filled in by the model.
- **Privacy by design:** do not ask for bank account details, UPI PINs, OTPs, or passwords. Keep a farmer's minimum acceptable price private from the buyer agent.
- **Consent for demos:** any live role-play call is limited to people who have agreed to participate.
- **Honest AI disclosure:** tell participants they are speaking with an AI demo and distinguish role-play/synthetic information from real offers.

## 7. Suggested website structure

This is a content recommendation for the website being designed; these pages are not implemented in the repository.

1. **Home / Hero** — one-sentence explanation, a farmer-centered visual, and a clear “prototype demo” label.
2. **How it works** — a simple five-step voice → confirmation → comparison → summary → farmer decision flow.
3. **Why compare terms** — show how pickup, transport, deductions, payment timing, and reliability can affect a quoted price.
4. **Languages and access** — describe the multilingual direction and accurately list the languages used in scenarios and extraction demos.
5. **Trust and safeguards** — explain provisional results, synthetic data, AI disclosure, consent, privacy, and the no-sale boundary.
6. **The demo** — explain the current supervised Exotel/Bolna workflow and clearly label its dependencies and limitations.
7. **Project / team** — describe this as a prototype and invite feedback or collaboration if the project team is ready to support that contact path.

### Visual and interaction direction

- Use warm, grounded agricultural imagery and real crop context without suggesting that fictional buyers or sample prices are real.
- Prefer a clean, reassuring layout with large readable type, strong contrast, and mobile-first spacing.
- Make language switching and audio affordances easy to notice if the site includes an interactive demo.
- Use concise labels for quantities, units, price per quintal, pickup, deductions, and payment timing.
- Provide a visible “AI demo / simulated data” label anywhere a demo conversation or example offer appears.
- Keep any farmer-facing interface usable on a low-end phone and avoid relying only on dense charts or long text.

## 8. Suggested homepage copy

### Hero option

**A clearer way to compare crop-sale options.**

Krishi Awaaz is a voice-first prototype exploring how farmers can describe a crop lot in familiar language and review provisional selling terms—including costs, pickup, and payment timing—in one place.

**Prototype demo · Synthetic market and buyer data · No sale is made**

### About paragraph

Krishi Awaaz is a student-built agricultural market-assistance prototype. It combines conversational crop intake with transparent comparison of market and buyer terms. The current demo uses fictional market scenarios and, when configured, consenting friends role-playing buyers. Its purpose is to make the decision factors easier to understand—not to make the selling decision for a farmer.

### “How it works” labels

**Tell us about your crop → Confirm the details → Compare terms and costs → Review a provisional summary → Make your own decision**

## 9. Claims to avoid

Do not say or imply that Krishi Awaaz currently:

- provides live or government-verified mandi prices;
- guarantees a better price, higher income, or a buyer;
- connects farmers to a verified network of real buyers;
- completes, books, or legally accepts a sale;
- is available as a production service to the public;
- supports every Indian language or every crop in live calls; or
- has completed a verified end-to-end Exotel/Bolna deployment.

Safer wording includes “prototype,” “explores,” “simulated scenario,” “provisional comparison,” “when configured,” and “role-play demo.”

## 10. Technical overview for the design team

The backend is Python 3.11+, with Pydantic models, plain-Python workflow orchestration, FastAPI endpoints, and PostgreSQL persistence. The simulation uses deterministic Python logic for eligibility, cost calculations, and ranking. The optional voice paths isolate telephony and speech providers behind adapter code. The future `dashboard/` directory is currently only a placeholder; no website UI framework or brand system is established in this repository.

For deeper implementation details, see:

- [Project status and architecture](PROJECT_STATUS_AND_ARCHITECTURE.md)
- [Bolna setup and edge cases](BOLNA_SETUP_AND_EDGE_CASES.md)
- [Exotel farmer handoff prompt](../prompts/exotel_farmer_handoff.md)
- [Bolna buyer negotiation prompt](../prompts/bolna_buyer_negotiation.md)
- [Provider contracts and unverified fields](PROVIDER_CONTRACTS.md)
