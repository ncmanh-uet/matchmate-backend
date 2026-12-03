from contextvars import ContextVar
from dataclasses import dataclass, field

HTTP_DURATION_BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
MATCHING_DURATION_BUCKETS = (0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0)
MATCHING_CANDIDATE_BUCKETS = (0, 1, 3, 10, 50, 100, 200, 500)


@dataclass
class RequestObservation:
    request_id: str
    route_template: str
    method: str
    matching_candidate_count: int | None = None
    matching_selection_duration_seconds: float | None = None
    matching_outcome: str | None = None
    database_errors: list[dict[str, str | None]] = field(default_factory=list)


request_observation: ContextVar[RequestObservation | None] = ContextVar(
    "request_observation", default=None
)


def record_matching_selection(candidate_count: int, duration: float, outcome: str) -> None:
    observation = request_observation.get()
    if observation is not None:
        observation.matching_candidate_count = candidate_count
        observation.matching_selection_duration_seconds = duration
        observation.matching_outcome = outcome
