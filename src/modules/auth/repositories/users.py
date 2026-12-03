from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.common.db_errors import is_unique_violation
from src.common.enums import Gender, rank_to_skill, skill_to_rank
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.auth.models import UserModel
from src.modules.auth.records import (
    EmailAlreadyExistsError,
    NewUser,
    User,
    UserCredentials,
)


def to_user(model: UserModel) -> User:
    return User(
        id=model.id,
        email=model.email,
        display_name=model.display_name,
        skill_level=rank_to_skill(model.skill_level),
        gender=Gender(model.gender),
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def lock_user(uow: SqlAlchemyUnitOfWork, row_id: int) -> bool:
    return uow.lock_row(UserModel.id, row_id, target="user")


class SqlAlchemyUserRepository:
    def __init__(self, session_provider: Callable[[], Session]) -> None:
        self._session_provider = session_provider

    def get_by_email(self, email: str) -> User | None:
        statement = select(UserModel).where(UserModel.email == email)
        model = self._session_provider().scalar(statement)

        if model is None:
            return None

        return to_user(model)

    def get_credentials_by_email(
        self,
        email: str,
    ) -> UserCredentials | None:
        statement = select(UserModel).where(UserModel.email == email)
        model = self._session_provider().scalar(statement)

        if model is None:
            return None

        return UserCredentials(
            user_id=model.id,
            password_hash=model.password_hash,
        )

    def create(self, data: NewUser) -> User:
        model = UserModel(
            email=data.email,
            password_hash=data.password_hash,
            display_name=data.display_name,
            skill_level=skill_to_rank(data.skill_level),
            gender=data.gender.value,
            created_at=data.created_at,
            updated_at=data.created_at,
        )

        session = self._session_provider()
        session.add(model)

        try:
            session.flush()
        except IntegrityError as exc:
            if is_unique_violation(
                exc, postgres_constraint="uq_users_email", sqlite_columns="users.email"
            ):
                raise EmailAlreadyExistsError() from exc
            raise

        return to_user(model)

    def get_by_id(self, user_id: int) -> User | None:
        model = self._session_provider().get(UserModel, user_id)
        if model is None:
            return None

        return to_user(model)
