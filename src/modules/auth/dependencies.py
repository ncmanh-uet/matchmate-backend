from src.common.config import load_settings
from src.common.database import create_session_factory, engine
from src.common.errors import DatabaseBusyError
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.auth.records import User
from src.modules.auth.repositories.users import SqlAlchemyUserRepository
from src.modules.auth.security import Argon2PasswordHasher
from src.modules.auth.services.auth import AuthService
from src.modules.auth.tokens import JwtTokenIssuer

_session_factory = create_session_factory(engine)


def provide_auth_service() -> AuthService:
    uow = SqlAlchemyUnitOfWork(
        session_factory=_session_factory,
        busy_error_factory=DatabaseBusyError,
    )

    return AuthService(
        user_repository=SqlAlchemyUserRepository(lambda: uow.session),
        password_hasher=Argon2PasswordHasher(),
        uow=uow,
    )


def provide_token_issuer() -> JwtTokenIssuer:
    settings = load_settings()
    return JwtTokenIssuer(
        secret_key=settings.jwt_secret_key,
        ttl_seconds=settings.access_token_expire_seconds,
    )


def lookup_authenticated_user(user_id: int) -> User | None:
    uow = SqlAlchemyUnitOfWork(
        session_factory=_session_factory,
        busy_error_factory=DatabaseBusyError,
    )

    with uow.read():
        return SqlAlchemyUserRepository(lambda: uow.session).get_by_id(user_id)
