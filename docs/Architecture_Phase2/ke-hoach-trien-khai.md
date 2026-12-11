# MatchMate Phase 2 implementation plan

**Team of 3 · Kickoff Monday, 16 November 2026 · Implementation deadline Friday, 27 November 2026 at 17:00 Vietnam time (UTC+7).**

The team will deliver a single deployable modular monolith, a tested PostgreSQL migration, and an HTTPS demo deployment with evidence for consistency, access control, and recovery. **Friday, 20 November** is the week-one checkpoint for the SQLite refactor and PostgreSQL migration trial. All three members will benchmark together after integration.

The sections below preserve the original rollout plan. The 2 December 2026 integration uses three layers per module, local dependency providers, and a first-valid function in Matching. See the [Member 3 handoff](../Implementation/phase3-member3.md) for the current layout and lock protocol.

## Delivery scope agreed on 11 December 2026

The leader selected one HTTPS → API → PostgreSQL stack in `compose.yaml`. Mutation audit is delivered as a documented policy and future proposal. Performance acceptance uses the existing Kaggle A/C report. Variant B and the additional experiments in the original design have not been measured in this delivery. [A/C report](../../result/bao-cao-benchmark-postgresql.md) · [Final handoff](../Implementation/phase4-final.md)

Implementation checkboxes below were reconciled against the member handoffs and the [11 December integration verification](../Implementation/phase4-final.md). The original A/B/C experiment design remains below for reference; current performance acceptance is A/C as agreed above.

## Ownership

| Owner | Workstream | Deliverable |
| --- | --- | --- |
| **Member 1** | **Identity and Sessions application architecture** | Own Unit of Work boundaries, the Identity profile interface, Sessions lifecycle policies and locking, and route/object authorization. Call Matching's writer through a port in the same transaction as session creation or approval. |
| **Member 2** | **Persistence, deployment, and recovery** | Own SQLAlchemy adapters, dialect-specific constraints, locking primitives, versioned migration, history import, PostgreSQL CI, the Compose topology, readiness, and backup/restore. |
| **Member 3** | **Catalog, Matching, and Discovery architecture** | Own venue ownership and read contracts, the first-valid Strategy, the matching writer adapter, read/command separation, and module boundary tests. Own ingress configuration and request telemetry for the demo. |

## Architecture scope and ownership

| Proposal area | Planned application in MatchMate | Owner and checkpoint |
| --- | --- | --- |
| **§3.1–3.4 · Modules, layers, dependencies** | Identity owns accounts, credentials, tokens, and a minimal `PlayerProfileReader` DTO. Catalog owns venues and active status. Sessions owns bookings and participations. Matching owns requests and group selection. Discovery exposes venue/session search as a read facade. Each module separates API, application, domain, and infrastructure responsibilities where needed. The composition root wires adapters into ports. | Member 1 owns Identity, Sessions, and wiring. Member 3 owns Catalog, Matching, Discovery, and import tests. Review on **20 Nov**. |
| **§4.1 · Repository, Unit of Work, Data Mapper, Strategy, and Policy** | Use cases control commit/rollback and speak through business-oriented repository ports. SQLAlchemy stays in adapters and mappers return domain objects or DTOs. Sessions uses host-defined skill bounds and eligibility. Matching uses group rank spread and group budget and keeps first-valid selection. | Member 1 owns use cases and Sessions policies, Member 2 owns persistence/mapping, and Member 3 owns Matching policies and Strategy. Verify the SQLite path on **20 Nov** and PostgreSQL on **24 Nov**. |
| **§4.1 · Logical CQRS** | Separate write use cases from read adapters over the same DB. Search/detail return DTOs. Query code may join module data through agreed read contracts. Read paths needing a consistent snapshot use one statement or an explicit snapshot transaction. | Members 1 and 3 own the Sessions detail and Discovery read paths respectively. Verify contracts and snapshot behavior by **24 Nov**. |
| **§3.3 and §5 · Deployment, Gatekeeper, and operations** | Run HTTPS reverse proxy → one API → PostgreSQL. Keep the API, database, and metrics on private networks. Run migration once before rollout. Keep liveness distinct from DB readiness and demonstrate rate limiting, telemetry, and recovery. | Member 2 owns deployment, CI, and recovery. Member 3 owns ingress and telemetry. Member 1 owns backend auth policy. Demonstrate by **27 Nov**. |
| **§4.2–4.4 · Evidence-based extensions** | Revisit Redis if repeated reads dominate. Consider outbox with a worker when notifications enter scope, or matching process isolation when profiling shows CPU pressure. Distributed options require their own evidence and decision. | All three review after the shared benchmark. |

## Phase 1 · Contracts and regression tests · 16–17 November

Phase 1 closed on 19 November 2026. The [consolidated Phase 1 report](../Implementation/phase1.md) records the contracts, fixtures, test evidence, and operational decisions.

**Member 1 — Application transactions**

- [x] Trace where transactions currently start and commit in Auth and Sessions. List the lifecycle commands and the invariants each command must preserve.
- [x] Run the existing lifecycle and Auth tests. Capture expected responses for invalid payloads, unauthenticated callers, duplicate requests, and repeated withdraw/cancel. Identify where a commit failure needs a regression test.
- [x] Agree with Member 2 on the Unit of Work and the operations for locking sessions and users. Own the application-facing contract in `app/domain/ports.py` and the Sessions contracts.
- [x] Inventory Identity's profile consumers and existing route access rules, including public searches with authenticated modes. Agree with Member 3 on the profile DTO and the Catalog venue-status contract needed by Sessions.

**Member 2 — PostgreSQL persistence**

- [x] Inspect `app/db/session.py`, `models.py`, `types.py`, and `unit_of_work.py`. List the SQLite-specific engine settings, timestamp type, Boolean checks, and partial indexes that need PostgreSQL equivalents.
- [x] Start a local PostgreSQL instance. Prepare a SQLite copy with accepted and historical participations and replaced matching requests. Record expected counts and representative values for import verification.
- [x] Agree on which operations need row locks, how lock timeouts surface through the adapter, and how tests will obtain independent database connections.
- [x] Sketch the Compose topology and one-shot migration job. Choose a demo backup location outside the application volume/host and record the recovery targets the team will test.

**Member 3 — Matching and Discovery**

- [x] Trace the create-matching command and the venue/session read queries in `app/features/discovery/`. Record current endpoint responses, candidate order, tie-breaking, replacement behavior, and session-detail privacy rules.
- [x] Prepare matching cases for no candidates, too few candidates, no valid group, and multiple valid groups. Agree with Member 1 on the port for closing overlapping requests inside the caller's Unit of Work.
- [x] Define Catalog-owned venue data and Discovery's allowed read joins. Agree with Member 2 on the ingress entry point, private networks, and telemetry fields needed by the benchmark.

## Phase 2 · SQLite refactor and PostgreSQL migration trial · 18–20 November

**Member 1 — Application transactions**

- [x] Move adapter construction out of the session router. Have the application use case open and commit its Unit of Work, with dependencies responsible for wiring. Ensure failed commits propagate as errors and mutations roll back.
  - `POST /sessions` now returns `422` for an invalid payload even when the SQLite write lock is held.
- [x] Move password hashing and verification outside the corresponding database transactions. Preserve authentication precedence and document any agreed change in 422/503 ordering after moving validation ahead of write transactions.
  - `POST /auth/register` returns `422` for invalid input even when the SQLite write lock is held. A valid request still returns `503` if the lock times out. Protected routes still authenticate before validating input.
- [x] Verify create-session still creates the host's accepted participation, approval preserves fee and gender snapshots, and repeated cancel/withdraw retains its current behavior. Connect create and approve to the matching writer through the agreed port.
- [x] Expose a minimal `PlayerProfileReader` from Identity so Sessions and Matching consume profile DTOs without credential fields. Wire it, `Clock`, and repository adapters in the composition root. Extract and unit-test the Sessions eligibility and transition rules with fakes where useful.
- [x] Separate Sessions detail reads from lifecycle commands. Preserve host-only `management` and each viewer's `my_participations`. Declare public/protected route access policies and cover conditional authentication behavior.
  - [Route access policies](../../src/modules/auth/route_access.py) cover every registered HTTP route. Session search requires authentication when `host_me` is true.

**Member 2 — PostgreSQL persistence**

- [x] Add PostgreSQL connection configuration and versioned schema migrations. Port the timestamp and Boolean handling, foreign keys, and unique predicates for active participation and matching requests.
- [x] Import a SQLite copy in foreign-key order, preserve IDs and history, and advance sequences beyond imported values. Compare counts and spot-check timestamps, state, and historical records.
- [x] Prepare real PostgreSQL test fixtures and implement the lock primitives against the agreed contract. Provide startup and migration commands for the other members.
- [x] Keep queries and row locks in persistence adapters. Reuse mappers to return domain values and DTOs, and configure bounded pool, lock, and statement timeouts with dialect-appropriate error handling.

**Member 3 — Matching and Discovery**

- [x] Extract the first-valid Strategy into a pure function or class with deterministic candidate ordering. Use the cases from Phase 1 to verify the same selected group and the same no-match responses.
- [x] Separate matching mutation code from Discovery's read path. Supply the matching writer implementation using the caller's transaction. Verify Discovery DTOs and privacy behavior.
- [x] Extend `tests/test_architecture.py` to cover dependency direction, module cycles, and direct imports of another module's internal adapters.
- [x] Move venue ownership and active-status access behind a Catalog contract. Keep Discovery's search joins and DTO mapping in read adapters and verify filter, pagination, and response compatibility. Keep group rank spread and group budget tests distinct from Sessions eligibility tests.
- [x] Draft the reverse proxy configuration for local TLS, body size limits, request timeouts, and rate limiting. Plan how limits keyed by authenticated user or normalized account identifier will be enforced with backend-validated data.

Member 3 completed the SQLite refactor and local HTTPS ingress on **22 November 2026**.
The [handoff report](../Implementation/phase2-member3.md#14-bàn-giao-phase2-sqlite-ngày-22112026) records tests,
demo evidence, and the Identity reader/wiring support. PostgreSQL validation continues in Phase 3.

**Checkpoint on 20 November.** Demo create → join → approve and matching on the refactored SQLite build. Show the matching Strategy tests and PostgreSQL trial import checks. Record this refactored SQLite commit for the later benchmark.

## Phase 3 · PostgreSQL integration · 23–24 November

**Member 1 — Application transactions**

- [x] Wire locks into join, approve/reject, and withdraw in session-then-user order. For cancellation, take the session lock first, then lock affected users by ascending ID. For creation, lock the host user before checking overlap and inserting the new session.
- [x] Re-read time and relevant database state after locking. Check authorization, status, available places, and schedule overlap before writing. Include matching closure in the create/approve transaction.
- [x] Run the first PostgreSQL lifecycle race checks with Member 2's fixtures and review the committed state after both requests finish.
- [x] Verify the Sessions detail response on PostgreSQL reads a consistent snapshot when it combines queries. Add route-policy coverage that fails when a new endpoint lacks an access declaration. Verify backend JWT and host/owner checks protect mutations behind ingress.

**Member 2 — PostgreSQL persistence**

- [x] Connect the application to PostgreSQL through environment configuration. Verify lock calls use the same database transaction as the mutation, and confirm lock timeout and rollback behavior with independent connections.
- [x] Add a reproducible migration and startup smoke test to the existing Compose/CI setup. Run the import on a fresh database and confirm a new insert receives a valid ID after import.
- [x] Run migration as a single job before API startup. Smoke-test the same pinned candidate image in both services. Keep `/health` for liveness and a bounded database readiness probe. Publish only ingress ports in the demo topology.
- [x] Add connection acquisition, row lock acquisition and transaction duration histograms for the shared benchmark. Wire lint, architecture tests, SQLite regressions and PostgreSQL integration into CI.

[Member 2 handoff and local verification · 3 December 2026](../Implementation/phase3-member2.md)

**Member 3 — Matching and Discovery**

- [x] Acquire the same user lock in matching creation, check the user's accepted schedule, and replace the active request within one transaction. Keep overlapping-request closure in the caller's Unit of Work.
- [x] Run the HTTP suggestion corpus on SQLite and PostgreSQL. Test matching against session creation and approval on both databases, then check that the final committed state has no conflicting active matching request.
- [x] Verify IP limits at ingress and account/user limits in the API. Trust forwarding headers only from ingress. Correlate responses with request logs and verify HTTP and Matching histograms use bounded labels.

[Member 3 handoff and verification · 6 December 2026](../Implementation/phase3-member3.md)

**Checkpoint on 24 November.** The integrated build runs create → join → approve and matching against PostgreSQL. Both lifecycle and matching tests use the same documented lock protocol and reproducible test setup.

## Phase 4 · Verification and delivery · 25–27 November

**Member 1 — Application transactions**

- [x] Complete the last-slot and same-user overlap race repetitions. Also test approve versus cancel/withdraw, create-session versus approve, and a lock wait that crosses the session start time.
  - On 6 December 2026, PostgreSQL 16.15 passed 1,000 runs of each booking race and all four additional lifecycle checks. The 2,004 tests recorded zero capacity violations, overlapping `ACCEPTED` bookings, or infrastructure timeouts. The local JUnit report is `artifacts/member1-phase4/concurrency-postgres.xml`. [Sessions concurrency tests](../../tests/sessions/test_concurrency.py)
  - To reproduce, set `MATCHMATE_TEST_POSTGRES_URL` as in the [PostgreSQL test setup](../Implementation/phase3-member2.md#migration-và-nhập-lịch-sử-sqlite) and set `MATCHMATE_SESSION_RACE_REPETITIONS=1000`. Run `python -m pytest -q tests/sessions/test_concurrency.py -k postgres --junitxml=artifacts/member1-phase4/concurrency-postgres.xml`.
- [x] Inject a failure between the participation update and matching closure, then verify rollback. Submit the lifecycle test results and a short walkthrough of the transaction boundaries.
  - On 6 December 2026, SQLite and PostgreSQL 16.15 each passed two HTTP rollback cases. A real database `CHECK` failed after the approval update, once before Matching closure and once after it. Both paths returned `500 INTERNAL_ERROR`. A fresh read found the participation back at `PENDING` with no decision timestamp and the Matching request at `ACTIVE` with no closure reason or timestamp. [Rollback test](../../tests/sessions/test_api.py)
  - Approval locks the session and then the player, flushes the participation update, closes overlapping Matching requests in the same Unit of Work, and commits after reading the response details. Creation locks the host and commits the session, the host's `ACCEPTED` participation, and Matching closure together. Cancellation locks the session and then affected users in ascending ID order, and commits the cancellation of the session and its active participations together. An exception before commit rolls back the Unit of Work. [Lifecycle lock order](../Implementation/phase3-member1.md#booking-locks) · [Participation service](../../src/modules/sessions/services/participations.py) · [Sessions service](../../src/modules/sessions/services/sessions.py)
  - With the PostgreSQL test URL set, run `python -m pytest -q tests/sessions/test_api.py -k test_check_failure_rolls_back_approval_and_matching --junitxml=artifacts/member1-phase4/rollback.xml`. The local full-suite report is `artifacts/member1-phase4/lifecycle-regression.xml`.
- [x] Exercise outsider requests for session detail, approval, withdrawal, and cancellation. Verify rejected requests leave data unchanged. Verify that credentials stay outside the image/logs and document the key-rotation and mutation audit policy with Members 2 and 3.
  - SQLite and PostgreSQL 16.15 confirmed that session detail requires a valid JWT and hides management data and other users' participations from outsiders. Outsider approval, rejection, withdrawal, and cancellation returned `403`. Fresh reads after each denial matched the saved state, including the overlapping Matching request. [Access tests](../../tests/integration/test_member1_baseline.py)
  - The local HTTPS check used Nginx and Uvicorn with synthetic credentials and exercised sign-in, JWT rejection, an injected `500`, and key rotation. The API and ingress logs and error responses excluded the synthetic private values. Evidence is in `artifacts/member1-phase4/https-credentials.json` and `artifacts/member1-phase4/access-and-logs.xml`.
  - On 7 December, Member 3 reviewed redaction and request correlation for key rotation and mutation auditing. The candidate image passed the credential check on local Docker. On 11 December, the leader accepted audit as a proposal within the delivery scope; persistent storage and a lookup API are not implemented. [Operations runbook](../cai-dat-va-tai.md#luân-chuyển-khóa-jwt-và-audit-thao-tác-ghi) · [Member 3 evidence](../Implementation/phase4-member3.md#kiểm-tra-sau-khi-tích-hợp-main-ngày-07122026)

**Member 2 — PostgreSQL persistence**

- [x] Re-run migration and integrity checks from a clean database with representative history. Check foreign keys, partial index predicates, timestamp round-trips, and sequences. Save a backup, restore it into a second database, and smoke-test the restored data.
- [x] Submit migration/setup and backup/restore commands, verification results, and recorded restore time.
- [x] On the demo stack, interrupt the DB, observe readiness and rollback, restart the API after the DB recovers, and rehearse application rollback against a compatible schema. Record detection, restart, and recovery times. Keep the restore target separate from the backup source. [Local outage and image rollback evidence](../Implementation/phase4-member2.md#diễn-tập-mất-postgresql-và-quay-lui-image)

**Member 3 — Matching and Discovery**

- [x] Re-run Strategy parity, repeated-request, privacy, and architecture tests on the integrated build. Check that a failed matching replacement preserves the prior request and that a successful booking closes only the overlapping active request.
- [x] Submit matching test evidence and demo how the Discovery query and Matching command paths are separated.
- [x] Demonstrate TLS, `429` with retry metadata under a configured burst, and redacted request/error logs. Trace one request through its correlation ID. Show one forbidden layer import caught by the architecture test. Run the Matching corpus through the API after moving the first-valid function into the service layer.

[Member 3 handoff and verification evidence · 6 December 2026](../Implementation/phase4-member3.md)

**Submission on 27 November at 17:00 Vietnam time.** All three review the integrated build, record its commit, and deliver the run instructions and verification evidence together.

## Acceptance and demo evidence

| Area | Evidence |
| --- | --- |
| **QA-01 · Consistency** | With independent PostgreSQL connections, record zero over-capacity and overlapping `ACCEPTED` bookings over at least 1,000 repetitions each of the last-slot and same-user overlap races. Record infrastructure timeouts separately. Demonstrate rollback on failure and atomic session cancellation and matching closure. Validate imports against foreign keys, counts, UTC timestamps, partial uniqueness, and sequences. |
| **QA-02 · Performance** | Under the agreed 11 December scope, use the existing Kaggle A/C comparison with matched workloads and resource limits. Publish successful throughput, latency, errors and invariants, and disclose the unmeasured B variant and additional experiments. Treat the proposal's latency/error targets as hypotheses to review after the Kaggle baseline. |
| **QA-03 · Modifiability** | Show the five module boundaries and an architecture test that catches a forbidden layer import. Verify eligibility and capacity with SQLite and PostgreSQL. Verify DTO-only reads and compatible matching results on the fixed corpus. |
| **QA-04 · Security** | Preserve 401 precedence on protected routes and document any agreed 422/503 priority change. Show coverage for public/protected routes, authorization denial before mutation, redacted logs/errors, and a configured burst returning `429` with retry metadata over HTTPS. |
| **QA-05 · Recovery and observability** | Show a request/error linked by correlation ID, DB loss causing readiness failure, and restoration into a fresh DB. Record actual times against the proposal's initial targets of 30 sec for DB-loss detection, 60 sec for API recovery once the DB is healthy, 30 min RTO, and 24 h RPO if daily backups are configured. |

If PostgreSQL integration slips past 24 November, prioritize migration and the last-slot, schedule-overlap, and matching-closure tests. At submission, show the verified SQLite checkpoint alongside any completed PostgreSQL evidence and identify outstanding checks. Treat the integrated PostgreSQL build as a test deployment until the cutover criteria in the ADR are met.

## Shared benchmark after implementation

This is ADR milestone **M3**. All three members will run and review it together after implementation. M0 records the baseline commit and current behavior so the original performance baseline can be measured during the same shared session as the other variants.

- Compare **A** (original SQLite commit), **B** (module and transaction refactor on SQLite), and **C** (PostgreSQL with row locks). Keep worker count and limits fixed. Match seed, dataset, load settings, and measurement windows, and use a fresh DB for each run. Record the actual Kaggle CPU and memory limits. Keep ingress settings equivalent across compared runs and measure the rate-limited configuration separately if it changes the workload.
- Prioritize lifecycle 50/100 virtual users. Include lifecycle and Discovery read runs at 10/50/100 users, separate login/register measurements, and matching at 10/50/100/200 candidates with no-solution cases. Pre-issue tokens for lifecycle and read runs. Follow the baseline document for warm-up, repetitions, metrics, and reporting runs that fail to reach the measurement window.
- Review query plans, lock wait, transaction duration, and matching candidate counts before choosing a tuning change. Benchmark an index or Strategy optimization as its own variant and confirm the same API results. Test any two-replica variant separately after correctness checks, with the same total resource and DB connection budgets. A change to matching completion or failure semantics needs an ADR before moving computation outside its transaction.

Sources and follow-up scope are covered in the [architecture overview](README.md), [architecture proposal](de-xuat-kien-truc.md), [data and consistency design](du-lieu-va-nhat-quan.md), [ADR and milestones](adr-va-lo-trinh.md), and [Kaggle CPU benchmark plan](danh-gia-hieu-nang-baseline.md).
