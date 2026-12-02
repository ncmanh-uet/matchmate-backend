from functools import partial

from app.features.catalog.venue_reader import SqlAlchemyVenueReader, SqlAlchemyVenueStatusReader
from app.features.matching.matching_request_writer import SqlAlchemyMatchingRequestWriter
from src.common.database import create_session_factory, engine
from src.common.errors import DatabaseBusyError
from src.common.time_utils import SystemClock
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.auth.repositories.profiles import SqlAlchemyPlayerProfileReader
from src.modules.auth.repositories.users import lock_user
from src.modules.sessions.repositories.details import SqlAlchemySessionDetailReader
from src.modules.sessions.repositories.participations import SqlAlchemyParticipationRepository
from src.modules.sessions.repositories.sessions import SqlAlchemySessionRepository, lock_session
from src.modules.sessions.services.details import SessionDetailService
from src.modules.sessions.services.participations import ParticipationService
from src.modules.sessions.services.sessions import SessionService

_session_factory = create_session_factory(engine)


def provide_participation_service() -> ParticipationService:
    uow = SqlAlchemyUnitOfWork(_session_factory, DatabaseBusyError)
    return ParticipationService(
        repository=SqlAlchemyParticipationRepository(lambda: uow.session),
        uow=uow,
        matching_writer=SqlAlchemyMatchingRequestWriter(lambda: uow.session),
        clock=SystemClock(),
        profiles=SqlAlchemyPlayerProfileReader(lambda: uow.session),
        lock_session=partial(lock_session, uow),
        lock_user=partial(lock_user, uow),
    )


def provide_session_service() -> SessionService:
    uow = SqlAlchemyUnitOfWork(_session_factory, DatabaseBusyError)
    return SessionService(
        uow=uow,
        sessions=SqlAlchemySessionRepository(lambda: uow.session),
        details=_session_detail_reader(uow),
        users=SqlAlchemyPlayerProfileReader(lambda: uow.session),
        clock=SystemClock(),
        venues=SqlAlchemyVenueStatusReader(lambda: uow.session),
        matching_writer=SqlAlchemyMatchingRequestWriter(lambda: uow.session),
        lock_session=partial(lock_session, uow),
        lock_user=partial(lock_user, uow),
    )


def provide_session_detail_service() -> SessionDetailService:
    uow = SqlAlchemyUnitOfWork(_session_factory, DatabaseBusyError)
    return SessionDetailService(uow, _session_detail_reader(uow), SystemClock())


def _session_detail_reader(uow: SqlAlchemyUnitOfWork) -> SqlAlchemySessionDetailReader:
    venues = SqlAlchemyVenueReader(lambda: uow.session)
    return SqlAlchemySessionDetailReader(lambda: uow.session, venues)
