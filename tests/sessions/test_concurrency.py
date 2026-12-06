"""Các actor dùng connection riêng; kiểm lại invariant sau khi cả hai thao tác kết thúc."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from functools import partial
from os import getenv
from threading import Barrier, Event

import pytest
from sqlalchemy import event, select

from src.common.database import create_db_engine, create_session_factory
from src.common.enums import SkillLevel
from src.common.errors import DatabaseBusyError, DatabaseTimeoutError, DomainError
from src.common.model_registry import ParticipationModel, SessionModel
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.auth.repositories.profiles import SqlAlchemyPlayerProfileReader
from src.modules.auth.repositories.users import lock_user
from src.modules.catalog.repositories.venues import VenueRepository
from src.modules.matching.repositories.closures import (
    SqlAlchemyMatchingRequestWriter,
)
from src.modules.sessions.records import CreateSessionInput, SessionError
from src.modules.sessions.repositories.details import SqlAlchemySessionDetailReader
from src.modules.sessions.repositories.sessions import SqlAlchemySessionRepository, lock_session
from src.modules.sessions.services.sessions import SessionService


def booking_race_databases():
    repetitions = int(getenv("MATCHMATE_SESSION_RACE_REPETITIONS", "1"))
    if repetitions < 1:
        raise ValueError("MATCHMATE_SESSION_RACE_REPETITIONS must be a positive integer")
    if repetitions == 1:
        return ["sqlite", "postgres"]
    return [
        "sqlite",
        *(pytest.param("postgres", id=f"postgres-{run}") for run in range(1, repetitions + 1)),
    ]


@pytest.fixture
def make_session_service(db_session_factory, clock):
    def build():
        uow = SqlAlchemyUnitOfWork(db_session_factory, DatabaseBusyError)
        return SessionService(
            uow,
            SqlAlchemySessionRepository(lambda: uow.session),
            SqlAlchemySessionDetailReader(
                lambda: uow.session, VenueRepository(lambda: uow.session)
            ),
            SqlAlchemyPlayerProfileReader(lambda: uow.session),
            clock,
            VenueRepository(lambda: uow.session),
            SqlAlchemyMatchingRequestWriter(lambda: uow.session),
            lock_session=partial(lock_session, uow),
            lock_user=partial(lock_user, uow),
        )

    return build


def outcome(operation):
    try:
        operation()
        return "OK"
    except (DomainError, SessionError) as error:
        return error.code
    except (DatabaseBusyError, DatabaseTimeoutError) as error:
        return type(error).__name__


def run_pair(first, second):
    gate = Barrier(2)

    def run(operation):
        gate.wait(timeout=3)
        return outcome(operation)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run, operation) for operation in (first, second)]
        return [future.result(timeout=10) for future in futures]


@pytest.mark.parametrize("db_engine", booking_race_databases(), indirect=True)
def test_two_approvals_compete_for_last_place(service, make_service, game_data, db_session_factory):
    first = service.join(game_data["player"], game_data["first"])
    second = service.join(game_data["other"], game_data["first"])
    with db_session_factory() as session:
        session.get(SessionModel, game_data["first"]).play_type = "SINGLES"
        session.commit()
    results = run_pair(
        lambda: make_service().decide(game_data["host"], first.id, "APPROVE"),
        lambda: make_service().decide(game_data["host"], second.id, "APPROVE"),
    )
    with db_session_factory() as session:
        rows = session.execute(
            select(ParticipationModel.user_id, ParticipationModel.status).where(
                ParticipationModel.session_id == game_data["first"]
            )
        ).all()
    assert sum(status == "ACCEPTED" for _, status in rows) <= 2, results
    assert sorted(results) == ["OK", "SESSION_FULL"]
    expected_status = {"OK": "ACCEPTED", "SESSION_FULL": "PENDING"}
    assert dict(rows) == {
        game_data["host"]: "ACCEPTED",
        first.user_id: expected_status[results[0]],
        second.user_id: expected_status[results[1]],
    }


@pytest.mark.parametrize("db_engine", booking_race_databases(), indirect=True)
def test_same_player_cannot_be_approved_into_overlapping_games(
    service,
    make_service,
    game_data,
    db_session_factory,
):
    with db_session_factory() as session:
        first_game = session.get(SessionModel, game_data["first"])
        second_game = session.get(SessionModel, game_data["second"])
        second_game.starts_at = first_game.starts_at + timedelta(minutes=30)
        second_game.host_user_id = game_data["other"]
        host_part = session.scalar(
            select(ParticipationModel).where(
                ParticipationModel.session_id == game_data["second"],
                ParticipationModel.user_id == game_data["host"],
            )
        )
        host_part.user_id = game_data["other"]
        session.commit()
    first = service.join(game_data["player"], game_data["first"])
    second = service.join(game_data["player"], game_data["second"])
    results = run_pair(
        lambda: make_service().decide(game_data["host"], first.id, "APPROVE"),
        lambda: make_service().decide(game_data["other"], second.id, "APPROVE"),
    )
    with db_session_factory() as session:
        rows = session.execute(
            select(ParticipationModel.session_id, ParticipationModel.status).where(
                ParticipationModel.user_id == game_data["player"]
            )
        ).all()
    assert sum(status == "ACCEPTED" for _, status in rows) <= 1, results
    assert sorted(results) == ["OK", "TIME_CONFLICT"]
    expected_status = {"OK": "ACCEPTED", "TIME_CONFLICT": "PENDING"}
    assert dict(rows) == {
        first.session_id: expected_status[results[0]],
        second.session_id: expected_status[results[1]],
    }


@pytest.mark.parametrize("db_engine", ["sqlite", "postgres"], indirect=True)
def test_create_session_against_overlapping_approval(
    service, make_service, make_session_service, game_data, db_session_factory
):
    player_id = game_data["player"]
    pending = service.join(player_id, game_data["first"])
    with db_session_factory() as session:
        game = session.get(SessionModel, pending.session_id)
        new_game = CreateSessionInput(
            venue_id=game.venue_id,
            title="Concurrent session",
            starts_at=game.starts_at + timedelta(minutes=30),
            ends_at=game.ends_at + timedelta(minutes=30),
            play_type="DOUBLES",
            fee_male_vnd=game.fee_male_vnd,
            fee_female_vnd=game.fee_female_vnd,
            min_level=SkillLevel.TB_MINUS,
            max_level=SkillLevel.TB_PLUS,
        )

    created, approved = run_pair(
        lambda: make_session_service().create(new_game, player_id),
        lambda: make_service().decide(game_data["host"], pending.id, "APPROVE"),
    )

    assert sorted([created, approved]) == ["OK", "TIME_CONFLICT"]
    with db_session_factory() as session:
        hosted = session.scalars(
            select(SessionModel).where(SessionModel.host_user_id == player_id)
        ).all()
        bookings = session.execute(
            select(ParticipationModel.session_id, ParticipationModel.status).where(
                ParticipationModel.user_id == player_id
            )
        ).all()
    if created == "OK":
        assert len(hosted) == 1
        assert dict(bookings) == {pending.session_id: "PENDING", hosted[0].id: "ACCEPTED"}
    else:
        assert hosted == []
        assert dict(bookings) == {pending.session_id: "ACCEPTED"}


@pytest.mark.parametrize("db_engine", ["sqlite", "postgres"], indirect=True)
def test_approval_against_withdrawal(service, make_service, game_data, db_session_factory):
    pending = service.join(game_data["player"], game_data["first"])
    approved, withdrawn = run_pair(
        lambda: make_service().decide(game_data["host"], pending.id, "APPROVE"),
        lambda: make_service().withdraw(game_data["player"], pending.id),
    )
    assert approved in {"OK", "INVALID_STATE"} and withdrawn == "OK"
    with db_session_factory() as session:
        assert session.get(ParticipationModel, pending.id).status == "CANCELLED"
        accepted = session.scalars(
            select(ParticipationModel.user_id).where(
                ParticipationModel.session_id == game_data["first"],
                ParticipationModel.status == "ACCEPTED",
            )
        ).all()
        assert accepted == [game_data["host"]]


@pytest.mark.parametrize("db_engine", ["sqlite", "postgres"], indirect=True)
def test_approval_against_session_cancellation(
    service,
    make_service,
    make_session_service,
    game_data,
    db_session_factory,
):
    pending = service.join(game_data["player"], game_data["first"])

    approved, cancelled = run_pair(
        lambda: make_service().decide(game_data["host"], pending.id, "APPROVE"),
        lambda: make_session_service().cancel(game_data["first"], game_data["host"]),
    )
    assert approved in {"OK", "INVALID_STATE", "SESSION_CANCELLED"} and cancelled == "OK"
    with db_session_factory() as session:
        assert session.get(SessionModel, game_data["first"]).status == "CANCELLED"
        statuses = session.scalars(
            select(ParticipationModel.status).where(
                ParticipationModel.session_id == game_data["first"]
            )
        ).all()
        assert statuses and set(statuses) == {"CANCELLED"}


@pytest.mark.parametrize("db_engine", ["sqlite", "postgres"], indirect=True)
def test_clock_is_read_after_waiting_for_writer_lock(
    make_service,
    game_data,
    db_session_factory,
    db_engine,
    clock,
    monkeypatch,
):
    postgres = db_engine.dialect.name == "postgresql"
    contender = create_db_engine(
        db_engine.url.render_as_string(hide_password=False), busy_timeout=1000
    )
    factory = create_session_factory(contender)
    began = Event()
    reads = []
    with db_session_factory() as session:
        starts_at = session.get(SessionModel, game_data["first"]).starts_at

    @event.listens_for(contender, "before_cursor_execute")
    def before_execute(_conn, _cursor, statement, _params, _context, _many):
        row_lock = "FROM sessions" in statement and "FOR UPDATE" in statement
        if statement == "BEGIN IMMEDIATE" or row_lock:
            began.set()

    def now():
        assert began.is_set(), "Clock bị đọc trước khi bắt đầu lấy quyền ghi"
        reads.append(clock.value)
        return clock.value

    monkeypatch.setattr(clock, "now", now)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with db_engine.connect() as blocker:
                if postgres:
                    blocker.execute(
                        select(SessionModel.id)
                        .where(SessionModel.id == game_data["first"])
                        .with_for_update()
                    )
                else:
                    blocker.exec_driver_sql("BEGIN IMMEDIATE")
                future = pool.submit(
                    outcome,
                    lambda: make_service(factory=factory).join(
                        game_data["player"], game_data["first"]
                    ),
                )
                assert began.wait(timeout=3)
                # Dùng đồng hồ giả để qua biên starts_at, không sleep hay phụ thuộc tốc độ máy.
                clock.value = starts_at
                blocker.rollback()
                assert future.result(timeout=5) == "SESSION_ALREADY_STARTED"
        assert reads == [starts_at]
        with db_session_factory() as session:
            assert (
                session.scalar(
                    select(ParticipationModel.id).where(
                        ParticipationModel.user_id == game_data["player"]
                    )
                )
                is None
            )
    finally:
        contender.dispose()


def test_lock_timeout_never_enters_business_operation(
    make_service,
    game_data,
    db_engine,
    db_session_factory,
    clock,
    monkeypatch,
):
    contender = create_db_engine(str(db_engine.url), busy_timeout=20)
    factory = create_session_factory(contender)

    def unexpected_clock():
        raise AssertionError("Chưa lấy được quyền ghi thì chưa được đọc Clock")

    monkeypatch.setattr(clock, "now", unexpected_clock)
    try:
        with db_engine.connect() as blocker:
            blocker.exec_driver_sql("BEGIN IMMEDIATE")
            with pytest.raises(DatabaseBusyError):
                make_service(factory=factory).join(game_data["player"], game_data["first"])
            blocker.rollback()
        with db_session_factory() as session:
            assert (
                session.scalar(
                    select(ParticipationModel.id).where(
                        ParticipationModel.user_id == game_data["player"]
                    )
                )
                is None
            )
    finally:
        contender.dispose()
