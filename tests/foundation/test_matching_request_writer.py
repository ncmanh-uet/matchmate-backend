from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from src.common.model_registry import MatchingRequestModel, VenueModel
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.matching.repositories.closures import (
    SqlAlchemyMatchingRequestWriter,
)

START = datetime(2030, 11, 1, 12, tzinfo=timezone.utc)
NOW = START - timedelta(hours=1)


def add_request(session, data, user="player", status="ACTIVE", start=START, end=None):
    request = MatchingRequestModel(
        user_id=data[user],
        venue_id=data["venue"],
        starts_at=start,
        ends_at=end or start + timedelta(hours=2),
        play_type="DOUBLES",
        proposed_fee_male_vnd=60000,
        proposed_fee_female_vnd=40000,
        budget_max_vnd=80000,
        gender_policy="ANY",
        status=status,
        created_at=NOW,
        closed_reason="REPLACED" if status == "CLOSED" else None,
        closed_at=NOW if status == "CLOSED" else None,
    )
    session.add(request)
    session.flush()
    return request.id


@pytest.fixture
def request_id(db_session_factory, game_data):
    with db_session_factory() as session:
        request_id = add_request(session, game_data)
        session.commit()
        return request_id


def make_uow(factory):
    return SqlAlchemyUnitOfWork(factory, lambda: RuntimeError("DATABASE_BUSY"))


def test_closes_active_overlap(db_session_factory, game_data, request_id):
    uow = make_uow(db_session_factory)
    with uow.write():
        SqlAlchemyMatchingRequestWriter(lambda: uow.session).close_overlapping(
            game_data["player"],
            START + timedelta(minutes=30),
            START + timedelta(hours=3),
            NOW,
        )
        uow.commit()
    with db_session_factory() as session:
        saved = session.get(MatchingRequestModel, request_id)
        assert (saved.status, saved.closed_reason, saved.closed_at) == ("CLOSED", "CONFIRMED", NOW)


@pytest.mark.parametrize("offset", [-2, 2])
def test_adjacent_does_not_close(db_session_factory, game_data, request_id, offset):
    uow = make_uow(db_session_factory)
    with uow.write():
        SqlAlchemyMatchingRequestWriter(lambda: uow.session).close_overlapping(
            game_data["player"],
            START + timedelta(hours=offset),
            START + timedelta(hours=offset + 2),
            NOW,
        )
        uow.commit()
    with db_session_factory() as session:
        assert session.get(MatchingRequestModel, request_id).status == "ACTIVE"


def test_keeps_other_user_and_closed_history(db_session_factory, game_data):
    with db_session_factory() as session:
        other_id = add_request(session, game_data, user="other")
        history_id = add_request(session, game_data, status="CLOSED")
        session.commit()
    uow = make_uow(db_session_factory)
    with uow.write():
        SqlAlchemyMatchingRequestWriter(lambda: uow.session).close_overlapping(
            game_data["player"],
            START,
            START + timedelta(hours=2),
            NOW,
        )
        uow.commit()
    with db_session_factory() as session:
        assert session.get(MatchingRequestModel, other_id).status == "ACTIVE"
        assert session.get(MatchingRequestModel, history_id).closed_reason == "REPLACED"


@pytest.mark.parametrize("db_engine", ["sqlite", "postgres"], indirect=True)
@pytest.mark.parametrize("booking", ["create", "approve"])
@pytest.mark.parametrize("offset", [30, 120], ids=["overlap", "adjacent"])
def test_successful_booking_only_closes_overlapping_active_request(
    client, auth_headers, db_session_factory, game_data, booking, offset
):
    with db_session_factory.begin() as session:
        active_id = add_request(session, game_data, start=START + timedelta(minutes=offset))
        other_id = add_request(session, game_data, user="other")
        history_id = add_request(session, game_data, status="CLOSED")

    player = auth_headers(game_data["player"])
    if booking == "create":
        response = client.post(
            "/sessions",
            headers=player,
            json={
                "venue_id": game_data["venue"],
                "title": "Matching closure acceptance",
                "starts_at": START.isoformat(),
                "ends_at": (START + timedelta(hours=2)).isoformat(),
                "play_type": "DOUBLES",
                "fee_male_vnd": 60_000,
                "fee_female_vnd": 40_000,
                "min_level": "TB_MINUS",
                "max_level": "TB_PLUS",
            },
        )
        assert response.status_code == 201, response.text
        assert response.json()["accepted_count"] == 1
    else:
        pending = client.post(
            "/participations", headers=player, json={"session_id": game_data["first"]}
        )
        assert pending.status_code == 201, pending.text
        response = client.post(
            f"/participations/{pending.json()['id']}/decision",
            headers=auth_headers(game_data["host"]),
            json={"decision": "APPROVE"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "ACCEPTED"

    with db_session_factory() as session:
        rows = {row.id: row for row in session.scalars(select(MatchingRequestModel))}
        expected_active = ("CLOSED", "CONFIRMED") if offset < 120 else ("ACTIVE", None)
        assert {key: (row.status, row.closed_reason) for key, row in rows.items()} == {
            active_id: expected_active,
            other_id: ("ACTIVE", None),
            history_id: ("CLOSED", "REPLACED"),
        }
        assert rows[history_id].closed_at == NOW
        assert rows[other_id].closed_at is None
        assert (rows[active_id].closed_at is not None) == (offset < 120)


def test_missing_commit_rolls_back(db_session_factory, game_data, request_id):
    uow = make_uow(db_session_factory)
    with uow.write():
        SqlAlchemyMatchingRequestWriter(lambda: uow.session).close_overlapping(
            game_data["player"],
            START,
            START + timedelta(hours=2),
            NOW,
        )
    with db_session_factory() as session:
        assert session.get(MatchingRequestModel, request_id).status == "ACTIVE"


def test_writer_and_other_change_roll_back_together(db_session_factory, game_data, request_id):
    uow = make_uow(db_session_factory)
    with pytest.raises(ValueError, match="stop"):
        with uow.write():
            SqlAlchemyMatchingRequestWriter(lambda: uow.session).close_overlapping(
                game_data["player"],
                START,
                START + timedelta(hours=2),
                NOW,
            )
            uow.session.get(VenueModel, game_data["venue"]).name = "Đổi rồi rollback"
            uow.session.flush()
            raise ValueError("stop")
    with db_session_factory() as session:
        assert session.get(MatchingRequestModel, request_id).status == "ACTIVE"
        assert session.scalar(select(VenueModel.name)) == "Sân test"
