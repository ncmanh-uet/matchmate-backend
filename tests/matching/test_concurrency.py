from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event

import pytest
from sqlalchemy import select

from src.modules.auth.repositories.users import lock_user
from src.modules.matching import dependencies as matching_dependencies
from src.modules.matching.models import MatchingRequestModel
from src.modules.sessions import dependencies as session_dependencies
from src.modules.sessions.models import ParticipationModel, SessionModel


@pytest.mark.parametrize("db_engine", ["sqlite", "postgres"], indirect=True)
@pytest.mark.parametrize("booking", ["create", "approve"])
@pytest.mark.parametrize("first", ["matching", "booking"])
def test_matching_and_booking_share_user_lock(
    db_engine, client, auth_headers, game_data, db_session_factory, monkeypatch, booking, first
):
    player = auth_headers(game_data["player"])
    host = auth_headers(game_data["host"])
    starts_at = datetime(2030, 11, 1, 12, tzinfo=timezone.utc)
    ends_at = starts_at + timedelta(hours=2)
    schedule = {
        "venue_id": game_data["venue"],
        "starts_at": starts_at.isoformat(),
        "ends_at": ends_at.isoformat(),
        "play_type": "DOUBLES",
    }

    if booking == "approve":
        pending = client.post(
            "/participations", headers=player, json={"session_id": game_data["first"]}
        )
        assert pending.status_code == 201, pending.text
        participation_id = pending.json()["id"]

    held = Event()
    release = Event()
    second_attempted = Event()

    def coordinated_lock(operation, uow, user_id):
        if operation != first:
            second_attempted.set()
            return lock_user(uow, user_id)
        locked = lock_user(uow, user_id)
        assert locked
        held.set()
        assert release.wait(timeout=10)
        return locked

    def lock_for_matching(uow, user_id):
        return coordinated_lock("matching", uow, user_id)

    def lock_for_booking(uow, user_id):
        return coordinated_lock("booking", uow, user_id)

    monkeypatch.setattr(matching_dependencies, "lock_user", lock_for_matching)
    monkeypatch.setattr(session_dependencies, "lock_user", lock_for_booking)

    def create_matching():
        return client.post(
            "/matching/requests",
            headers=player,
            json={
                **schedule,
                "proposed_fee_male_vnd": 60_000,
                "proposed_fee_female_vnd": 40_000,
                "budget_max_vnd": 60_000,
            },
        )

    def confirm_booking():
        if booking == "approve":
            return client.post(
                f"/participations/{participation_id}/decision",
                headers=host,
                json={"decision": "APPROVE"},
            )
        return client.post(
            "/sessions",
            headers=player,
            json={
                **schedule,
                "title": "Test concurrent matching",
                "fee_male_vnd": 60_000,
                "fee_female_vnd": 40_000,
                "min_level": "TB_MINUS",
                "max_level": "TB_PLUS",
            },
        )

    operations = {"matching": create_matching, "booking": confirm_booking}
    other = "booking" if first == "matching" else "matching"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first_result = pool.submit(operations[first])
        try:
            assert held.wait(timeout=5), "The first request did not acquire the user lock"
            second_result = pool.submit(operations[other])
            if db_engine.dialect.name == "postgresql":
                assert second_attempted.wait(timeout=5), "The second request did not reach the lock"
        finally:
            release.set()
        responses = {
            first: first_result.result(timeout=10),
            other: second_result.result(timeout=10),
        }

    match_response = responses["matching"]
    booking_response = responses["booking"]
    assert booking_response.status_code == (200 if booking == "approve" else 201), (
        booking_response.text
    )
    with db_session_factory() as session:
        matching_query = select(MatchingRequestModel).where(
            MatchingRequestModel.user_id == game_data["player"]
        )
        requests = session.scalars(matching_query).all()
        booking_query = (
            select(ParticipationModel.session_id)
            .join(SessionModel, ParticipationModel.session_id == SessionModel.id)
            .where(
                ParticipationModel.user_id == game_data["player"],
                ParticipationModel.status == "ACCEPTED",
                SessionModel.starts_at < ends_at,
                SessionModel.ends_at > starts_at,
            )
        )
        expected_session_id = (
            game_data["first"] if booking == "approve" else booking_response.json()["id"]
        )
        assert session.scalars(booking_query).all() == [expected_session_id]
    if first == "booking":
        assert match_response.status_code == 409, match_response.text
        assert match_response.json()["error"]["code"] == "TIME_CONFLICT"
        assert requests == []
    else:
        assert match_response.status_code == 201, match_response.text
        assert [(item.status, item.closed_reason) for item in requests] == [("CLOSED", "CONFIRMED")]
