import json
import logging
import sys
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.common.error_handlers import internal_error_response
from src.common.metrics import http_duration, matching_candidates, matching_duration
from src.common.telemetry import RequestObservation, request_observation
from src.modules.auth.route_access import resolve_route_template

logger = logging.getLogger("matchmate.http")
KNOWN_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


class RequestTelemetryMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        if not logger.handlers:
            logger.addHandler(logging.StreamHandler(sys.stdout))
            logger.setLevel(logging.INFO)
            logger.propagate = False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        state = scope.setdefault("state", {})
        state["request_id"] = uuid4().hex
        method = scope["method"]
        observation = RequestObservation(
            request_id=state["request_id"],
            route_template=resolve_route_template(method, scope["path"]) or "unmatched",
            method=method if method in KNOWN_METHODS else "OTHER",
        )
        token = request_observation.set(observation)
        started_at = perf_counter()
        status = 500
        response_started = False

        async def send_response(message: Message) -> None:
            nonlocal response_started, status
            if message["type"] == "http.response.start":
                response_started = True
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_response)
        except Exception:
            if response_started:
                raise
            # Handle the error before the ASGI server can log the original exception.
            response = internal_error_response(Request(scope))
            await response(scope, receive, send_response)
        finally:
            request_observation.reset(token)
            duration = perf_counter() - started_at
            error_code = state.get("error_code")
            if error_code is None and status == 500:
                error_code = "INTERNAL_ERROR"
            try:
                self.publish(observation, status, duration, error_code)
            except Exception:
                # Telemetry must not replace a response or mask the application's exception.
                pass

    @staticmethod
    def publish(
        observation: RequestObservation, status: int, duration: float, error_code: str | None
    ) -> None:
        http_duration.observe(
            duration, (observation.route_template, observation.method, str(status))
        )
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": observation.request_id,
            "route_template": observation.route_template,
            "method": observation.method,
            "http_status": status,
            "request_duration_seconds": duration,
            "error_code": error_code,
        }
        if observation.database_errors:
            event["db_errors"] = observation.database_errors
        if observation.matching_outcome is not None:
            labels = (observation.matching_outcome,)
            count = observation.matching_candidate_count
            selection_duration = observation.matching_selection_duration_seconds
            if count is not None and selection_duration is not None:
                matching_candidates.observe(count, labels)
                matching_duration.observe(selection_duration, labels)
                event["matching_candidate_count"] = count
                event["matching_selection_duration_seconds"] = selection_duration
                event["matching_outcome"] = observation.matching_outcome
        logger.info(json.dumps(event))
