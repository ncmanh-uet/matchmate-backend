import json
from unittest.mock import Mock

from src import main
from src.common import http_telemetry
from src.common.errors import DatabaseUnavailableError


def test_early_auth_rejection_logs_template_and_error_without_request_input(client, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(http_telemetry, "logger", logger)
    response = client.get(
        "/sessions/42",
        params={"secret": "query-value"},
        headers={"Authorization": "Bearer test-private-value"},
    )
    assert response.status_code == 401
    message = logger.info.call_args.args[0]
    event = json.loads(message)
    assert event["route_template"] == "/sessions/{session_id}"
    assert event["http_status"] == 401
    assert event["error_code"] == "UNAUTHORIZED"
    assert event["request_id"] == response.headers["X-Request-ID"]
    assert event["request_id"] == response.json()["error"]["request_id"]
    assert "test-private-value" not in message
    assert "query-value" not in message

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert 'route_template="/sessions/{session_id}",method="GET",status="401"' in metrics.text
    assert event["request_id"] not in metrics.text


def test_handled_validation_and_database_errors_are_correlated(client, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(http_telemetry, "logger", logger)

    def unavailable():
        raise DatabaseUnavailableError()

    monkeypatch.setattr(main, "check_database", unavailable)
    invalid = client.post("/auth/register", json={})
    not_ready = client.get("/ready")
    assert (invalid.status_code, not_ready.status_code) == (422, 503)
    events = [json.loads(call.args[0]) for call in logger.info.call_args_list]
    assert [(event["route_template"], event["error_code"]) for event in events] == [
        ("/auth/register", "VALIDATION_ERROR"),
        ("/ready", "DATABASE_UNAVAILABLE"),
    ]
    for event, response in zip(events, (invalid, not_ready)):
        assert event["request_id"] == response.json()["error"]["request_id"]
