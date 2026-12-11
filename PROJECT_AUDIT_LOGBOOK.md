# Krishi Awaaz — Project Audit Logbook

**Prepared:** 8 December 2026  
**Purpose:** Technical project logbook content adapted to the attached *Student Project Log Book* template.  
**Evidence basis:** Repository source and documentation reviewed on the prepared date. This is a software implementation report, not evidence of a completed live deployment or measured farmer impact.

> **Before submission:** Fill in the student/institute fields and dates marked **To be completed**. Obtain the guide's review and signature. Attach screenshots, test output, design diagrams, and other evidence required by the college. The repository does not contain reliable records for student contact details, guide, academic term, project start/completion dates, expenditure, or signed approvals, so those values are intentionally left blank.

## 1. Project and Student Details

| Logbook field | Entry |
|---|---|
| Department | Computer Engineering (from the attached form; confirm if required) |
| Academic year | To be completed by student |
| Semester | To be completed by student |
| Year, class and division | To be completed by student |
| Subject (Major Project/EDI) | To be completed by student |
| Project title | **Krishi Awaaz: A Multilingual Voice-First Agricultural Market Assistance Prototype** |
| Project area | Software engineering; conversational systems; agricultural decision support; backend and telephony integration |
| Student name, roll number, G.R. number | To be completed by student |
| Contact number and email | To be completed by student |
| Guide name | To be completed by student |
| Industry mentor / industry name | Not recorded in the repository; enter “Not applicable” only if the college confirms |
| Project start date | To be completed from college/project records. Git history shows an initial prototype commit dated 24 September 2026; this is not proof of the official project start date. |
| Expected completion date | To be completed by student/guide |

## 2. Project Summary

Krishi Awaaz is a student-built prototype exploring how a farmer could describe a crop lot in a familiar language and compare possible selling terms. The current codebase contains a local deterministic simulation, multilingual intake rules, market and buyer simulations, PostgreSQL persistence, local voice replay, optional recorded-turn telephony adapters, and an Exotel-to-Bolna demo integration that can call configured role-play buyers and deliver a provisional result to Telegram.

The system is not a production marketplace. Scenario market data and simulated buyers are fictional. There is no verified live mandi-price feed, public farmer application, production dashboard, or confirmed end-to-end provider deployment. The system does not accept a sale, book a buyer, arrange transport, or process payment. Any recommendation is provisional and requires human judgment and physical inspection.

### Intended objectives

1. Accept crop-sale details through scripted or conversational text/voice paths.
2. Validate the collected details and ask a follow-up when required information is missing.
3. Compare fictional market and buyer options after relevant costs and terms.
4. Filter buyers by crop, quantity, quality, capacity, availability, and pickup constraints.
5. Rank complete provisional offers using estimated net and risk-adjusted return.
6. Preserve a clear boundary between a software recommendation and a farmer's decision to transact.

## 3. Implementation Breakdown

| Module / stage | Implementation in the reviewed working tree | Main evidence in repository |
|---|---|---|
| Scenario data | Four fictional scenarios cover onions/Nashik, wheat/Ludhiana, tomatoes/Madurai, and dried chillies/Guntur, with simulated farmers, markets, buyers, constraints, and scripted dialogue. | `data/scenarios.json`, `data/scenarios.py` |
| Intake and language | Pydantic intake draft plus deterministic pattern matching extracts supported crop, quantity, price, village, pickup, and payment-preference details from supported English and Indian-language phrases. Missing required fields can trigger targeted follow-up questions. This is rule-based extraction, not an LLM. | `agents/intake.py`, `agents/models.py`, `agents/localization.py` |
| Market comparison | Fictional market snapshots are compared after configured transport and fees. Results are estimates from fixture data, not current market quotes. | `agents/negotiation.py`, `data/scenarios.json` |
| Buyer eligibility | Simulated buyers are screened against crop, quantity, capacity, quality, availability, and pickup requirements. | `agents/negotiation.py`, `agents/models.py` |
| Negotiation and ranking | Independent simulated negotiations run concurrently with `asyncio.gather`. The workflow records terms and ranks qualified offers by risk-adjusted net return, including configured costs, payment timing, and reliability assumptions. | `orchestration/workflow.py`, `agents/negotiation.py` |
| Reporting | The system produces a review-oriented result and workflow events. Recommendations remain provisional and do not execute a transaction. | `orchestration/workflow.py`, `orchestration/cli.py`, `agents/models.py` |
| Local voice simulation | Scripted farmer turns pass through deterministic speech adapters; useful for repeatable local demonstrations without a phone call or speech API. | `telephony/service.py`, `telephony/simulated.py` |
| Recorded-turn voice | Optional FastAPI paths support Twilio and KooKoo callbacks and use Sarvam adapters for speech-to-text/text-to-speech. Real use depends on credentials, provider setup, public HTTPS, and testing. | `telephony/webhook_routes.py`, `telephony/kookoo_routes.py`, `telephony/sarvam.py`, `telephony/live.py` |
| Exotel-to-Bolna demo | A confirmed structured listing can be submitted to the backend; a persisted run dispatches calls only to configured, allowlisted role-play buyer numbers. Returned terms are validated and ranked in Python; a result can be sent to one configured Telegram chat. | `telephony/bolna_routes.py`, `telephony/bolna_settings.py`, `notifications/telegram.py`, `prompts/` |
| Edesy extraction receiver | A separate webhook verifies an HMAC signature and timestamp, accepts supported extraction events, validates/stages structured fields and an explicit farmer confirmation, and deduplicates events. This is a receiver/staging path; it is not evidence of a live provider integration. | `telephony/edesy_routes.py`, `db/database.py` |
| Persistence | SQLAlchemy models and `PostgresStore` provide PostgreSQL schema and storage for scenarios/runs, offers, voice calls/messages/audio, Bolna demo runs/calls, and staged Edesy intake events. SQLite is not the supported persistence target. | `db/database.py`, `compose.yaml` |
| CLI and local operation | Commands list and inspect scenarios, run simulations, replay local voice demos, initialize the database, and inspect call records. | `orchestration/cli.py`, `orchestration/config.py`, `README.md` |

### Main local simulation flow

```text
Scenario or intake details
  → typed farmer request
  → synthetic market comparison
  → buyer constraint filtering
  → concurrent simulated negotiation
  → validation and risk-adjusted ranking
  → provisional farmer report and optional PostgreSQL persistence
```

### Optional provider flow

```text
Confirmed farmer listing (Exotel or Bolna intake)
  → authenticated FastAPI request
  → validated, idempotent run persisted in PostgreSQL
  → outbound calls to configured Bolna role-play buyers
  → execution webhook and backend quote validation/ranking
  → configured Telegram result
```

The Exotel handoff contains structured fields, not call audio or a transcript, and the result is not currently spoken back through the Exotel call. Account setup and a supervised end-to-end rehearsal remain deployment tasks.

## 4. Work Log

### 4.1 Dated evidence available

The following milestones are limited to dates visible in Git history. The uncommitted working-tree files have no independently established completion dates; do not assign them to a particular week without project records.

| Evidence date | Recorded milestone | Evidence / limitation |
|---|---|---|
| 24 Sep 2026 | Initial negotiation prototype committed. | Git commit `598fe57`; does not establish official project start date. |
| 15 Oct 2026 | Test-runner support for activated virtual environments committed. | Git commit `fa541cd`. |
| 26 Oct 2026 | KooKoo turn-based voice demo committed. | Git commit `31d32e3`. |
| 8 Dec 2026 | Audit review of current working tree. Additional integration/code/documentation files are present but uncommitted. | `git status` at review time; working-tree presence is not a dated completion record or live deployment proof. |

### 4.2 Weekly project log entries

The PDF provides space for two planned-work and two completed-work items per week, plus guide observations. The repository does not retain a dependable week-by-week activity diary. Use the following as **activity summaries to place in the correct weeks only after checking commit history, notes, or team records**.

| Week / date range | Work planned | Work completed / evidence | Guide observations |
|---|---|---|---|
| To be completed | Define the prototype scope, data model, and simulation flow. | Initial negotiation prototype is present in Git history (24 Sep 2026); current implementation includes typed models and a scenario-driven workflow. Confirm when this work occurred. | To be completed by guide |
| To be completed | Add scenario fixtures, intake validation, and offer comparison. | Scenario data, deterministic extraction, eligibility rules, market comparison, and ranking logic are present. Confirm dates from team records. | To be completed by guide |
| To be completed | Add repeatable local voice demonstration and persistence. | Local voice simulation, PostgreSQL models/store, CLI, and tests are present; KooKoo demo is recorded in Git history (26 Oct 2026). Confirm dates from team records. | To be completed by guide |
| To be completed | Add optional provider adapters and integration safety checks. | Current tree includes Twilio/KooKoo/Sarvam paths, Exotel/Bolna orchestration, Telegram delivery, and Edesy extraction staging. These files are uncommitted in the reviewed working tree; completion dates and provider operation are unverified. | To be completed by guide |
| To be completed | Prepare report, test evidence, and demo rehearsal. | Documentation and test files exist. A successful live provider rehearsal is not established by repository evidence. Attach actual test output and rehearsal records if available. | To be completed by guide |

For each actual weekly log page, the student should add dates, assigned tasks, actual work, blockers/root causes, actions, and the guide's signed observations. Do not copy one summary row into multiple weeks unless the records support it.

## 5. Monthly Technical Progress

**Month number/date:** To be completed from the college schedule.

| Technical activity | Status | Evidence / remark |
|---|---|---|
| Requirement analysis | Implemented at prototype scope | Project brief and architecture documentation describe the problem, user flow, synthetic-data boundary, and non-binding output. No formal stakeholder/user study is evidenced. |
| Design | Implemented | Plain-Python workflow, Pydantic contracts, telephony adapter boundaries, PostgreSQL schema, and provider-specific routes are present. |
| Coding | Implemented at prototype scope | Python CLI, agents, orchestration, telephony, persistence, notification, and webhook modules are present. Some current working-tree files are uncommitted. |
| Dataset preparation | Implemented with synthetic fixtures | Four fictional scenario records and simulated market/buyer terms. No external or live market dataset is connected. |
| Model development | Not applicable to the current core | The local core uses deterministic Python rules; no trained ML model or LLM is used in the current workflow. External provider speech services may use provider models when configured. |
| Testing | Test suite present; current run not verified for this report | `tests/` contains unit, workflow, webhook, provider-sample, and optional PostgreSQL integration coverage. Do not claim all tests passed for this audit unless you run them and attach dated output. |
| Documentation | Implemented | README, architecture/status, setup, provider contract, prompt, and integration-plan documents are present. Some older status notes may not reflect the current uncommitted integration files. |

## 6. Quality Check

The attached form asks for a Yes/No/N/A selection and evidence. These entries describe code/documentation evidence, not a formal external audit or production certification.

| Quality parameter | Assessment | Evidence / remarks |
|---|---|---|
| Environment considered | Yes, at design level | Digital workflow may reduce paper/physical comparison effort; no measured environmental baseline or impact study exists. |
| Sustainability considered | Yes, as future maintenance planning | Modular Python code and a maintenance plan are documented. Long-term ownership, hosting, and operational funding are not established. |
| Safety considered | Yes, prototype guardrails present | Non-binding result boundary, explicit demo/consent prompts, constrained buyer destinations, field validation, and rejection of incomplete terms are represented in code/prompts. Real-world safety validation remains outstanding. |
| Security considered | Yes, selected controls present | Twilio signature validation, token/HMAC checks on applicable routes, input validation, destination allowlists, and secret placeholders are present. No independent penetration test, production security review, or deployment hardening evidence is present. |
| Ethics considered | Yes, design-level controls present | Synthetic data is labeled, buyer role-play consent is required by demo guidance, farmer price floor is excluded from buyer-agent context in the hybrid flow, and no-sale claims are documented. No ethics-board approval or field study is evidenced. |
| Cost considered | Partially | Dependencies and optional external services are identified, but actual spend, estimates, cloud charges, phone charges, and API costs have not been recorded. |
| Testing performed | Tests are implemented; execution status for this report is unverified | Test files exist. Attach dated test command output; this report does not assert a current passing run. |

## 7. Project Completion Log

| Field | Entry |
|---|---|
| Project start date | To be completed from official records; earliest relevant prototype commit seen is 24 Sep 2026. |
| Project completion date | Not complete as a full deployable service; enter college submission date only if the guide accepts the prototype as the completed academic scope. |
| Completion status | Working software prototype with optional provider integration code; no verified public/production deployment or provider end-to-end rehearsal established here. |
| Evidence to attach | Architecture diagram; representative CLI run; test output with date; database/schema evidence; sample simulated report; redacted webhook configuration/status evidence if a live rehearsal is performed; screenshots of the prototype; guide-approved project report. |

### Completion scope

**Implemented in repository:** scenario-based simulation; deterministic intake and negotiation; local voice replay; PostgreSQL persistence; CLI; automated test suite; optional Twilio/KooKoo/Sarvam code; Exotel/Bolna/Telegram code; Edesy event staging code; technical documentation.

**Not established as completed:** live market data; verified real buyers; a deployed public service; actual calls through configured provider accounts; field-tested farmer outcomes; production dashboard/mobile app; payment/logistics; production-grade operational support.

## 8. Sustainability and Maintenance Log

### Sustainability assessment

| Dimension | Project-specific assessment |
|---|---|
| Resource consumption | The core simulation runs locally and uses fictional JSON fixtures. Resource use has not been benchmarked. Live speech, database, telephony, and notification services would add network and compute use. |
| Energy efficiency | No energy measurements are available. The small Python prototype is expected to have modest local compute needs, but this has not been quantified. |
| Scalability | The code separates workflow, providers, and persistence, but capacity under production load has not been tested. The current demo configuration is intentionally small and supervised. |
| Reusability | Pydantic contracts, provider adapters, deterministic rules, scenario fixtures, and documented HTTP contracts support reuse and extension. |
| Environmental impact | No direct environmental outcome is measured. Any reduction in paper or travel is a potential benefit, not a demonstrated project result. |

### Proposed maintenance plan (future operating plan, not a record of completed maintenance)

| Component | Maintenance activity | Suggested frequency | Current status |
|---|---|---|---|
| Application code | Fix defects; review dependency updates; preserve deterministic behavior | Monthly / each release | No production owner or release calendar established |
| Security | Review dependencies, secrets, authentication, authorization, input handling, and provider settings | Monthly and before any live demonstration | Selected safeguards implemented; formal review pending |
| Database | Back up; test restore; review indexes and retention behavior | Monthly | PostgreSQL schema/store implemented; backup/restore evidence not present |
| Performance | Check request latency, call concurrency, and storage growth | Monthly during active use | No load-test or monitoring evidence present |
| Infrastructure | Health check; update deployment dependencies and TLS configuration | Quarterly / before each demo | Provider operation/deployment not verified |
| Dependencies | Review and update compatible library versions | Quarterly | Version ranges declared in `pyproject.toml`; update policy not formalized |
| User interface | Collect supervised reviewer feedback and improve clarity/accessibility | Each academic review cycle | No dashboard or production UI is implemented |
| Documentation | Update setup, known limitations, and test evidence | Each significant code change | Documentation exists; reconcile older status pages with current tree |
| Speech/AI providers | Recheck API compatibility and evaluate transcription quality on consented data | Before each provider demo; then periodically | No live quality evaluation evidence in repository |

## 9. Security and Safety Check

| Check | Status | Evidence / limitation |
|---|---|---|
| Authentication | Partially implemented | Twilio signature verification, bearer-token-protected demo routes, and HMAC-signed Edesy webhook handling are present in their respective paths. Configuration and live provider behavior must be verified. |
| Authorization | Partially implemented | Outbound demo calls are restricted to configured buyer numbers matched to scenario buyers. No general staff/user role system exists. |
| Input validation | Implemented in relevant paths | Pydantic request models, typed domain models, date/value validation, bounded payload/recording handling, and extracted quote validation appear in code. |
| Data protection | Partial / development scope | Minimum price is omitted from buyer-agent context in the hybrid flow; secrets are environment-configured. Development PostgreSQL audio storage exists; encryption/access-control and production data governance are not established. |
| API security | Partially implemented | Route-specific signatures/tokens and payload checks exist. Production deployment review, rate limiting strategy, and independent security testing are not evidenced. |
| Database security | Not fully evidenced | PostgreSQL persistence exists. Least-privilege roles, encryption at rest, managed backups, and restore drills are not documented as completed. |
| Backup and recovery | Partial application recovery only | Bolna run recovery logic exists in code; operational database backup and disaster-recovery evidence is absent. |
| Unsafe input handling | Considered | Scope guardrails and structured validation exist; no system can guarantee safe model/provider behavior solely from prompt instructions. Supervision is required. |
| Failure handling | Implemented at prototype level | Retry limits, no-answer/incomplete quote handling, webhook idempotency/recovery, and notification status are represented in code. Live failure rehearsal is unverified. |
| Human verification | Required by product boundary | Farmer details should be read back and confirmed; quotes are provisional; physical quality/weight inspection and human transaction decisions remain necessary. |
| Error/warning mechanism | Present at code level | HTTP errors, health endpoints, workflow statuses, logs/status records are available. Operational alerting and monitoring are not established. |

## 10. Ethics and Privacy Log

| Question | Assessment | Evidence / justification |
|---|---|---|
| Is user consent required? | Yes for any live demo participant | Demo prompts/documentation require disclosure and consent; only consenting role-play buyers should be called. Attach consent/rehearsal records if performed. |
| Is personal data collected? | Potentially, when live phone calls are configured | Call references, transcripts, extracted listings, and/or audio may be stored depending on provider path and configuration. Local scripted simulation does not require real personal data. |
| Is sensitive data collected? | Not intended | The system should not ask for bank, UPI PIN, OTP, password, or similar credentials. Listing location and phone/call metadata can still be personal data. |
| Is data anonymized? | No formal anonymization claim | Fictional scenario fixtures are synthetic. Live records are not proven anonymized. Avoid placing real participant data in audit screenshots. |
| Are copyright issues addressed? | To be completed | No comprehensive third-party asset/content license audit is recorded. Verify dependencies, scenario text, and any submitted figures/assets before submission. |
| Are software licenses documented? | Partially | Python dependency/version declarations are in `pyproject.toml`; repository-level project license status was not confirmed during this review. |
| Is plagiarism checked? | To be completed by college/student | No plagiarism report or institutional check is present in the repository. |

## 11. Cost Analysis

No invoices, usage statements, or budget sheet were found in the reviewed repository. Enter verified figures from receipts/provider dashboards. Do not treat a blank as zero.

| Cost component | Estimated cost | Actual cost | Basis / note |
|---|---:|---:|---|
| Hardware | To be completed | To be completed | Use actual project-owned/purchased equipment allocation, if required by college. |
| Software | To be completed | To be completed | Core dependencies are declared in `pyproject.toml`; license and paid-plan costs require verification. |
| Cloud services / hosting | To be completed | To be completed | No deployed hosting spend is evidenced. |
| Dataset / API | To be completed | To be completed | Scenario data is fictional/local; provider API charges, if any, require receipts. |
| Development | To be completed | To be completed | Record only if required by institutional format. |
| Maintenance | To be completed | To be completed | No paid maintenance record is evidenced. |
| Other (telephony / messaging) | To be completed | To be completed | Verify number, call, tunnel, Telegram, and provider charges from actual accounts. |
| **Total** | **To be calculated** | **To be calculated** | Calculate only after all verified entries are supplied. |

**Cost-saving strategy:** use the deterministic local simulation and fictional fixtures for development and classroom demonstration; use optional external speech/telephony services only for supervised tests when configured; restrict outbound calls to consenting allowlisted participants; avoid always-on infrastructure until a deployment need and budget are approved.

## 12. SDG Contribution Log

The PDF requires selecting relevant goals rather than claiming all 17. The mappings below are **possible project alignment**, not verified contribution or outcome. The project has not measured farmer income, food security, environmental benefit, or market access impact.

### Detailed SDG evidence matrix

| SDG | Environment | Sustainability | Safety | Security | Ethics | Cost |
|---|---|---|---|---|---|---|
| **SDG 2 — Zero Hunger** | No direct environmental result measured | Agricultural decision-support is the project context; impact unmeasured | Provisional recommendations and human decision boundary | Listing details are validated; real-user data controls need further work | Intended to support clearer comparison; no farmer benefit study | Low-cost local prototype path; no cost-effectiveness study |
| **SDG 9 — Industry, Innovation and Infrastructure** | Digital workflow; resource use unmeasured | Modular prototype with provider boundaries | Failure handling and validation represented in code | Authentication/allowlists present in selected paths; review incomplete | Synthetic/role-play limitations are documented | Uses open-source Python ecosystem; actual total cost unknown |
| **SDG 12 — Responsible Consumption and Production** | No direct waste/resource impact measured | Cost/term comparison may support informed decisions; outcome unverified | Rejects incomplete or below-floor offers in defined flows | Protects price floor from buyer-agent context in hybrid path | Non-binding and no-sale boundary documented | Simulated workflow avoids live service costs during local development |
| **SDG 16 — Peace, Justice and Strong Institutions** | Not a direct contribution | Durable run/event records support traceability at prototype level | Explicit confirmation and failure statuses are designed into selected paths | Route security controls exist; production security assurance absent | Human choice, disclosure, and privacy guardrails are documented | No compliance-cost or institutional impact study |

### SDG performance matrix (provisional self-assessment)

The ratings below are a **draft design-evidence score**, not a measured impact score. Scale: 1 = very low evidence, 2 = low, 3 = moderate, 4 = high design evidence, 5 = very high/verified evidence. Ratings reflect the prototype evidence above and are subject to guide review. Overall is the arithmetic mean of the six category values, rounded to one decimal.

| SDG | Environment | Sustainability | Safety | Security | Ethics | Cost | Overall |
|---|---:|---:|---:|---:|---:|---:|---:|
| SDG 2 — Zero Hunger | 1 | 2 | 3 | 2 | 3 | 2 | 2.2 |
| SDG 9 — Industry, Innovation and Infrastructure | 2 | 3 | 3 | 3 | 3 | 3 | 2.8 |
| SDG 12 — Responsible Consumption and Production | 2 | 2 | 3 | 3 | 3 | 3 | 2.7 |
| SDG 16 — Peace, Justice and Strong Institutions | 1 | 3 | 3 | 3 | 4 | 2 | 2.7 |

These conservative ratings reflect documented design controls and the lack of measured outcomes, independent security review, and actual cost data. The project should not claim that the prototype has achieved any SDG target.

## 13. Evidence and Submission Checklist

- [ ] Complete student, guide, class, term, and official project date fields.
- [ ] Ask the guide to review weekly entries and sign the college logbook.
- [ ] Attach a dated output from the test command actually run; identify skipped tests and prerequisites.
- [ ] Attach a representative local simulation output with a visible fictional-data label.
- [ ] Attach architecture/workflow diagram and database schema evidence.
- [ ] If provider accounts were used, attach redacted health/status and call/result evidence. Remove names, phone numbers, tokens, transcripts, and other personal data unless approved for submission.
- [ ] Enter actual costs from records and calculate totals.
- [ ] Have the guide review SDG selection, ratings, and claims before submission.
- [ ] Reconcile this report with any code changes made after 8 December 2026.

## 14. Repository Evidence Index

- `README.md` — setup, local simulation, voice paths, and operation.
- `docs/PROJECT_STATUS_AND_ARCHITECTURE.md` — architecture and earlier scope snapshot; some statements may predate the latest files in the working tree.
- `docs/PROJECT_WEBSITE_BRIEF.md` — product boundaries and current demo limitations.
- `docs/EXOTEL_BOLNA_HYBRID_IMPLEMENTATION_PLAN.md` — Exotel/Bolna workflow and integration gates.
- `docs/BOLNA_SETUP_AND_EDGE_CASES.md` — demo configuration and failure handling.
- `docs/PROVIDER_CONTRACTS.md` — provider request and webhook contracts.
- `agents/`, `orchestration/`, `telephony/`, `db/`, `notifications/` — implementation modules.
- `tests/` — automated test source; source files alone do not prove a passing test run.

