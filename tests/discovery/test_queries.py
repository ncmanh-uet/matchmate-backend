from datetime import datetime, timezone

import pytest
from sqlalchemy import event

from src.common.enums import PlayType
from src.common.errors import DatabaseBusyError
from src.common.model_registry import ParticipationModel, SessionModel, VenueModel
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.discovery.records import SessionFilter
from src.modules.discovery.repositories.sessions import SessionSearchRepository


def test_venue_filters_count_and_pagination_are_applied_before_page(
    client, db_session_factory, game_data
):
    with db_session_factory.begin() as db:
        db.add_all(
            [
                VenueModel(id=10, name="Active A", address="A", district_code="CAU_GIAY"),
                VenueModel(
                    id=11, name="Inactive", address="A", district_code="CAU_GIAY", is_active=False
                ),
                VenueModel(id=12, name="Other", address="B", district_code="DONG_DA"),
                VenueModel(id=13, name="Active B", address="A", district_code="CAU_GIAY"),
            ]
        )
    response = client.get("/venues", params={"district_code": "CAU_GIAY", "limit": 1, "offset": 1})
    assert response.status_code == 200
    page = response.json()
    assert page["total"] == 3
    assert [v["id"] for v in page["items"]] == [10]


def test_discovery_public_projection_and_inactive_history(
    client, db_engine, db_session_factory, game_data, auth_headers
):
    queries = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            queries.append(statement)

    event.listen(db_engine, "before_cursor_execute", capture)
    try:
        response = client.get("/sessions", params={"limit": 1, "offset": 1})
    finally:
        event.remove(db_engine, "before_cursor_execute", capture)
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert [g["id"] for g in response.json()["items"]] == [game_data["second"]]
    assert queries and all("password_hash" not in q and "email" not in q for q in queries)
    with db_session_factory.begin() as db:
        db.get(VenueModel, game_data["venue"]).is_active = False
    assert client.get("/sessions").json()["total"] == 0
    assert client.get("/venues").json()["total"] == 0
    host = auth_headers(game_data["host"])
    detail = client.get(f"/sessions/{game_data['first']}", headers=host)
    assert detail.status_code == 200
    assert detail.json()["venue"]["is_active"] is False
    assert client.get("/sessions?host_me=true", headers=host).json()["total"] == 2


@pytest.mark.parametrize("db_engine", ["postgres"], indirect=True)
def test_discovery_count_and_page_share_postgres_snapshot(
    client, db_engine, db_session_factory, game_data
):
    deactivated = False

    def deactivate_venue_after_count(_conn, _cursor, statement, _params, _context, _many):
        nonlocal deactivated
        if deactivated or not statement.startswith("SELECT count("):
            return
        if "FROM sessions JOIN venues" not in statement:
            return
        with db_session_factory.begin() as writer:
            writer.get(VenueModel, game_data["venue"]).is_active = False
        deactivated = True

    event.listen(db_engine, "after_cursor_execute", deactivate_venue_after_count)
    try:
        response = client.get("/sessions", params={"limit": 1, "offset": 1})
    finally:
        event.remove(db_engine, "after_cursor_execute", deactivate_venue_after_count)

    assert deactivated, "The venue must change on a separate connection between count and page"
    assert response.status_code == 200, response.text
    page = response.json()
    assert page["total"] == 2
    assert [item["id"] for item in page["items"]] == [game_data["second"]]
    assert page["items"][0]["venue"]["is_active"] is True
    assert client.get("/sessions").json()["total"] == 0


@pytest.mark.parametrize("db_engine", ["sqlite", "postgres"], indirect=True)
@pytest.mark.parametrize("only_available", [False, True])
def test_count_filters_full_sessions_without_loading_host_projection(
    db_engine, db_session_factory, game_data, only_available
):
    now = datetime(2030, 11, 1, 10, tzinfo=timezone.utc)
    with db_session_factory.begin() as db:
        db.get(SessionModel, game_data["first"]).play_type = "SINGLES"
        db.add(
            ParticipationModel(
                user_id=game_data["player"],
                session_id=game_data["first"],
                status="ACCEPTED",
                gender_at_join="FEMALE",
                quoted_fee_vnd=40_000,
                created_at=now,
            )
        )
    count_queries = []

    def capture_count(_conn, _cursor, statement, _params, _context, _many):
        if statement.startswith("SELECT count("):
            count_queries.append(statement)

    uow = SqlAlchemyUnitOfWork(db_session_factory, DatabaseBusyError)
    event.listen(db_engine, "before_cursor_execute", capture_count)
    try:
        with uow.read():
            page = SessionSearchRepository(uow).find_sessions(
                SessionFilter(now=now, only_available=only_available, limit=1)
            )
    finally:
        event.remove(db_engine, "before_cursor_execute", capture_count)

    assert page.total == (1 if only_available else 2)
    expected_id = game_data["second"] if only_available else game_data["first"]
    assert [item.id for item in page.items] == [expected_id]
    assert isinstance(page.items[0].play_type, PlayType)
    assert page.items[0].remaining_capacity == (3 if only_available else 0)
    assert len(count_queries) == 1
    assert "users" not in count_queries[0]
    assert ("participations" in count_queries[0]) is only_available


def test_host_history_keeps_full_games_when_only_available_is_true(
    client, db_session_factory, game_data, auth_headers
):
    with db_session_factory.begin() as db:
        db.get(SessionModel, game_data["first"]).play_type = "SINGLES"
        db.add(
            ParticipationModel(
                user_id=game_data["player"],
                session_id=game_data["first"],
                status="ACCEPTED",
                gender_at_join="FEMALE",
                quoted_fee_vnd=40_000,
                created_at=datetime(2030, 11, 1, tzinfo=timezone.utc),
            )
        )

    response = client.get(
        "/sessions",
        params={"host_me": "true", "only_available": "true"},
        headers=auth_headers(game_data["host"]),
    )

    assert response.status_code == 200
    page = response.json()
    assert page["total"] == 2
    assert page["items"][0]["remaining_capacity"] == 0


@pytest.mark.parametrize("path", ["/venues", "/sessions"])
def test_empty_district_keeps_unfiltered_results(client, game_data, path):
    unfiltered = client.get(path)
    empty_district = client.get(path, params={"district_code": ""})

    assert empty_district.status_code == 200
    assert empty_district.json() == unfiltered.json()
