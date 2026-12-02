from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.common.enums import Gender, SkillLevel


@dataclass(frozen=True)
class PlayerProfile:
    id: int
    display_name: str
    skill_level: SkillLevel
    gender: Gender


class PlayerProfileReader(Protocol):
    def get_by_id(self, user_id: int) -> PlayerProfile | None: ...


class PlayerProfilesReader(Protocol):
    def get_by_ids(self, user_ids: list[int]) -> dict[int, PlayerProfile]: ...


@dataclass(frozen=True)
class User:
    id: int
    email: str
    display_name: str
    skill_level: SkillLevel
    gender: Gender
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class NewUser:
    email: str
    password_hash: str
    display_name: str
    skill_level: SkillLevel
    gender: Gender
    created_at: datetime


class EmailAlreadyExistsError(Exception):
    """Email đã được đăng ký."""


@dataclass(frozen=True)
class UserCredentials:
    user_id: int
    password_hash: str


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, password: str, password_hash: str) -> bool: ...


class InvalidCredentialsError(Exception):
    """Email hoặc mật khẩu không đúng."""


@dataclass(frozen=True)
class AccessToken:
    access_token: str
    expires_in: int
    token_type: str = "bearer"


class TokenIssuer(Protocol):
    def issue(self, user_id: int) -> AccessToken: ...
