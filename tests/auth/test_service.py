from unittest.mock import MagicMock

import pytest

from src.common.enums import Gender, SkillLevel
from src.common.ports import UnitOfWork
from src.modules.auth.records import (
    EmailAlreadyExistsError,
    NewUser,
    User,
)
from src.modules.auth.security import Argon2PasswordHasher
from src.modules.auth.services.auth import AuthService


class FakeUserRepository:
    def __init__(self) -> None:
        self.users: dict[str, User] = {}
        self.saved_data: NewUser | None = None

    def get_by_email(self, email: str) -> User | None:
        return self.users.get(email)

    def create(self, data: NewUser) -> User:
        if data.email in self.users:
            raise EmailAlreadyExistsError()

        user = User(
            id=len(self.users) + 1,
            email=data.email,
            display_name=data.display_name,
            skill_level=data.skill_level,
            gender=data.gender,
            created_at=data.created_at,
            updated_at=data.created_at,
        )
        self.users[data.email] = user
        self.saved_data = data
        return user


def test_registers_stores_password_hash() -> None:
    repository = FakeUserRepository()
    hasher = Argon2PasswordHasher()
    service = AuthService(repository, hasher, MagicMock(spec=UnitOfWork))

    user = service.register(
        email=" Player01@example.com ",
        password="example-password",
        display_name="Player 01",
        skill_level=SkillLevel.TB,
        gender=Gender.MALE,
    )

    assert user.id == 1
    assert user.email == "player01@example.com"
    assert user.display_name == "Player 01"
    assert user.skill_level == SkillLevel.TB
    assert user.gender == Gender.MALE

    saved = repository.saved_data
    assert saved is not None
    assert saved.password_hash != "example-password"
    assert hasher.verify("example-password", saved.password_hash)
    assert not hasher.verify("wrong_password", saved.password_hash)


def test_register_rejects_duplicate_email() -> None:
    repository = FakeUserRepository()
    service = AuthService(repository, Argon2PasswordHasher(), MagicMock(spec=UnitOfWork))

    service.register(
        email="player01@example.com",
        password="example-password",
        display_name="Player 01",
        skill_level=SkillLevel.TB,
        gender=Gender.MALE,
    )

    with pytest.raises(EmailAlreadyExistsError):
        service.register(
            email="PLAYER01@EXAMPLE.com",
            password="another-password",
            display_name="Player 02",
            skill_level=SkillLevel.TB,
            gender=Gender.FEMALE,
        )

    assert len(repository.users) == 1
