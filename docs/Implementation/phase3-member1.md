# Member 1 Phase 3 handoff

> Các lệnh Compose mang tên phase/member trong tài liệu này ghi cấu hình lịch sử. Luồng chạy hiện tại dùng một [compose.yaml](../../compose.yaml), xem [hướng dẫn vận hành](../cai-dat-va-tai.md).

30 November 2026 · PostgreSQL integration through `0de8b78`. Member 1 added PostgreSQL row locks to the Sessions lifecycle and checked the saved state after concurrent requests. The source links reflect the directory move on 2 December 2026. [Phase 3 checklist](../Architecture_Phase2/ke-hoach-trien-khai.md#phase-3--postgresql-integration--2324-november) · [Phase 2 handoff](phase2-member1.md)

## Booking locks

PostgreSQL writes use `READ COMMITTED`. The Auth and Sessions repositories choose the row to lock. The Unit of Work runs `SELECT ... FOR UPDATE` on their transaction connection. The session lock serializes decisions about its state and capacity. The user lock serializes decisions about that user's confirmed schedule across sessions. Both locks last until commit or rollback. SQLite uses `BEGIN IMMEDIATE` to serialize writers. [Unit of Work](../../src/common/unit_of_work.py) · [Lock design](../Architecture_Phase2/du-lieu-va-nhat-quan.md)

| Operation | Order and checks |
| --- | --- |
| Create a session | Lock the host. Check time, venue, eligibility and schedule. Insert the session and the host's `ACCEPTED` participation in one transaction. |
| Join | Lock the session, then the player. Check that the session is open, has room and the player is eligible. Check for active participation or an overlapping confirmed booking before inserting `PENDING`. |
| Approve or reject | Look up the IDs, lock session then player, and reload participation. Check host, `PENDING` state and open session. Approval also checks eligibility, capacity and overlap before writing `ACCEPTED`. Rejection writes `REJECTED`. |
| Withdraw | Lock session then player. Check owner, participation status and session timing. An authorized repeat returns the previous cancellation. |
| Cancel a session | Lock the session. For the host's request, lock affected `PENDING` or `ACCEPTED` users in ascending ID order. Check permission and timing before cancelling the session and its active participations together. |

Services read the clock and reload the relevant rows after taking locks. In a decision or withdrawal, the first participation lookup supplies the IDs needed for locking. A `PENDING` participation uses no place. [Session service](../../src/modules/sessions/services/sessions.py) · [Participation service](../../src/modules/sessions/services/participations.py) · [Lifecycle rules](../../src/modules/sessions/rules.py)

Creating a session or approving a player calls `close_overlapping()` with the same Unit of Work as the booking. The Matching writer records `CONFIRMED` on overlapping active requests. In the rollback test, an injected failure after approval and Matching closure left the participation `PENDING` and the request `ACTIVE`. Matching creation uses the same user lock. [Member 3 integration](phase3-member3.md) [Sessions dependencies](../../src/modules/sessions/dependencies.py) · [Matching writer](../../src/modules/matching/repositories/closures.py) · [Rollback test](../../tests/sessions/test_api.py) · [Integration checklist](../Architecture_Phase2/ke-hoach-trien-khai.md#phase-3--postgresql-integration--2324-november)

## Detail reads and access checks

`GET /sessions/{session_id}` reads the session, host, venue and roster in one `REPEATABLE READ, READ ONLY` transaction. The test pauses the roster query, cancels the session in a separate request and resumes the read. The first response sees the pre-cancellation state. The next GET sees a cancelled session, a cancelled roster and zero accepted participations. Running the test with `READ COMMITTED` produced a mixed state. [Detail service](../../src/modules/sessions/services/details.py) · [PostgreSQL endpoint test](../../tests/integration/test_member2_postgres.py#L133)

The `ROUTE_ACCESS` test reports missing, stale and invalid declarations. It caught a temporary route hidden from OpenAPI. The table covers public, authenticated and conditional `host_me` access. [Route policies](../../src/modules/auth/route_access.py) · [Policy tests](../../tests/auth/test_jwt_middleware.py#L25)

In the HTTPS demo, missing and invalid tokens returned `401 UNAUTHORIZED`. A valid non-host token returned `403 FORBIDDEN` when approving, rejecting or cancelling. A valid token from someone other than the participation owner returned `403` when withdrawing it. A fresh GET confirmed the denied writes left the data intact. The host could approve and cancel, and the owner could withdraw. [JWT middleware](../../src/modules/auth/middleware.py) · [HTTPS demo](../../scripts/demo.py#L144)

## Recorded PostgreSQL results

On 25 November 2026, the full suite with Docker PostgreSQL recorded **415 passed** and **12 skipped** because the optional load-test dependencies were absent. The four lifecycle races run on SQLite and on PostgreSQL when configured. The PostgreSQL fixture migrates a temporary database for each case and removes it at teardown. Each race waits for both operations, then reads the saved rows in a fresh database session. [PostgreSQL fixture](../../tests/conftest.py) · [Concurrency tests](../../tests/sessions/test_concurrency.py#L47)

| Race | Saved state |
| --- | --- |
| Two approvals for the last place | The host and one player are `ACCEPTED`. The other response is `SESSION_FULL` and its participation stays `PENDING`. |
| Two overlapping approvals for one player | One participation is `ACCEPTED`. The other response is `TIME_CONFLICT` and its participation stays `PENDING`. |
| Approval versus withdrawal | The player ends `CANCELLED` and only the host is `ACCEPTED`. A forced wait also verified `INVALID_STATE` when withdrawal committed first. |
| Approval versus cancellation | The session and all active participations end `CANCELLED`. |

A controlled lock wait advanced the clock to the session start. Join returned `SESSION_ALREADY_STARTED` and inserted no participation. The HTTPS demo passed on a temporary Nginx, API and PostgreSQL 17 stack with only the HTTPS ingress port published. The ingress check also verified rejection of spoofed identity headers and the configured `413` and `429` responses. [PostgreSQL lock-wait tests](../../tests/integration/test_member2_postgres.py#L191) · [Ingress checks](../../scripts/check_ingress.py)

## Repeat the checks

Set up the [API and PostgreSQL stack](../cai-dat-va-tai.md#luồng-chạy-chính) and install `requirements-dev.txt` in the Python environment that runs pytest. Set `MATCHMATE_TEST_POSTGRES_URL` to the host-facing test server address with a role that has `CREATEDB`. The API container connects over the Compose network at `postgres:5432`. [PostgreSQL Compose](https://github.com/ncmanh-uet/matchmate-backend/blob/7482d98/compose.postgres.yaml)

```bash
python -m pytest -v tests/sessions/test_concurrency.py -k postgres
python -m pytest -q tests/integration/test_member2_postgres.py tests/auth/test_jwt_middleware.py
python -m pytest -q -rs
```

For the HTTPS run, put PostgreSQL on the ingress backend network, apply the migrations and seed venues before starting the API. Run the demo and ingress checks with the generated local CA. [HTTPS setup](phase2-member3.md#15-hướng-dẫn-ingress-https-local) · [Ingress Compose](https://github.com/ncmanh-uet/matchmate-backend/blob/7482d98/compose.ingress.yaml)

```bash
python -m scripts.demo --base-url https://localhost:8443 --ca artifacts/ingress-tls/fullchain.pem
python -m scripts.check_ingress --url https://localhost:8443 --ca artifacts/ingress-tls/fullchain.pem
```

The PostgreSQL and HTTPS results above are from the November integration. See the [Phase 2 handoff](phase2-member1.md#verification-and-postgresql-handoff) for the December directory-change checks. Phase 4 still tracks the 1,000-repetition acceptance runs for last-place and overlapping approvals, plus the create-versus-approve race. [Verification plan](../Architecture_Phase2/ke-hoach-trien-khai.md#phase-4--verification-and-delivery--2527-november)
