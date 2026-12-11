# Krishi Awaaz Research Paper Preparation Guide

**Purpose:** technical handoff for teammates preparing an IEEE-style research paper about Krishi Awaaz.  
**Audience:** project teammates, paper authors, and faculty reviewers.  
**Use with:** the source code, dated test output, deployment records, approved data, and the accepted ChainCampus IEEE paper supplied as a structural example.

## 1. How to use this guide

This document consolidates the project description supplied by the team, the current repository design, and a paper-writing plan modeled on the section flow of the ChainCampus paper. It is a preparation document, not a substitute for checking the final running system. The stated completed-system workflow below should be used as the intended system narrative only after the team verifies that each described feature is implemented and operational in the version being evaluated.

Three evidence labels are used throughout:

- **Repository-backed:** represented in the current source or project documentation.
- **Team-described target system:** part of the completed-system description supplied for this paper, including live farmer calls, APMC trader discovery, concurrent multi-farmer processing, and Telegram delivery. Verify against the deployed build and logs.
- **To measure / confirm:** values and implementation details that must come from the team’s records. Do not invent these in the paper.

The attached ChainCampus paper is a useful guide to section order, IEEE-style citations, figures, tables, and the progression from problem to method to evaluation. Its technical claims and prose should not be copied. In particular, Krishi Awaaz must make its own claims from its own implementation and measured evidence.

## 2. Working title and contribution statement

### Suggested title

**Krishi Awaaz: A Multilingual Voice-Based Agricultural Buyer Discovery and Offer Ranking System**

Alternative titles:

- **A Voice-First Decision Support System for Connecting Farmers with Crop-Specific Agricultural Traders**
- **Concurrent Trader Negotiation and Net-Return Ranking for Voice-Based Agricultural Market Assistance**

Use “AI” in the title only if the final deployed system actually uses an AI model or AI-enabled voice agent in a material part of the described workflow. Be precise about which component is AI-enabled and which components are deterministic rules.

### Central problem statement

Farmers may have difficulty locating several nearby traders who buy a particular crop, contacting them quickly, and comparing offers whose headline prices omit transport and other costs. A voice-first system can collect a crop listing, identify relevant traders, obtain comparable quote terms, estimate net returns, and present a ranked set of options through a familiar messaging channel.

### Candidate research objective

Design and evaluate a system that accepts farmer listings through a conversational voice interface, discovers crop-relevant traders in nearby APMC markets, requests offers concurrently for multiple farmer listings, estimates offer net returns after stated costs, and delivers ranked provisional results to each farmer.

### Candidate contributions

The paper may claim the following contributions if verified:

1. A voice-oriented farmer intake workflow that turns conversational input into a structured crop listing with validation and confirmation.
2. A trader discovery and eligibility pipeline that selects traders by crop/category, market proximity, availability, quantity, and other supported constraints.
3. A concurrent orchestration design that can handle multiple farmer requests and trader calls while keeping each farmer’s results isolated.
4. A transparent offer-comparison method that estimates transport-adjusted net value and ranks complete trader terms rather than headline prices alone.
5. A messaging workflow that sends each farmer a ranked, provisional list of eligible offers.
6. An empirical evaluation of extraction quality, trader selection, call completion, concurrency, ranking correctness, latency, and delivery reliability.

Do not say the system “guarantees the best price,” “eliminates middlemen,” “increases farmer income,” or “improves livelihoods” unless a suitable field study supports that outcome. The defensible claim is that it identifies and ranks the best **observed eligible provisional offers under the configured data and cost assumptions**.

## 3. System scope and actors

### Actors

| Actor | Role in the system | Data handled |
|---|---|---|
| Farmer | Calls the intake agent, describes a crop lot, confirms the interpreted listing, and receives results. | Crop, variety/category, quantity, quality/grade, location, timing, minimum price, pickup preference, contact and language preferences. Collect only fields actually needed. |
| Farmer intake agent | Conducts a bounded conversation, asks for missing fields, reads back structured details, and starts a search only after confirmation. | Farmer-provided listing and conversation state. |
| Trader discovery service | Identifies eligible trader records in nearby APMC market areas for the listed crop/category. | Trader directory, crop/category coverage, location, availability/capacity and contact/agent endpoint. |
| Trader negotiation agent | Contacts one selected trader or trader-facing agent, requests a comparable quote and clarifies terms. | Minimum necessary lot details; avoid exposing farmer identity, phone number, or minimum acceptable price unless the verified design requires it. |
| Offer/ranking service | Validates offers, estimates costs and net returns, filters invalid/incomplete offers, then ranks the eligible set. | Structured offer terms, estimated cost inputs, payment/pickup/reliability data where supported. |
| Telegram delivery service | Sends the farmer the result to the configured destination after authorization/consent. | Farmer-specific ranked results and delivery state. |
| Administrator/operator | Maintains trader data, provider configuration, audit/review workflows, and incident handling. | Access-controlled operational data and logs. |

### Intended end-to-end workflow

```text
Farmer calls
  → voice agent explains purpose and obtains required consent
  → multilingual conversation gathers listing details
  → field validation and read-back confirmation
  → create isolated farmer request/run
  → resolve farmer location and eligible nearby APMC markets
  → retrieve traders for the requested crop/category
  → filter traders by distance, status, capacity and supported constraints
  → call selected trader agents concurrently, subject to configured limits
  → parse and validate quote terms
  → estimate transport and other included costs
  → calculate net return and rank eligible offers
  → persist run, events, offers, and delivery outcome
  → send that farmer a ranked provisional list on Telegram
```

The workflow should fail safely at every boundary. An unclear listing should trigger a follow-up rather than a search. A trader call failure should not corrupt other results. A partial quote should be marked incomplete and excluded from the qualified ranking. Telegram delivery failure should be recorded and retried according to a documented policy without sending one farmer’s result to another farmer.

## 4. Detailed implementation description for the paper

This section describes the intended complete deployment and distinguishes it from features evidenced in the current repository.

### 4.1 Farmer voice intake

**Team-described target:** farmers place an outbound or inbound phone call to an AI agent and describe the lot in natural speech. The agent should gather and confirm, at minimum:

- farmer or run identifier;
- preferred language;
- crop and local crop name;
- crop category/variety;
- quantity and unit (the current domain uses quintals);
- quality/grade or relevant condition;
- farm location (village, district, state, and preferably coordinates/geocoded location);
- harvest/readiness date or urgency;
- farmer’s minimum acceptable price, if used by the offer qualification logic;
- pickup versus farmer-delivery preference;
- any other terms used for trader matching; and
- consent to make the relevant trader calls and send a result through Telegram.

The agent must read back the normalized fields and obtain explicit confirmation before creating a quote request. The system should preserve the original transcript or audio only under the stated consent, retention, access-control, and deletion rules. Record which speech provider, model/version, language, transcription confidence, and timestamps were used so results can be reproduced.

**Repository-backed implementation:** the codebase already has provider-neutral voice contracts, a live-call coordinator, deterministic multilingual extraction, focused follow-up prompts, Twilio/KooKoo webhook paths, and Sarvam speech adapters. The core intake currently uses rule-based extraction, not a general LLM. Project notes describe supported extraction for English, Hindi, Marathi, Punjabi, Tamil, and Telugu. Current provider operation and language quality must be demonstrated with logs and a consented evaluation set.

**Paper details to confirm:** deployed provider and number; languages enabled in production; telephony mode (turn-based or streaming); STT/TTS model/version; confidence thresholds; retry/timeout policy; call recording/transcript retention; consent wording; and observed extraction accuracy.

### 4.2 Trader directory and APMC market discovery

**Team-described target:** the system obtains trader records associated with APMC markets and selects crop/category-relevant traders in markets near the farmer. A trader record should ideally contain:

- unique trader and business identifiers;
- APMC market identifier and verified market location;
- latitude/longitude or a dependable address-to-coordinate result;
- crops and categories traded, including normalized synonyms/local names;
- contact method and agent/call endpoint;
- active/verified/consented status;
- quantity range, current capacity or availability, if maintained;
- quality/grade acceptance, if maintained;
- pickup area/radius and pickup availability, if maintained;
- preferred communication language;
- last-updated timestamp and source/provenance; and
- data validity or verification status.

Trader data ingestion and maintenance are important methodology details. The final paper must say exactly whether the directory comes from a public API, an APMC website/export, a manually compiled list, a partner feed, or a combination. Identify the geographic and date coverage, fields collected, deduplication, normalization, refresh frequency, and any consent or contact authorization process. Do not call a list “live” or “official” unless the source and refresh method justify that description.

**Proximity selection:** define the distance calculation and market boundary. If using great-circle distance, report the Haversine formula or named library. If road distance is used, identify the routing service and date/version. “Nearest” must have a precise definition, for example the nearest *K* markets within radius *R* that pass crop coverage and listing constraints. Record both configured limits and the actual number of markets/traders considered per run.

**Crop/category matching:** describe canonical crop codes and local-language aliases, category/variety handling, and whether a match is exact, hierarchical, or synonym-based. Record why each trader was accepted or rejected so the selection can be audited.

**Repository evidence boundary:** current prototype scenarios use fictional market and trader data. The current models support market IDs, location, supported crops, minimum/maximum quantity, capacity, accepted quality keywords, availability, pickup, and reliability. The project documentation explicitly says that real APMC/trader APIs are not yet connected in the currently verified code. The described APMC discovery layer is therefore a target-system claim to verify against the final completed implementation.

### 4.3 Multi-farmer and multi-trader concurrency

The paper should describe two distinct forms of concurrency:

1. **Across farmer requests:** independent farmers can have separate active runs at the same time.
2. **Within one farmer run:** calls to eligible traders can be launched concurrently, with a configurable maximum to respect provider limits and avoid call bursts.

The current repository’s simulation workflow uses Python `asyncio.gather` for independent simulated negotiations. Its live buyer workflow also uses a semaphore to bound per-run call concurrency (current default shown in source: three); the existence of a target design that serves multiple real farmers concurrently still needs load and isolation evidence. Do not conflate parallel simulated negotiations with validated live multi-farmer capacity.

For each run, use an immutable request/run ID and explicit farmer-to-run association. Each trader call should have a child call ID, parent run ID, trader ID, attempt number, and timestamps. Use idempotency keys for provider callbacks and delivery events. Enforce global and per-run concurrency limits, provider rate limits, maximum call duration, retry rules, and cancellation behavior. Calls to one trader should not receive another farmer’s listing. Concurrent updates should be transaction-safe, and partial failures should leave completed offers available while reporting failed or timed-out traders accurately.

Report the tested concurrency configuration: number of simultaneous farmer sessions, trader calls per farmer, total concurrent calls, provider limits, test duration, and failure/retry policy. Measure saturation and tail latency; a demonstration with two concurrent calls is not evidence of large-scale scalability.

### 4.4 Trader calls and quote collection

Each trader call should describe only enough about the lot to request a valid quote. The buyer-side agent should collect a complete comparable set of terms, ideally:

- offered price per unit and quantity covered;
- currency and unit normalization;
- quality/grade assumptions and inspection conditions;
- whether pickup is included and pickup location/radius;
- transport responsibility and estimated or quoted transport charge;
- handling, loading, market, or other fees;
- payment amount, method, and timing;
- validity window of the quote;
- availability/capacity confirmation;
- any minimum quantity or conditional terms; and
- buyer/trader identity and quote timestamp.

The system should distinguish a buyer’s words, speech-to-text output, extracted structured fields, and validated final offer. Missing or contradictory fields must not silently become zero-cost assumptions. Keep a call outcome taxonomy such as accepted quote, rejected, no answer, busy, timeout, incomplete terms, unsupported crop, insufficient capacity, provider failure, and human handoff.

In the existing live-buyer policy, the code describes a provider-neutral call port, bounded counters (up to three rounds), typed reply facts, scope limits, and rejection of incomplete quote terms. It protects farmer minimum price and simulator-only buyer ceilings from the buyer-facing context. The exact live deployment adapter and its real-call outcomes must be confirmed.

### 4.5 Cost, net return, and ranking

The core comparison should use the same unit, quantity, and cost basis for every trader. Define:

```text
gross_value_i = normalized_offer_price_i × eligible_quantity_i
estimated_net_i = gross_value_i
                  − estimated_farmer_transport_cost_i
                  − handling/loading_cost_i
                  − market/transaction_fees_i
                  − other explicitly modeled farmer-paid costs_i
```

If a buyer arranges and pays for pickup, the farmer transport cost may be zero **only when the offer explicitly confirms that condition**. If the farmer pays transport, estimate the route-specific total cost using a documented method (distance, vehicle/load assumptions, per-kilometer or quote source, tolls, and any fixed charges). Do not subtract an estimated cost and then also treat the same cost as a buyer deduction.

The current project model uses market modal price, transport cost, and fees to estimate market net return. Offer ranking uses estimated net value adjusted for reliability and payment delay; inspect the implementation and state the exact equation, coefficients, units, and rounding. The paper should not merely say “risk-adjusted” without defining the calculation. A transparent version may be written as:

```text
risk_adjusted_score_i = f(estimated_net_i,
                          payment_delay_i,
                          reliability_i,
                          quote_completeness_i)
```

Replace `f` with the actual formula from the evaluated version. If reliability is not supported by observed historical data, label it as an assumption or omit it from the empirical claim. Price ranking and score ranking should be separately reported so readers can see how non-price terms affect ordering.

Eligibility should be explicit and applied before ranking. For example, exclude offers that fail crop/category, quantity/capacity, availability, farmer minimum-price floor, or completeness checks. Preserve the full offer list with rejection reason codes for audit, while showing qualified results to the farmer. If the farmer’s own minimum price is used, never disclose it to trader agents unless the system’s intended policy explicitly requires disclosure.

### 4.6 Telegram results

For each farmer, the outgoing message should contain:

- an explicit provisional-result heading;
- ranked trader/business names and market locations;
- quoted unit price and quantity;
- estimated net total and the cost assumptions used;
- pickup/delivery responsibility;
- payment timing and other material terms;
- quote time and validity/expiry if available;
- any failed or unanswered traders, if useful and not misleading;
- a clear statement that offers are subject to confirmation, physical quality/weight checks, and farmer choice; and
- support/contact route for corrections or opt-out.

The Telegram chat/user ID must be linked to the correct farmer through a secure enrollment/confirmation process. Do not assume a phone number can safely identify a Telegram recipient. Log message ID, delivery timestamp, status, retries, and a redacted message/run reference. Never put secrets, full phone numbers, unnecessary personal data, or another farmer’s listing in the message.

**Repository evidence:** the current tree contains Telegram delivery code for a limited demo path. The target paper must state precisely how the full multi-farmer Telegram identity mapping, retry, and delivery-status handling work in the final build.

### 4.7 Data persistence, audit, and privacy

The current codebase uses typed Pydantic domain models and PostgreSQL/SQLAlchemy persistence. Existing data concepts include farmer profiles and locations, listings, market snapshots, middlemen, simulation runs, workflow events, messages, offers/rankings, voice sessions, transcripts, and provider-specific demo state. For the final system, document the actual schema and retention behavior, especially for:

- farmer identifiers/contact mapping;
- listing facts and consent state;
- trader registry and source timestamps;
- parent run and child calls;
- transcripts and extracted fields;
- raw and normalized quotes;
- cost estimates and model/rule version;
- rank output and explanation;
- Telegram delivery receipt; and
- deletion/audit events.

Use role-based access, encrypted transport, secret management, least-privilege database credentials, retention limits, deletion requests, and redaction in logs. State which providers process audio/text and their retention terms. Minimize retention of audio where transcripts suffice. Explain whether farmers can decline trader contact or Telegram delivery. Report ethics approval/consent status accurately; do not imply a field study if none occurred.

### 4.8 Failure handling and safeguards

Document actual behavior for:

- low-confidence or unsupported-language transcription;
- inconsistent crop, quantity, location, or unit;
- missing farmer confirmation;
- unavailable/stale trader listings;
- no eligible nearby APMC market;
- trader no-answer, rejection, or invalid terms;
- call provider timeout/rate limit;
- cost estimate unavailable or stale;
- database transaction failure;
- Telegram invalid destination or delivery failure; and
- duplicate callbacks or repeated farmer requests.

The system is decision support. It should not accept an offer, bind a sale, instruct payment, guarantee quality, or claim that transport is arranged unless the service truly performs those actions with explicit farmer approval.

## 5. Suggested IEEE paper outline

This follows the high-level progression used in the accepted ChainCampus example, adapted to Krishi Awaaz.

### Title, authors, affiliations

Use the final institutional IEEE template. Confirm author order, names, email addresses, and institution details with all authors. The sample paper is a structural reference only.

### Abstract (about 150–250 words, follow conference rules)

In one paragraph, cover:

1. Agricultural market-contact/comparison problem.
2. The proposed voice-first farmer-to-trader workflow.
3. The key methods: multilingual structured intake, nearby crop-specific trader filtering, concurrent calls, transport-aware net-value comparison, and Telegram report.
4. Evaluation setup and actual sample sizes.
5. Measured results with units and baselines.
6. A restrained conclusion and limitation.

Do not include unsupported performance numbers or claim improved income based only on simulation.

### Index Terms

Possible terms: Agricultural decision support, conversational systems, multilingual speech interfaces, agricultural markets, trader discovery, concurrent negotiation, transport cost estimation, offer ranking, Telegram notifications.

### I. Introduction

Suggested paragraph sequence:

1. Farmer-facing problem and why comparing net value can be difficult.
2. Limitations of the current process supported by credible literature or local evidence.
3. Research gap: voice-based lot intake, crop-specific trader discovery, concurrent quote collection, and cost-aware ranking in one pipeline.
4. Krishi Awaaz overview and precise operating boundary.
5. Numbered contributions.
6. Paper organization paragraph.

Use citations for claims about farmer market access, price information, digital agriculture, telephony access, and existing market systems. Do not assert that every farmer has a smartphone or Telegram.

### II. Related Work

Organize literature by topic, not as one paragraph per paper:

- agricultural market information and digital market platforms;
- voice/conversational interfaces for low-literacy or multilingual contexts;
- speech recognition and language coverage for Indian languages;
- buyer discovery, matching, and marketplace recommendation;
- transport/logistics cost estimation and farm-to-market routing;
- concurrent telephony/contact-center orchestration; and
- ranking under uncertainty and decision-support explainability.

End with a comparison table containing only supportable features (voice intake, local language, trader directory source, multi-buyer contact, transport cost, net-return ranking, multi-farmer concurrency, field evaluation). Cite the source for every comparison. State the research gap narrowly; do not claim “no existing system” without a systematic search.

### III. System Requirements and Architecture

Describe actors, functional and nonfunctional requirements, end-to-end architecture, data flow, service boundaries, and security/privacy constraints. Include an architecture figure and a sequence diagram showing one farmer run and parallel trader calls. Distinguish the prototype path from the live completed deployment only if both are evaluated.

### IV. Methodology

Recommended subsections:

1. Farmer intake and structured field validation.
2. Speech and telephony stack, languages, providers, and prompts.
3. Trader/APMC data acquisition, normalization, deduplication, and freshness.
4. Geospatial proximity calculation and market selection.
5. Crop/category and quantity/capacity filtering.
6. Concurrent call orchestration, throttling, retries, and isolation.
7. Quote parsing, term validation, and missing-data handling.
8. Transport-cost estimation and net-return equation.
9. Offer qualification and ranking equation.
10. Telegram delivery and persistence/audit.
11. Implementation environment and versioned configuration.
12. Privacy, consent, and safety design.

Provide pseudocode for trader selection and offer ranking. Include symbol definitions and units. Avoid vague terms like “AI brain” in the methods; specify each model, rule, prompt, external API, or algorithm.

### V. Experimental Setup

State the evaluation questions, dataset, sample sizes, test procedure, hardware/cloud environment, software versions, dates, baselines, ground truth, and statistical method. Describe live phone tests separately from simulations. Explain consent, anonymization, and any exclusions.

### VI. Results and Discussion

Report results grouped by research question, with uncertainty and failure cases. Separate measured live results from synthetic/simulation results. Include comparison to baselines and discuss why the system selected offers as it did.

### VII. Limitations and Threats to Validity

Discuss market-directory coverage and staleness, quote validity, small/local trader sample, speech recognition variation by language/accent/noise, estimation error in farm location and transport costs, provider outages, selection bias, scripted or non-binding quotes, reliability-score assumptions, and lack of causal evidence for farmer income impact if applicable.

### VIII. Conclusion and Future Work

Summarize implemented and measured contributions only. Possible future work: larger consented field evaluation, live market-price integration, better local route costing, additional languages, trader availability verification, farmer usability studies, and long-term outcome measurement.

### Acknowledgment and References

Use the conference’s prescribed IEEE citation format. Verify each citation against the original publication (title, authors, venue, year, volume/pages/DOI). Do not rely on citations copied from the sample paper without checking them.

## 6. Evaluation plan and result tables

The final paper should answer explicit questions rather than report only screenshots.

### Research questions

- **RQ1:** How accurately does the intake pipeline extract the farmer’s required listing fields from supported-language calls?
- **RQ2:** How accurately does trader filtering identify the eligible nearby traders for a crop lot?
- **RQ3:** How complete and valid are the quotes returned by contacted trader agents?
- **RQ4:** How often does the cost-aware ranking agree with a manually verified ranking under the same cost assumptions?
- **RQ5:** What end-to-end latency, call completion rate, and delivery success does the system achieve at different farmer/trader concurrency levels?
- **RQ6:** How usable and understandable do farmers find the call and Telegram result? (Requires participant evaluation, not developer self-report.)

### Minimum experiments

1. **Field extraction test:** build a consented, manually annotated set stratified by language, crop, accent/noise, and field. Report exact-match/normalized accuracy per field; include precision, recall, F1 where appropriate, and missing/incorrect rates. Split development and evaluation data by speaker/call to avoid leakage.
2. **Trader match test:** create a ground-truth set of farmer listing–trader eligibility pairs. Report precision, recall, F1, and reasons for mismatch. Report coverage by crop and region.
3. **Call outcome test:** report attempted, answered, completed, valid quote, incomplete quote, rejection, timeout, and provider-failure counts. Give denominators and confidence intervals.
4. **Ranking correctness test:** compare computed ranking against an independently calculated gold result using the same validated offer terms. Report top-1 agreement, Kendall’s tau/Spearman correlation, and net-return regret if useful. Explain ties.
5. **Transport estimate validation:** compare estimates with observed quotes/receipts or a chosen external reference. Report MAE/MAPE and coverage; identify whether weights/distances are actual or assumed.
6. **Concurrency/load test:** vary simultaneous farmer runs and traders per run. Report throughput (completed runs per unit time), median/p95 end-to-end latency, call errors, queue wait, and resource/provider limit. Identify whether test calls are mocked, sandboxed, or real.
7. **Delivery test:** report Telegram delivery success, retries, duplicate suppression, and latency; verify farmer-to-destination isolation.
8. **Usability study:** if conducted, state participant count, recruitment, languages, task protocol, questionnaire, consent, and analysis. Do not claim broad user acceptance from informal team demos.

### Results table templates

Replace every `TBD` using dated experiment output. Use “not measured” when no data exists.

**Table I — System and dataset configuration**

| Item | Evaluated value |
|---|---|
| Build/commit identifier | TBD |
| Evaluation dates | TBD |
| Farmer calls / unique participants | TBD |
| Languages and per-language sample count | TBD |
| Crops/categories | TBD |
| Districts/APMC market regions | TBD |
| Trader records / verified active traders | TBD |
| Data source and last refresh | TBD |
| Mean eligible traders per farmer request | TBD |
| Telephony/STT/TTS providers and versions | TBD |
| Telegram delivery mode | TBD |

**Table II — Intake field extraction**

| Language | Calls | Crop accuracy | Quantity accuracy | Location accuracy | Grade accuracy | Confirmation rate | Notes |
|---|---:|---:|---:|---:|---:|---:|---|
| TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD |

Define whether accuracy is exact match, normalized match, or token/semantic match. Provide the annotation protocol.

**Table III — Trader discovery and calls**

| Crop/category | Eligible traders in ground truth | Selected | Precision | Recall | Answer rate | Valid quote rate | Median call duration |
|---|---:|---:|---:|---:|---:|---:|---:|
| TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD |

**Table IV — Ranking and cost estimation**

| Measure | Value | Evaluation basis |
|---|---:|---|
| Top-1 ranking agreement | TBD | TBD |
| Rank correlation | TBD | TBD |
| Mean net-return regret | TBD | TBD |
| Transport estimate MAE | TBD | TBD |
| Transport estimate MAPE | TBD | TBD |
| Offers excluded for incomplete terms | TBD | TBD |

**Table V — Concurrent workload and latency**

| Concurrent farmer runs | Trader calls/run | Total concurrent calls | Completed runs | Median latency | p95 latency | Failure rate |
|---:|---:|---:|---:|---:|---:|---:|
| TBD | TBD | TBD | TBD | TBD | TBD | TBD |

**Table VI — Baseline comparison**

| Workflow | Time to contact buyers | Eligible traders reached | Net-cost comparison | Farmer receives ranked options | Evidence source |
|---|---:|---:|---|---|---|
| Manual baseline | TBD | TBD | TBD | TBD | TBD |
| Krishi Awaaz | TBD | TBD | TBD | TBD | TBD |

Define baseline protocol and ensure comparable lots, trader availability, and measurement windows. Do not use assumed manual-process timings.

## 7. Equations and algorithm descriptions

### Market and transport comparison

For farmer request `r`, market `m`, quantity `q_r`, modal market price `p_m`, estimated transport cost `c_transport(r,m)`, and fees `c_fee(m)`:

```text
market_gross(r,m) = q_r × p_m
market_net(r,m)   = market_gross(r,m) − c_transport(r,m) − c_fee(m)
market_net_per_unit(r,m) = market_net(r,m) / q_r
```

If using the current prototype equation, market snapshots provide total transport and fee estimates and modal price; the method ranks snapshots by estimated net total. For the completed system, replace fixture values with the actual data source and estimation algorithm.

### Trader selection pseudocode

```text
INPUT: confirmed farmer request r, trader directory D, max markets K,
       market radius R, call capacity limits L

M ← APMC markets geographically eligible for r.location
M ← sort M by documented distance function
M ← first K markets satisfying radius and market-status policy

C ← traders in D whose market_id ∈ M
C ← retain traders whose normalized crop/category covers r.crop/category
C ← retain active/verified traders permitted for contact
C ← retain traders satisfying quantity, capacity, quality and pickup rules
C ← apply configured per-run/global call limits L

RETURN C with auditable inclusion/exclusion reasons
```

The values `K`, `R`, and `L` must be reported from configuration and evaluation records, not chosen after viewing results without disclosure.

### Offer ranking pseudocode

```text
INPUT: confirmed request r, quote set Q, cost model C, ranking rule S

V ← normalize and validate each quote (currency, unit, quantity, terms, timestamp)
V ← remove or label quotes with missing/contradictory required terms
V ← retain offers satisfying crop, quantity, availability and farmer constraints

FOR each offer i in V:
    gross_i ← price_i × eligible_quantity_i
    transport_i ← cost model using confirmed payer and route inputs
    net_i ← gross_i − transport_i − handling_i − fees_i − other farmer costs_i
    score_i ← documented ranking rule S(net_i, payment_i, reliability_i, ...)

RETURN offers sorted by score_i, along with net_i, component costs,
       timestamps, quote status and explanation
```

Explain if the ranking uses total net proceeds, net per quintal, risk-adjusted score, or lexicographic constraints. State how the system treats unverified costs, stale quotes, ties, partial quantities, payment delay, and reliability.

## 8. Figures and tables to prepare

Recommended IEEE figures:

1. **System architecture:** farmer telephony, intake/transcription, request store, APMC trader directory, geospatial/crop filter, bounded concurrent call orchestrator, quote validation, cost/ranking service, PostgreSQL, Telegram delivery, and operator review.
2. **Sequence diagram:** one farmer confirmation followed by parallel trader calls and independent outcomes joining at the ranker.
3. **Multi-farmer isolation diagram:** separate run IDs and farmer result channels sharing bounded provider/database services.
4. **Trader selection flowchart:** location → nearby markets → crop/category filter → trader constraints → call plan.
5. **Offer calculation example:** a clearly labeled illustrative example with price, quantity, pickup/transport, fees, net total and rank. Use synthetic values and label them as such unless they are measured real quotes.
6. **Evaluation plots:** per-language extraction metrics, call outcome distribution, transport error, ranking performance, and latency versus concurrency.

Recommended tables: related-work comparison, system configuration, dataset summary, field extraction, trader selection/call outcomes, cost/ranking results, concurrency/load results, and limitations/failure categories.

Every figure should be referred to in the text, have a concise caption, define abbreviations, and identify whether data are synthetic or observed. Do not paste dashboard screenshots as a substitute for an evaluation table.

## 9. Related work search and citation practice

Search for primary research and authoritative data around:

- agricultural price discovery and e-market platforms in India;
- APMC market structures and trader directories;
- mobile/voice services in agricultural extension and market access;
- multilingual speech recognition for Indian languages;
- call-center automation and concurrent voice-agent systems;
- geospatial market selection and road/transport cost estimation;
- explainable recommendation/ranking for agricultural transactions; and
- privacy, consent, and responsible digital agriculture.

For each source, record the research question, system/data, method, geography, evaluation, result, and limitation. Cite primary papers rather than repeating claims from surveys. Verify the final bibliographic metadata and DOI. The paper should compare functionally relevant systems without implying that all previous work lacks voice, cost models, or trader matching unless the literature review establishes that gap.

## 10. Limitations, risks, and threats to validity

Likely limitations to assess and report:

- APMC trader directory completeness, accuracy, contact authorization, and refresh interval.
- Market and trader availability may change between directory refresh and call time.
- A quote is provisional; it can expire or change after inspection, weighing, grading, negotiation, or logistics confirmation.
- Farmer location geocoding and estimated road distance may be inaccurate.
- Transport cost depends on vehicle type, load, route, season, tolls, return trip, and local bargaining; a single estimate may not represent realized cost.
- Speech quality varies by language, dialect, accent, background noise, code-switching, crop vocabulary, and unit conventions.
- Small sample size and selected regions/crops may limit generalization.
- Call answer rates and provider behavior can bias which traders return offers.
- Trader reliability scores may be subjective or sparse; explain their basis or do not use them as empirical truth.
- Telegram availability/accessibility cannot be assumed for every farmer.
- Simulated tests establish software behavior but not real commercial effectiveness.
- A comparison of system recommendations does not demonstrate causal income improvement.
- Concurrency results are specific to the selected provider limits, network, deployment hardware, and workload.

## 11. Security, privacy, ethics, and farmer protection

The paper should document concrete controls, not generic assurances:

- explicit consent for recording/transcription and contacting traders;
- data minimization in the buyer call payload;
- farmer identity/contact privacy from traders where feasible;
- secure authentication and authorization for staff and webhook routes;
- protected secrets, TLS, database access controls, and log redaction;
- audio/transcript/result retention and deletion period;
- Telegram destination verification and opt-out;
- clear labels for estimates, stale data, provisional quotes, and uncontacted traders;
- accessibility and language limitations;
- escalation path when a farmer disputes extracted fields or offer terms; and
- no automatic sale, payment, or binding commitment without explicit farmer action.

If human participants were involved, state consent and institutional review status according to actual approvals. Do not claim compliance with a regulation or standard unless the implementation was reviewed against it.

## 12. Current repository baseline to reconcile with the completed-system story

This section is deliberately included because the current source/docs describe a prototype baseline that is narrower than the completed system described for the intended paper. The final manuscript must reflect the specific commit and deployment actually evaluated.

### Current code/documentation indicates

- Plain Python workflow with Pydantic models and `asyncio` orchestration; no LangGraph/CrewAI-style framework is currently documented.
- Scenario-based test fixtures cover four fictional farmer scenarios and twelve simulated middlemen.
- Intake extraction is deterministic/rule-based for supported language patterns; local speech is replayed by deterministic adapters.
- Synthetic market snapshots are ranked after configured transport and fees.
- Simulated buyer eligibility checks crop, quantity/capacity, quality, and availability; simulated negotiations run concurrently.
- A provider-neutral live buyer negotiation policy exists, including a bounded concurrency default and typed quote validation.
- PostgreSQL persistence and call/webhook/demo integration code exists.
- There is a limited Exotel/Bolna demo path, with configured/allowlisted role-play buyers and Telegram delivery described in project documentation.
- The README describes additional provider setups and explicitly identifies synthetic-data and deployment boundaries.
- The project status and audit documentation say live APMC/market APIs, real verified buyers, field-tested outcomes, production deployment, and confirmed end-to-end live operation are not established in the reviewed baseline.

### Therefore, before writing the final paper

1. Pin the exact Git commit/tag for the completed deployment.
2. Create a feature-to-evidence matrix linking every paper claim to code, configuration, test, log, screenshot, or dated operational record.
3. Update architecture diagrams from that exact build; remove prototype-only paths if not part of evaluation.
4. Separate **simulated**, **provider sandbox**, and **real operational** experiments in all results.
5. Replace every TBD table field with reproducible output or explicitly state it was not measured.
6. Recheck provider, trader-directory, APMC, transport, and Telegram details against deployed configuration while redacting secrets and personal data.
7. Ensure no stale project documentation is presented as proof of a later completed deployment.

## 13. Claim-to-evidence checklist

| Proposed claim | Minimum evidence before inclusion |
|---|---|
| “Farmers can call the agent” | Dated successful call records, test protocol, supported provider and number configuration, consented test evidence. |
| “Supports multiple languages” | Language-by-language annotated evaluation; list only languages with evidence. |
| “Calls multiple traders simultaneously” | Traces showing overlapping calls, configured concurrency limit, provider approval/limits, outcome and failure handling. |
| “Serves multiple farmers concurrently” | Concurrent end-to-end runs with isolation checks, load results, and no cross-farmer data leakage. |
| “Fetches APMC traders” | Source/API/export, access method, collection date, geographic/crop coverage, refresh method, provenance, and permission to contact. |
| “Selects nearest crop-specific traders” | Defined distance rule and ground-truth match evaluation; selection logs with rejection reasons. |
| “Calculates transport cost” | Explicit cost model, input provenance, validation against observed cost/route data, error metrics. |
| “Finds the best offer” | Define “best,” show all relevant valid offers and costs, report ranking correctness; qualify as best among returned eligible offers. |
| “Sends results on Telegram” | Redacted delivery logs, recipient mapping/consent procedure, success/retry rate, isolation test. |
| “Improves farmer earnings” | Prospective controlled or otherwise credible outcome study with suitable baseline; system demo metrics are insufficient. |
| “Scales” | Load tests with defined hardware/provider limits, concurrency, duration, throughput, errors and latency percentiles. |

## 14. Suggested writing workflow for the team

1. Agree on the research question and target IEEE venue/template.
2. Freeze the evaluated version and feature scope.
3. Build a traceable system fact sheet from code, deployment, data source, and provider records.
4. Create the feature-to-evidence matrix and identify unsupported claims.
5. Run the evaluation plan and save raw, anonymized outputs with scripts/configuration.
6. Review related work and verify citations.
7. Draft Methodology and Experimental Setup first, then Results, Introduction, Related Work, Conclusion, and Abstract.
8. Generate diagrams and tables from the same evaluated data used in the paper.
9. Have one teammate audit arithmetic, units, references, privacy, and claim strength.
10. Format the final manuscript in the target IEEE template and follow that venue’s page limit and submission rules.

## 15. Short project description for teammates

Krishi Awaaz is intended as a multilingual, voice-first agricultural market-assistance system. In the completed workflow described by the team, a farmer calls an AI agent and confirms a structured crop listing. The system uses the farmer’s location and requested crop/category to identify eligible traders in nearby APMC markets, contacts selected trader agents concurrently, validates returned quote terms, estimates transport and other applicable costs, ranks offers using estimated farmer net return, and sends the farmer a ranked provisional list through Telegram. The service is a decision-support layer: a recommendation is based on the eligible offers returned during that run, and any sale remains subject to trader confirmation, physical inspection, final logistics, and the farmer’s explicit choice.

Use this description only after reconciling each clause with the exact implemented and evaluated system. In particular, document trader-directory provenance, transport-cost accuracy, real multi-farmer concurrency, and field evaluation before making strong performance or impact claims.
