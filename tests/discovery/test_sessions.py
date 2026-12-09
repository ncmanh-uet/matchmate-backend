from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from src.common.enums import Gender, PlayType, SkillLevel, skill_to_rank
from src.common.errors import DomainError
from src.modules.discovery.records import SessionFilter, SessionSearchInput
from src.modules.discovery.routers.sessions import to_session_search_input
from src.modules.discovery.schemas import SessionQuery
from src.modules.discovery.services.sessions import DiscoveryService


def _first(enum_cls):
    return next(iter(enum_cls))


def test_session_query_defaults():
    query = SessionQuery()

    assert query.limit == 20
    assert query.offset == 0
    assert query.only_available is True
    assert query.host_me is False


@pytest.mark.parametrize(
    "payload",
    [
        {"venue_id": 0},
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"max_fee_vnd": -1},
        {"available_from": "2026-11-01T10:00:00Z"},
        {"available_to": "2026-11-01T12:00:00Z"},
        {"unknown_filter": True},
    ],
)
def test_session_query_rejects_invalid_values(payload):
    with pytest.raises(ValidationError):
        SessionQuery(**payload)


def test_session_query_rejects_reversed_or_equal_time_window():
    start = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)

    with pytest.raises(ValidationError):
        SessionQuery(
            available_from=start,
            available_to=start,
        )

    with pytest.raises(ValidationError):
        SessionQuery(
            available_from=start + timedelta(hours=2),
            available_to=start,
        )


def test_session_query_accepts_complete_time_window():
    start = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)
    query = SessionQuery(
        available_from=start,
        available_to=start + timedelta(hours=2),
    )

    assert query.available_from is not None
    assert query.available_to is not None
    assert query.available_from < query.available_to


def test_to_session_search_input_maps_user_filters():
    skill = _first(SkillLevel)
    gender = _first(Gender)
    play_type = _first(PlayType)
    query = SessionQuery(
        district_code="Q1",
        venue_id=3,
        play_type=play_type,
        skill_level=skill,
        gender=gender,
        max_fee_vnd=50000,
        only_available=False,
        host_me=True,
        limit=10,
        offset=5,
    )

    result = to_session_search_input(query)

    assert isinstance(result, SessionSearchInput)
    assert result.district_code == "Q1"
    assert result.venue_id == 3
    assert result.play_type == play_type
    assert result.skill_level == skill_to_rank(skill)
    assert result.gender == gender
    assert result.max_fee_vnd == 50000
    assert result.only_available is False
    assert result.host_me is True
    assert (result.limit, result.offset) == (10, 5)
    assert not hasattr(result, "now")
    assert not hasattr(result, "host_user_id")


def test_to_session_search_input_keeps_public_search():
    query = SessionQuery(host_me=False)

    result = to_session_search_input(query)

    assert result.host_me is False


@pytest.mark.parametrize("host_me", [False, True])
@pytest.mark.parametrize("only_available", [False, True])
def test_service_resolves_clock_and_host_filters(host_me, only_available):
    now = datetime(2030, 11, 1, tzinfo=timezone.utc)
    uow = Mock()
    uow.read.return_value = nullcontext()
    repository = Mock()
    service = DiscoveryService(uow, SimpleNamespace(now=lambda: now), repository)
    data = SessionSearchInput(
        host_me=host_me, only_available=only_available, district_code="Q1", limit=10, offset=2
    )

    result = service.search_sessions(data, viewer_id=42)

    assert result is repository.find_sessions.return_value
    filters = repository.find_sessions.call_args.args[0]
    assert isinstance(filters, SessionFilter)
    assert filters.now == now
    assert filters.host_user_id == (42 if host_me else None)
    assert filters.only_listable is (not host_me)
    assert filters.only_available is (False if host_me else only_available)
    assert filters.district_code == "Q1"
    assert (filters.limit, filters.offset) == (10, 2)
    assert data.only_available is only_available


def test_host_search_requires_login_before_opening_read_transaction():
    uow = Mock()
    repository = Mock()
    service = DiscoveryService(uow, Mock(), repository)

    with pytest.raises(DomainError) as error:
        service.search_sessions(SessionSearchInput(host_me=True), viewer_id=None)

    assert error.value.code == "UNAUTHORIZED"
    uow.read.assert_not_called()
    repository.find_sessions.assert_not_called()
