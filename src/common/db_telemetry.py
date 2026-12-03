from time import perf_counter

from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError, TimeoutError

from src.common.db_errors import (
    is_connection_failure,
    is_database_busy,
    is_statement_timeout,
    sqlstate,
)
from src.common.metrics import Histogram
from src.common.telemetry import request_observation


def observe_duration(histogram: Histogram, started_at: float, *labels: str) -> None:
    try:
        histogram.observe(perf_counter() - started_at, labels)
    except Exception:
        # Metrics must never interrupt a database operation or mask its error.
        pass


def record_database_error(error: BaseException, phase: str) -> None:
    observation = request_observation.get()
    if observation is None or not isinstance(error, (TimeoutError, DBAPIError)):
        return
    try:
        observation.database_errors.append(
            {
                "db_phase": phase,
                "db_error_kind": _error_kind(error, phase),
                "db_sqlstate": sqlstate(error) if isinstance(error, DBAPIError) else None,
            }
        )
    except Exception:
        # Keep the original error if telemetry cannot classify or record it.
        pass


def _error_kind(error: TimeoutError | DBAPIError, phase: str) -> str:
    if isinstance(error, TimeoutError):
        return "pool_timeout"
    match sqlstate(error):
        case "55P03":
            return "lock_timeout"
        case "40P01":
            return "deadlock"
        case "40001":
            return "serialization_failure"
        case "57014":
            return "statement_timeout" if is_statement_timeout(error) else "query_cancelled_unknown"
    if is_connection_failure(error) or (phase == "acquire" and isinstance(error, OperationalError)):
        return "unavailable"
    if is_database_busy(error):
        return "busy"
    if isinstance(error, IntegrityError):
        return "integrity"
    return "other"
