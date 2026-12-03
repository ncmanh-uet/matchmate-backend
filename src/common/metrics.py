from bisect import bisect_left
from collections.abc import Iterator
from dataclasses import dataclass
from threading import Lock

from src.common.telemetry import (
    HTTP_DURATION_BUCKETS,
    MATCHING_CANDIDATE_BUCKETS,
    MATCHING_DURATION_BUCKETS,
)


@dataclass
class Samples:
    counts: list[int]
    total: float = 0.0


class Histogram:
    def __init__(self, name: str, buckets: tuple[float, ...], labels: tuple[str, ...]) -> None:
        self.name = name
        self.buckets = buckets
        self.labels = labels
        self.samples: dict[tuple[str, ...], Samples] = {}
        self._lock = Lock()

    def observe(self, value: float, labels: tuple[str, ...]) -> None:
        with self._lock:
            samples = self.samples.get(labels)
            if samples is None:
                samples = Samples(counts=[0] * (len(self.buckets) + 1))
                self.samples[labels] = samples
            samples.counts[bisect_left(self.buckets, value)] += 1
            samples.total += value

    def lines(self) -> Iterator[str]:
        with self._lock:
            snapshot = {
                labels: Samples(counts=list(samples.counts), total=samples.total)
                for labels, samples in self.samples.items()
            }
        yield f"# TYPE {self.name} histogram"
        for labels, samples in sorted(snapshot.items()):
            fields = ",".join(f'{key}="{value}"' for key, value in zip(self.labels, labels))
            count = 0
            for bound, size in zip((*self.buckets, "+Inf"), samples.counts):
                count += size
                yield f'{self.name}_bucket{{{fields},le="{bound}"}} {count}'
            yield f"{self.name}_count{{{fields}}} {count}"
            yield f"{self.name}_sum{{{fields}}} {samples.total}"


http_duration = Histogram(
    "http_request_duration_seconds", HTTP_DURATION_BUCKETS, ("route_template", "method", "status")
)
matching_duration = Histogram(
    "matching_selection_duration_seconds", MATCHING_DURATION_BUCKETS, ("outcome",)
)
matching_candidates = Histogram(
    "matching_candidate_count", MATCHING_CANDIDATE_BUCKETS, ("outcome",)
)

DB_DURATION_BUCKETS = (0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0)
db_acquire_duration = Histogram(
    "db_acquire_duration_seconds", DB_DURATION_BUCKETS, ("dialect", "outcome")
)
db_lock_acquire_duration = Histogram(
    "db_lock_acquire_duration_seconds", DB_DURATION_BUCKETS, ("dialect", "lock_target", "outcome")
)
db_transaction_duration = Histogram(
    "db_transaction_duration_seconds", DB_DURATION_BUCKETS, ("dialect", "mode", "outcome")
)


def render_metrics() -> str:
    return (
        "\n".join(
            line
            for histogram in (
                http_duration,
                matching_duration,
                matching_candidates,
                db_acquire_duration,
                db_lock_acquire_duration,
                db_transaction_duration,
            )
            for line in histogram.lines()
        )
        + "\n"
    )
