import json
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

from src.common import http_telemetry
from src.modules.auth import rate_limits
from src.modules.auth.rate_limits import FixedWindowLimiter


def test_limit_reserves_slots_atomically_and_expires_when_full(monkeypatch):
    now = 10.0
    monkeypatch.setattr(rate_limits, "monotonic", lambda: now)
    limiter = FixedWindowLimiter(limit=3, seconds=5, max_keys=1)
    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(limiter.retry_after, [1] * 12))
    assert outcomes.count(None) == 3
    assert outcomes.count(5) == 9
    now = 12.1
    assert limiter.retry_after(2) == 3
    now = 15.0
    assert limiter.retry_after(2) is None
    assert limiter.retry_after(1) == 5


def test_login_uses_normalized_email_and_correlates_redacted_429(client, monkeypatch):
    monkeypatch.setattr(rate_limits, "monotonic", lambda: 5.0)
    client.app.state.auth_rate_limits.login = FixedWindowLimiter(limit=1, seconds=60)
    logger = Mock()
    monkeypatch.setattr(http_telemetry, "logger", logger)
    password = "fixture-private-password"

    def login(email):
        return client.post("/auth/login", json={"email": email, "password": password})

    assert login("missing@example.com").status_code == 401
    blocked = login(" Missing@EXAMPLE.com ")
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "60"
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert blocked.json()["error"]["request_id"] == blocked.headers["X-Request-ID"]
    logged = logger.info.call_args.args[0]
    event = json.loads(logged)
    assert event["request_id"] == blocked.headers["X-Request-ID"]
    assert event["route_template"] == "/auth/login"
    assert event["http_status"] == 429 and event["error_code"] == "RATE_LIMITED"
    assert "missing@example.com" not in logged and password not in logged
    assert login("another@example.com").status_code == 401


def test_write_limits_share_verified_user_across_routes_and_keep_reads_available(
    client, game_data, auth_headers, monkeypatch
):
    monkeypatch.setattr(rate_limits, "monotonic", lambda: 5.0)
    client.app.state.auth_rate_limits.writes = FixedWindowLimiter(limit=1, seconds=10)
    host = auth_headers(game_data["host"])
    other = auth_headers(game_data["other"])
    session_path = f"/sessions/{game_data['first']}"
    matching_path = "/matching/requests"

    assert client.post(matching_path, headers=host, json={}).status_code == 422
    blocked = client.delete(session_path, headers=host | {"X-User-ID": str(game_data["other"])})
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "10"
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert blocked.json()["error"]["request_id"] == blocked.headers["X-Request-ID"]
    assert client.delete(session_path).status_code == 401
    assert client.post(matching_path, headers=other, json={}).status_code == 422
    detail = client.get(session_path, headers=host)
    assert detail.status_code == 200
    assert detail.json()["status"] == "OPEN"
