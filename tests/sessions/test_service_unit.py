from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.common.errors import DomainError
from src.common.ports import MatchingRequestWriter
from src.modules.auth.records import PlayerProfileReader
from src.modules.sessions.repositories.participations import SqlAlchemyParticipationRepository
from src.modules.sessions.services.participations import ParticipationService


def test_missing_session_rolls_back_before_any_mutation():
    events = []

    class FakeUow:
        @contextmanager
        def write(self):
            events.append("begin")
            try:
                yield self
            finally:
                events.append("rollback")

        def commit(self):
            raise AssertionError("Không commit khi kèo không tồn tại")

    def lock_session(session_id):
        events.append(("lock_session", session_id))
        return False

    def now():
        events.append("clock")
        return datetime(2030, 11, 1, tzinfo=timezone.utc)

    repository = Mock(spec=SqlAlchemyParticipationRepository)
    service = ParticipationService(
        repository,
        FakeUow(),
        Mock(spec=MatchingRequestWriter),
        SimpleNamespace(now=now),
        Mock(spec=PlayerProfileReader),
        lock_session=lock_session,
        lock_user=Mock(),
    )
    with pytest.raises(DomainError) as caught:
        service.join(1, 999)
    assert caught.value.code == "SESSION_NOT_FOUND"
    assert events == ["begin", ("lock_session", 999), "rollback"]
    repository.get_session.assert_not_called()
    repository.create.assert_not_called()
