# Member 1 Phase 2 handoff

23 November 2026 · SQLite checkpoint `f5e9806`. This handoff covers Auth and Sessions. The directory layout below reflects the Member 1 move to `src/` on 2 December 2026. The test results from November still belong to the commits and environments recorded at the time. [Phase 2 plan](../Architecture_Phase2/ke-hoach-trien-khai.md) · [Phase 1 contracts](phase1-member1.md#6-hiện-trạng-và-hợp-đồng-tại-mốc-phase-1)

## Code and responsibilities

Auth and Sessions each have a router, a service layer and repositories. The router validates HTTP input and maps the response. The service owns the transaction and applies the rules. Repositories run SQL and flush when they need an ID or need to surface a constraint error.

- Auth keeps its routes, schemas and JWT middleware together. Its dependencies create the service and token issuer. The user repository handles account data, and the profile reader returns only ID, display name, skill level and gender. Sessions and Matching use that profile projection. [Auth dependencies](../../src/modules/auth/dependencies.py) · [Profile reader](../../src/modules/auth/repositories/profiles.py)
- Sessions separates session routes from participation routes. The services handle lifecycle commands and detail reads. The repositories are split the same way, with a mapper for participation records and a separate file for the eligibility and transition rules. [Session routes](../../src/modules/sessions/routers/sessions.py) · [Participation routes](../../src/modules/sessions/routers/participations.py) · [Rules](../../src/modules/sessions/rules.py)
- Each Sessions provider creates one Unit of Work. The command repositories, profile and venue readers, and Matching writer use the session from that Unit of Work. Discovery and Matching still obtain services from the remaining providers in `app/composition.py`. [Sessions dependencies](../../src/modules/sessions/dependencies.py) · [Discovery and Matching providers](../../app/composition.py)
- `src.main:app` is the entry point and the Docker image uses it by default. `app.main:app` imports the same application for callers that still use the previous import path. [Entry point](../../src/main.py) · [Dockerfile](../../Dockerfile)

## Transactions and lifecycle rules

| Operation | Transaction behavior |
| --- | --- |
| Register | Validate input and hash the password before opening the write transaction. The service checks the normalized email, inserts the user and commits. Duplicate email returns `409 EMAIL_ALREADY_EXISTS`. |
| Log in | Read the user ID and password hash in a short read transaction. Verify the password after that transaction closes and issue a token on success. An unknown email and an incorrect password both return `401 INVALID_CREDENTIALS`. |
| Create or cancel a session | Check the rules, apply the changes and build the detail response inside the write transaction. Commit before returning. |
| Read session details | Read the session, host, venue and roster within one read transaction. This gives SQLite a single snapshot. Create and cancel reuse the detail reader inside their existing write transaction. |
| Join, approve, reject or withdraw | Check the state, apply changes and read the response in the same write transaction. Commit before returning. |

SQLite opens writes with `BEGIN IMMEDIATE`. A failed write or commit rolls back pending changes. Lock contention returns `503 DATABASE_BUSY` with `Retry-After: 1`. Unexpected technical failures return a redacted `500 INTERNAL_ERROR`. [Auth service](../../src/modules/auth/services/auth.py) · [Session service](../../src/modules/sessions/services/sessions.py) · [Participation service](../../src/modules/sessions/services/participations.py) · [Unit of Work](../../src/common/unit_of_work.py) · [Error handlers](../../src/common/error_handlers.py)

Creating a session inserts its host as `ACCEPTED` in the same transaction, so the host already uses one place. Joining stores `gender_at_join` and `quoted_fee_vnd`. Approval rechecks eligibility, capacity and schedule conflicts while keeping those two values from the join. [Session repository](../../src/modules/sessions/repositories/sessions.py) · [Approval regression test](../../tests/sessions/test_service.py)

An authorized repeat of cancel or withdraw returns the original `cancelled_at`, including after the start time. An ownership check still runs on each request. Cancelling a session cancels active participations and keeps rejected records in the history. [Cancel and withdraw tests](../../tests/integration/test_main.py) · [Participation service tests](../../tests/sessions/test_service.py)

Creating a session closes the host's active Matching requests that overlap the booking. Approving a player closes that player's overlapping active requests. Both use the current transaction and record `CONFIRMED`. A failure rolls back both changes. Cancelling or withdrawing leaves earlier Matching closures in place. [Matching writer](../../app/features/matching/matching_request_writer.py) · [Rollback tests](../../tests/integration/test_member1_baseline.py)

## HTTP access

- `GET /sessions` is public when `host_me` is omitted or false. With `host_me=true`, the caller needs a valid JWT and gets only the sessions they host. The truthy spellings are `true`, `1`, `yes`, `on`, `t` and `y`, case-insensitively.
- `GET /sessions/{session_id}` requires a valid JWT. The host sees `management`. Other viewers receive `management: null`. Each viewer sees their own `my_participations`, including history.
- A protected route returns `401 UNAUTHORIZED` for missing or invalid authentication before validating the request. A supplied invalid token also returns `401` on public routes.
- Invalid register or create-session input returns `422 VALIDATION_ERROR` before acquiring the SQLite write lock. Create-session still requires authentication. A valid request that times out on the lock returns `503 DATABASE_BUSY`.

The route-policy test compares the policy table with the HTTP methods and paths registered in FastAPI, including the documentation routes. The service checks ownership of the session or participation. [Route access table](../../src/modules/auth/route_access.py) · [JWT middleware](../../src/modules/auth/middleware.py) · [Route-policy tests](../../tests/auth/test_jwt_middleware.py)

## Verification and PostgreSQL handoff

The SQLite checkpoint `f5e9806` recorded **411 passing tests**. The suite covers commit failure, password work outside transactions, privacy for different viewers, consistency with the detail response, and lifecycle races on SQLite. [Commit-failure and privacy tests](../../tests/integration/test_member1_baseline.py) · [Auth integration tests](../../tests/auth/test_integration.py) · [Lifecycle race tests](../../tests/sessions/test_concurrency.py)

On 2 December 2026, the suite recorded **418 passed and 12 skipped**. The skipped cases require `MATCHMATE_TEST_POSTGRES_URL`. The local Docker daemon was unavailable, so the container build, PostgreSQL and HTTPS checks are pending for this revision. The OpenAPI document matched the one generated at `210ca32`. The HTTP demo passed against `src.main:app` on Uvicorn with a temporary SQLite database, including JWT rejection, ownership checks and the session lifecycle. Ruff lint, formatting, the architecture checker and `git diff --check` passed.

To rerun the suite from the repository root, install `requirements-load.txt` and run the commands below. On Windows PowerShell, set `$env:PYTHONUTF8 = '1'` before launching Python so the tests and their child processes use UTF-8.

```bash
python -m pytest -q -rs
python -m ruff check app src tests scripts migrations
python -m ruff format --check app src tests scripts migrations
python -m scripts.check_architecture
git diff --check
```

Phase 3 documents the PostgreSQL lock order, data rereads after lock waits, consistent detail snapshot and HTTPS permission checks. [Phase 3 handoff](phase3-member1.md) · [Data and lock design](../Architecture_Phase2/du-lieu-va-nhat-quan.md)
