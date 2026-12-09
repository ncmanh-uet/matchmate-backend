import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy import select

from src.common import http_telemetry
from src.common.enums import (
    CloseReason,
    Gender,
    GenderPolicy,
    MatchingStatus,
    PlayType,
    rank_to_skill,
)
from src.common.errors import DatabaseBusyError, DomainError
from src.common.model_registry import (
    MatchingRequestModel,
    ParticipationModel,
    SessionModel,
    UserModel,
    VenueModel,
)
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.auth.repositories.profiles import SqlAlchemyPlayerProfileReader
from src.modules.auth.repositories.users import lock_user
from src.modules.catalog.repositories.venues import VenueRepository
from src.modules.matching import dependencies as matching_dependencies
from src.modules.matching import rules
from src.modules.matching.records import CreateMatchingInput, MatchingFilter
from src.modules.matching.repositories.requests import MatchingRepository
from src.modules.matching.services.requests import MatchingService

NOW = datetime(2030, 11, 2, 10, tzinfo=timezone.utc)
DATA = CreateMatchingInput(
    venue_id=10,
    starts_at=NOW + timedelta(hours=2),
    ends_at=NOW + timedelta(hours=4),
    play_type=PlayType.SINGLES,
    proposed_fee_male_vnd=60_000,
    proposed_fee_female_vnd=40_000,
    budget_max_vnd=60_000,
    gender_policy=GenderPolicy.ANY,
)


def test_cancel_matching_request_keeps_history_and_allows_new_request(
    client, auth_headers, matching_data, matching_payload, db_session_factory
):
    headers = auth_headers(100)
    path = "/matching/requests/900"
    assert client.delete(path, headers=headers).status_code == 204
    with db_session_factory() as db:
        closed = db.get(MatchingRequestModel, 900)
        assert closed.status == "CLOSED"
        assert closed.closed_reason == "CANCELLED"
        assert closed.closed_at == NOW
        assert db.get(MatchingRequestModel, 200).status == "ACTIVE"
    assert client.delete(path, headers=headers).status_code == 204
    response = client.post("/matching/requests", headers=headers, json=matching_payload)
    assert response.status_code == 201, response.text
    assert response.json()["request"]["id"] != 900
    with db_session_factory() as db:
        assert db.get(MatchingRequestModel, 900).closed_reason == "CANCELLED"


@pytest.mark.parametrize("reason", ["REPLACED", "CONFIRMED", "CANCELLED"])
def test_cancel_matching_preserves_closed_history(
    client, auth_headers, matching_data, matching_payload, db_session_factory, reason
):
    closed_at = NOW - timedelta(minutes=1)
    with db_session_factory.begin() as db:
        request = db.get(MatchingRequestModel, 900)
        request.status = "CLOSED"
        request.closed_reason = reason
        request.closed_at = closed_at
    headers = auth_headers(100)
    response = client.post("/matching/requests", headers=headers, json=matching_payload)
    assert response.status_code == 201, response.text
    current_id = response.json()["request"]["id"]
    assert client.delete("/matching/requests/900", headers=headers).status_code == 204
    with db_session_factory() as db:
        old = db.get(MatchingRequestModel, 900)
        assert old.closed_reason == reason
        assert old.closed_at == closed_at
        assert db.get(MatchingRequestModel, current_id).status == "ACTIVE"


def test_cancel_matching_requires_owner_and_existing_request(
    client, auth_headers, matching_data, db_session_factory
):
    assert client.delete("/matching/requests/900").status_code == 401
    forbidden = client.delete("/matching/requests/900", headers=auth_headers(201))
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"
    missing = client.delete("/matching/requests/99999", headers=auth_headers(100))
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "MATCHING_REQUEST_NOT_FOUND"
    assert client.delete("/matching/requests/0", headers=auth_headers(100)).status_code == 422
    with db_session_factory() as db:
        assert db.get(MatchingRequestModel, 900).status == "ACTIVE"


@pytest.fixture
def matching_payload(monkeypatch):
    monkeypatch.setattr(
        matching_dependencies, "SystemClock", lambda: SimpleNamespace(now=lambda: NOW)
    )
    return {
        "venue_id": DATA.venue_id,
        "starts_at": DATA.starts_at.isoformat(),
        "ends_at": DATA.ends_at.isoformat(),
        "play_type": DATA.play_type,
        "proposed_fee_male_vnd": DATA.proposed_fee_male_vnd,
        "proposed_fee_female_vnd": DATA.proposed_fee_female_vnd,
        "budget_max_vnd": DATA.budget_max_vnd,
    }


@pytest.fixture
def matching_data(db_session_factory):
    with db_session_factory.begin() as db:
        db.add(VenueModel(id=10, name="Sân", address="Địa chỉ", district_code="CAU_GIAY"))
        for user_id in (100, 201, 211):
            db.add(
                UserModel(
                    id=user_id,
                    email=f"{user_id}@example.invalid",
                    password_hash="fixture",
                    display_name=f"P{user_id}",
                    skill_level=9,
                    gender="MALE",
                    created_at=NOW,
                    updated_at=NOW,
                )
            )
        db.flush()
        for request_id, user_id in ((900, 100), (200, 201), (210, 211)):
            db.add(
                MatchingRequestModel(
                    id=request_id,
                    user_id=user_id,
                    venue_id=10,
                    starts_at=DATA.starts_at,
                    ends_at=DATA.ends_at,
                    play_type="SINGLES",
                    proposed_fee_male_vnd=60_000,
                    proposed_fee_female_vnd=40_000,
                    budget_max_vnd=60_000,
                    gender_policy="ANY",
                    status="ACTIVE",
                    created_at=NOW - timedelta(minutes=1),
                )
            )


def test_cancel_matching_rolls_back_on_commit_failure(
    db_session_factory, matching_data, monkeypatch
):
    service, uow, _, _, _ = build(db_session_factory)

    def fail():
        raise RuntimeError("cancel commit failure")

    monkeypatch.setattr(uow, "commit", fail)
    with pytest.raises(RuntimeError, match="cancel commit failure"):
        service.cancel_matching_request(100, 900)
    with db_session_factory() as db:
        request = db.get(MatchingRequestModel, 900)
        assert request.status == "ACTIVE"
        assert request.closed_reason is None
        assert request.closed_at is None


def build(factory, *, rewrite=None):
    uow = SqlAlchemyUnitOfWork(factory, DatabaseBusyError)
    profiles = SqlAlchemyPlayerProfileReader(lambda: uow.session)
    batch = Mock(wraps=profiles)
    if rewrite is not None:
        batch.get_by_ids.side_effect = lambda ids: rewrite(profiles.get_by_ids(ids))
    repo = MatchingRepository(uow)
    service = MatchingService(
        uow=uow,
        clock=SimpleNamespace(now=lambda: NOW),
        matching_repo=repo,
        profile_reader=profiles,
        profiles_reader=batch,
        venues=VenueRepository(lambda: uow.session),
        lock_user=lambda user_id: lock_user(uow, user_id),
    )
    return service, uow, repo, profiles, batch


@pytest.mark.parametrize(
    "mode,expected", [("missing", 211), ("unspecified", 211), ("rank", 211), ("reverse", 201)]
)
def test_batch_enrichment_preserves_request_order_and_filters_profiles(
    db_session_factory, matching_data, mode, expected
):
    def rewrite(profiles):
        if mode == "missing":
            profiles.pop(201)
        elif mode == "unspecified":
            profiles[201] = replace(profiles[201], gender=Gender.UNSPECIFIED)
        elif mode == "rank":
            profiles[201] = replace(profiles[201], skill_level=rank_to_skill(12))
        return dict(reversed(list(profiles.items())))

    service, _, _, _, batch = build(db_session_factory, rewrite=rewrite)
    result = service.create_matching_request(100, DATA)
    assert [member.id for member in result.suggestion.members] == [100, expected]
    assert result.suggestion.members[0].skill_level == 9
    batch.get_by_ids.assert_called_once_with([201, 211])


@pytest.mark.parametrize("point", ["create", "candidates", "profiles", "strategy", "commit"])
def test_failure_after_replacement_rolls_back_new_request_and_keeps_old(
    db_session_factory, matching_data, monkeypatch, point
):
    service, uow, repo, _, batch = build(db_session_factory)

    def fail(*args, **kwargs):
        raise RuntimeError("injected failure")

    if point in ("create", "candidates"):
        monkeypatch.setattr(repo, point, fail)
    elif point == "profiles":
        batch.get_by_ids.side_effect = fail
    elif point == "strategy":
        monkeypatch.setattr(rules, "find_group", fail)
    else:
        monkeypatch.setattr(uow, "commit", fail)
    with pytest.raises(RuntimeError, match="injected failure"):
        service.create_matching_request(100, DATA)
    with db_session_factory() as db:
        requests = db.scalars(
            select(MatchingRequestModel).where(MatchingRequestModel.user_id == 100)
        ).all()
        assert [(r.id, r.status, r.closed_reason) for r in requests] == [(900, "ACTIVE", None)]


@pytest.mark.parametrize("db_engine", ["sqlite", "postgres"], indirect=True)
def test_failed_replacement_through_http_keeps_original_request(
    client, auth_headers, db_session_factory, matching_data, matching_payload, monkeypatch
):
    select_group = Mock(side_effect=RuntimeError("private matching failure"))
    monkeypatch.setattr(rules, "find_group", select_group)

    response = client.post("/matching/requests", headers=auth_headers(100), json=matching_payload)

    select_group.assert_called_once()
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]
    assert "private matching failure" not in response.text
    with db_session_factory() as db:
        requests = db.scalars(
            select(MatchingRequestModel).where(MatchingRequestModel.user_id == 100)
        ).all()
        assert [(r.id, r.status, r.closed_reason, r.closed_at) for r in requests] == [
            (900, "ACTIVE", None, None)
        ]


@pytest.mark.parametrize(
    "state,code", [("missing", "UNAUTHORIZED"), ("unspecified", "PROFILE_INCOMPLETE")]
)
def test_caller_profile_errors_keep_existing_request(
    db_session_factory, matching_data, monkeypatch, state, code
):
    service, _, _, profiles, _ = build(db_session_factory)
    actual = profiles.get_by_id
    monkeypatch.setattr(
        profiles,
        "get_by_id",
        lambda uid: None if state == "missing" else replace(actual(uid), gender=Gender.UNSPECIFIED),
    )
    with pytest.raises(DomainError) as raised:
        service.create_matching_request(100, DATA)
    assert raised.value.code == code


@pytest.mark.parametrize(
    "venue_id,active,code", [(999, True, "VENUE_NOT_FOUND"), (10, False, "VENUE_INACTIVE")]
)
def test_catalog_errors_are_preserved(db_session_factory, matching_data, venue_id, active, code):
    if not active:
        with db_session_factory.begin() as db:
            db.get(VenueModel, 10).is_active = False
    service, *_ = build(db_session_factory)
    with pytest.raises(DomainError) as raised:
        service.create_matching_request(100, replace(DATA, venue_id=venue_id))
    assert raised.value.code == code


@pytest.mark.parametrize(("available", "outcome"), [(True, "suggested"), (False, "no_suggestion")])
def test_matching_observes_filtered_candidates_and_selection_through_http(
    client,
    auth_headers,
    db_session_factory,
    matching_data,
    matching_payload,
    monkeypatch,
    available,
    outcome,
):
    if not available:
        with db_session_factory.begin() as session:
            for request_id in (200, 210):
                session.delete(session.get(MatchingRequestModel, request_id))
    logger = Mock()
    monkeypatch.setattr(http_telemetry, "logger", logger)
    response = client.post("/matching/requests", headers=auth_headers(100), json=matching_payload)
    assert response.status_code == 201, response.text
    assert (response.json()["suggestion"] is not None) is available
    event = json.loads(logger.info.call_args.args[0])
    assert event["request_id"] == response.headers["X-Request-ID"]
    assert event["route_template"] == "/matching/requests"
    assert event["matching_candidate_count"] == (2 if available else 0)
    assert event["matching_selection_duration_seconds"] >= 0
    assert event["matching_outcome"] == outcome
    assert event["error_code"] is None
    metrics = client.get("/metrics").text
    assert f'matching_candidate_count_count{{outcome="{outcome}"}}' in metrics


def test_session_creation_writer_failure_rolls_back_session_and_matching(
    client, auth_headers, db_session_factory, matching_data, monkeypatch
):
    from src.common.model_registry import SessionModel
    from src.modules.matching.repositories.closures import (
        SqlAlchemyMatchingRequestWriter,
    )

    original = SqlAlchemyMatchingRequestWriter.close_overlapping

    def fail_after_close(self, *args):
        original(self, *args)
        raise RuntimeError("writer failure after close")

    monkeypatch.setattr(SqlAlchemyMatchingRequestWriter, "close_overlapping", fail_after_close)
    response = client.post(
        "/sessions",
        headers=auth_headers(100),
        json={
            "venue_id": 10,
            "title": "Rollback",
            "starts_at": DATA.starts_at.isoformat(),
            "ends_at": DATA.ends_at.isoformat(),
            "play_type": "SINGLES",
            "fee_male_vnd": 60_000,
            "fee_female_vnd": 40_000,
            "min_level": "TB_MINUS",
            "max_level": "TB_PLUS",
        },
    )
    assert response.status_code == 500
    with db_session_factory() as db:
        assert db.scalars(select(SessionModel)).all() == []
        assert db.get(MatchingRequestModel, 900).status == "ACTIVE"


@pytest.mark.parametrize("invalid", ["naive-start", "naive-end", "past", "too-short"])
def test_invalid_service_time_returns_domain_error_and_keeps_old_request(
    db_session_factory, matching_data, invalid
):
    if invalid == "naive-start":
        data = replace(DATA, starts_at=DATA.starts_at.replace(tzinfo=None))
    elif invalid == "naive-end":
        data = replace(DATA, ends_at=DATA.ends_at.replace(tzinfo=None))
    elif invalid == "past":
        data = replace(DATA, starts_at=NOW, ends_at=NOW + timedelta(hours=2))
    else:
        data = replace(DATA, ends_at=DATA.starts_at + timedelta(minutes=59))
    service, *_ = build(db_session_factory)

    with pytest.raises(DomainError) as error:
        service.create_matching_request(100, data)

    assert error.value.code == "INVALID_TIME_WINDOW"
    with db_session_factory() as db:
        requests = db.scalars(
            select(MatchingRequestModel).where(MatchingRequestModel.user_id == 100)
        ).all()
        assert [(item.id, item.status, item.closed_reason) for item in requests] == [
            (900, "ACTIVE", None)
        ]


@pytest.mark.parametrize("closed_reason", [None, "REPLACED", "CONFIRMED", "CANCELLED"])
def test_matching_mapper_returns_enum_fields(db_session_factory, matching_data, closed_reason):
    if closed_reason is not None:
        with db_session_factory.begin() as db:
            request = db.get(MatchingRequestModel, 900)
            request.status = "CLOSED"
            request.closed_reason = closed_reason
            request.closed_at = NOW
    _, uow, repository, *_ = build(db_session_factory)

    with uow.read():
        request = repository.get_by_id(900)

    assert isinstance(request.play_type, PlayType)
    assert isinstance(request.gender_policy, GenderPolicy)
    assert isinstance(request.status, MatchingStatus)
    if closed_reason is None:
        assert request.closed_reason is None
    else:
        assert isinstance(request.closed_reason, CloseReason)
        assert request.closed_reason.value == closed_reason


@pytest.mark.parametrize("db_engine", ["sqlite", "postgres"], indirect=True)
@pytest.mark.parametrize("session_status", ["OPEN", "CANCELLED"])
def test_matching_overlap_only_uses_open_sessions(
    db_session_factory, matching_data, session_status
):
    with db_session_factory.begin() as db:
        game = SessionModel(
            host_user_id=201,
            venue_id=10,
            title="Overlap",
            notes="",
            starts_at=DATA.starts_at,
            ends_at=DATA.ends_at,
            play_type="SINGLES",
            fee_male_vnd=60_000,
            fee_female_vnd=40_000,
            min_level=8,
            max_level=10,
            gender_policy="ANY",
            status=session_status,
            created_at=NOW,
            cancelled_at=NOW if session_status == "CANCELLED" else None,
        )
        db.add(game)
        db.flush()
        # Mô phỏng cả dữ liệu lệch trạng thái sau import: kèo hủy, lượt còn ACCEPTED.
        db.add(
            ParticipationModel(
                user_id=201,
                session_id=game.id,
                status="ACCEPTED",
                gender_at_join="MALE",
                quoted_fee_vnd=60_000,
                created_at=NOW,
            )
        )
    _, uow, repository, *_ = build(db_session_factory)
    filters = MatchingFilter(
        venue_id=10,
        play_type=DATA.play_type,
        starts_at=DATA.starts_at,
        ends_at=DATA.ends_at,
        exclude_user_id=100,
        now=NOW,
    )

    with uow.read():
        overlaps = repository.has_accepted_overlap(201, DATA.starts_at, DATA.ends_at)
        candidates = repository.candidates(filters)

    assert overlaps is (session_status == "OPEN")
    expected_users = [211] if session_status == "OPEN" else [201, 211]
    assert [item.user_id for item in candidates] == expected_users
