# Member 1 Phase 4 handoff

Update, 11 December 2026: the actual candidate image credential check, JWT rotation and HTTPS checks passed locally. The leader accepted mutation audit as a documented proposal. These close the open local acceptance items recorded below. The full regression run now has 520 passing tests and no skips; the older results remain as historical evidence. CI configuration was updated but GitHub Actions was not run from this workspace. See the [final integration handoff](phase4-final.md).

6 December 2026 · Verified on integration commit `87a7032` with Member 1’s Phase 4 changes. The local runs used Python 3.12.3, SQLite, and PostgreSQL 16.15. The concurrency and rollback items are complete. Access control, log redaction, and local JWT rotation passed. The release-image check and team review remain open. [Phase 4 checklist](../Architecture_Phase2/ke-hoach-trien-khai.md#phase-4--verification-and-delivery--2527-november)

## 1. Sessions concurrency

The PostgreSQL acceptance run passed **2,004 cases**. Each repetition seeded a fresh migrated database, started both commands on independent connections, and read back committed rows after both commands finished. The run recorded zero over-capacity bookings, zero overlapping `ACCEPTED` bookings, and zero infrastructure timeouts. [Concurrency tests](../../tests/sessions/test_concurrency.py) · [PostgreSQL test fixture](../../tests/conftest.py)

| Scenario | Runs | Verified outcome |
| --- | ---: | --- |
| Two approvals compete for the last place | 1,000 | One player is `ACCEPTED`. The other gets `SESSION_FULL` and stays `PENDING`. |
| Two hosts approve one player into overlapping sessions | 1,000 | One booking is `ACCEPTED`. The other gets `TIME_CONFLICT` and stays `PENDING`. |
| Approval versus withdrawal | 1 | The player’s participation ends `CANCELLED`. Only the host remains `ACCEPTED`. |
| Approval versus session cancellation | 1 | The session and its active participations end `CANCELLED`. |
| Creation versus approval for the same player and time window | 1 | One command succeeds. The other gets `TIME_CONFLICT`. The player has one confirmed booking. |
| A join waits for a lock until the session starts | 1 | Join returns `SESSION_ALREADY_STARTED` and inserts no participation. |

## 2. Rollback and transaction boundaries

Four HTTP tests passed across SQLite and PostgreSQL. The test confirms the participation has reached `ACCEPTED` inside the write transaction, then triggers a database `CHECK` failure by attempting to set a negative quoted fee. One case fails before Matching closure and the other fails after Matching has reached `CLOSED` with reason `CONFIRMED`. Both return a generic `500 INTERNAL_ERROR`. A fresh database session finds the participation back at `PENDING` with its original fee and an empty `decided_at`. The Matching request is `ACTIVE` with empty `closed_reason` and `closed_at`. [HTTP rollback test](../../tests/sessions/test_api.py)

- **Approval** locks the session and then the player. It rechecks authorization, state, capacity, and overlap before flushing the decision. Matching closes overlapping requests on the same connection. The use case reads the response details, then commits both writes together. [Participation service](../../src/modules/sessions/services/participations.py) · [Matching writer](../../src/modules/matching/repositories/closures.py)
- **Creation** locks the host and commits the new session, the host’s `ACCEPTED` participation, and Matching closure together. **Cancellation** locks the session and then affected users in ascending ID order. It commits cancellation of the session and its active participations together. An exception before commit rolls back the Unit of Work. [Sessions service](../../src/modules/sessions/services/sessions.py) · [Phase 3 lock protocol](phase3-member1.md#booking-locks)

## 3. Access control and credentials

On both databases, session detail returned `401` for missing or invalid tokens. A signed-in outsider received `200` with no host management data and an empty `my_participations` list. Outsider approval, rejection, withdrawal, and cancellation returned `403`. After each denial, a fresh database snapshot matched the original rows, including the active overlapping Matching request. [Access tests](../../tests/integration/test_member1_baseline.py)

The local HTTPS check used Nginx, Uvicorn, and synthetic credentials. It correlated a rejected request and an injected `500` across the response and both logs. The checked passwords, tokens, signing keys, and other private values were absent from the error responses and logs. Unexpected errors now produce the generic response before the original exception can reach the server log. After the single HS256 signing key was replaced, the old JWT returned `401` and a newly issued JWT returned `200` on a protected route. [Error redaction test](../../tests/foundation/test_telemetry.py) · [Ingress smoke test](../../scripts/check_ingress.py)

### Open acceptance items

1. **Release image.** Run the PostgreSQL ingress CI job on a Docker-enabled runner and record the candidate image ID and check result. The CI step inspects image configuration and saved layers, including earlier layers. It passed local checks with synthetic archives. Docker access was unavailable for inspection of the actual candidate image. [CI job](../../.github/workflows/ci.yml) · [Image checker](../../scripts/check_image_credentials.py)
2. **Team review.** Member 2 reviews runtime secret delivery, API recreation, and audit retention and access. Member 3 reviews ingress log redaction and request correlation. The runbook records the current single-key rotation procedure and the proposed mutation-audit policy. The audit store and retention remain subject to team review. [Rotation and audit runbook](../cai-dat-va-tai.md#luân-chuyển-khóa-jwt-và-audit-thao-tác-ghi)

## Rerun and evidence

From the repository root, install `requirements-load.txt` and set `MATCHMATE_TEST_POSTGRES_URL` to a disposable PostgreSQL server with a role that has `CREATEDB`. The fixture migrates and drops a separate database for each PostgreSQL case. [PostgreSQL setup](phase3-member2.md#migration-và-nhập-lịch-sử-sqlite)

```bash
MATCHMATE_SESSION_RACE_REPETITIONS=1000 python -m pytest -q -rs \
  tests/sessions/test_concurrency.py -k postgres \
  --junitxml=artifacts/member1-phase4/concurrency-postgres.xml

python -m pytest -q -rs tests/sessions/test_api.py \
  -k test_check_failure_rolls_back_approval_and_matching \
  --junitxml=artifacts/member1-phase4/rollback.xml

python -m pytest -q -rs tests/foundation/test_telemetry.py tests/integration/test_member1_baseline.py \
  -k 'telemetry or detail_exposes or outsider_mutations' \
  --junitxml=artifacts/member1-phase4/access-and-logs.xml

python -m pytest -q -rs --junitxml=artifacts/member1-phase4/access-regression.xml
```

The latest full run recorded **461 passed and 12 skipped**. The skipped cases require Locust, which was unavailable locally. Ruff lint, Ruff format, and the architecture checker passed. The local HTTPS and rotation results are in `artifacts/member1-phase4/https-credentials.json`. The `artifacts/` directory is Git-ignored. [Compose HTTPS setup](../cai-dat-va-tai.md#luồng-chạy-chính) · [Member 3’s ingress evidence](phase4-member3.md#demo-qua-https)
