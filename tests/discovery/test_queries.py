import pytest
from sqlalchemy import event

from src.common.model_registry import VenueModel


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
