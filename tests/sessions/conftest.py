from datetime import datetime, timezone
from functools import partial

import pytest

from app.features.matching.infrastructure.matching_request_writer import (
    SqlAlchemyMatchingRequestWriter,
)
from src.common.errors import DatabaseBusyError
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.main import app
from src.modules.auth.repositories.profiles import SqlAlchemyPlayerProfileReader
from src.modules.auth.repositories.users import lock_user
from src.modules.sessions import dependencies as session_dependencies
from src.modules.sessions.repositories.participations import SqlAlchemyParticipationRepository
from src.modules.sessions.repositories.sessions import lock_session
from src.modules.sessions.services.participations import ParticipationService

NOW = datetime(2030, 11, 1, 10, tzinfo=timezone.utc)


class FakeClock:
    def __init__(self):
        self.value = NOW

    def now(self):
        return self.value


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def make_service(db_session_factory, clock):
    def build(factory=None, timer=None):
        uow = SqlAlchemyUnitOfWork(factory or db_session_factory, DatabaseBusyError)
        return ParticipationService(
            SqlAlchemyParticipationRepository(lambda: uow.session),
            uow,
            SqlAlchemyMatchingRequestWriter(lambda: uow.session),
            timer or clock,
            SqlAlchemyPlayerProfileReader(lambda: uow.session),
            lock_session=partial(lock_session, uow),
            lock_user=partial(lock_user, uow),
        )

    return build


@pytest.fixture
def service(make_service):
    return make_service()


@pytest.fixture
def client(client, make_service):
    # Mở rộng client chung bằng Clock cố định cho các ca đúng ranh giới giờ bắt đầu.
    app.dependency_overrides[session_dependencies.provide_participation_service] = make_service
    return client
