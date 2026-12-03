import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from time import perf_counter
from typing import Literal, Self

from sqlalchemy import Connection, select
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError
from sqlalchemy.orm import InstrumentedAttribute, Session, sessionmaker

from src.common.db_errors import (
    is_connection_failure,
    is_database_busy,
    is_statement_timeout,
    sqlstate,
)
from src.common.db_telemetry import observe_duration, record_database_error
from src.common.errors import DatabaseTimeoutError, DatabaseUnavailableError
from src.common.metrics import (
    db_acquire_duration,
    db_lock_acquire_duration,
    db_transaction_duration,
)

logger = logging.getLogger(__name__)


class SqlAlchemyUnitOfWork:
    """Quản lý DB Session và transaction cho một thao tác nghiệp vụ."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        busy_error_factory: Callable[[], Exception],
    ) -> None:
        self._session_factory = session_factory
        self._busy_error_factory = busy_error_factory
        self._session: Session | None = None
        self._write_mode = False
        self._committed = False
        self._phase = "acquire"

    @property
    def session(self) -> Session:
        """DB Session cho các repository, chỉ dùng trong transaction."""
        if self._session is None:
            raise RuntimeError("No active unit of work")
        if self._committed:
            raise RuntimeError("Unit of work already committed")

        return self._session

    def write(self) -> AbstractContextManager[Self]:
        return self._transaction(write=True)

    def read(self) -> AbstractContextManager[Self]:
        return self._transaction(write=False)

    @contextmanager
    def _transaction(self, write: bool) -> Iterator[Self]:
        if self._session is not None:
            raise RuntimeError("Nested unit of work is not allowed")

        with self._session_factory() as session:
            self._session = session
            self._write_mode = write
            self._committed = False
            self._phase = "acquire"
            dialect = session.get_bind().dialect.name
            postgres = dialect == "postgresql"
            transaction_start = None
            transaction_outcome = "rolled_back"
            operation_failed = False

            try:
                connection = self._acquire_connection(session, dialect)
                transaction_start = perf_counter()
                self._phase = "begin"
                if postgres:
                    isolation = (
                        "READ COMMITTED, READ WRITE" if write else "REPEATABLE READ, READ ONLY"
                    )
                    connection.exec_driver_sql(f"SET TRANSACTION ISOLATION LEVEL {isolation}")
                else:
                    statement = "BEGIN IMMEDIATE" if write else "BEGIN"
                    connection.exec_driver_sql(statement)
                self._phase = "execute"
                yield self
            except BaseException as error:
                operation_failed = True
                cause = error.__cause__
                record_database_error(
                    cause if isinstance(cause, (DBAPIError, TimeoutError)) else error,
                    self._phase,
                )
                if isinstance(error, DatabaseUnavailableError) and error.outcome_unknown:
                    transaction_outcome = "unknown"
                else:
                    translated = self._translate_error(error, postgres)
                    if translated is not None:
                        raise translated from error
                raise
            finally:
                if self._committed:
                    transaction_outcome = "committed"
                try:
                    session.rollback()
                except Exception as error:
                    if transaction_outcome == "rolled_back":
                        transaction_outcome = "failed"
                    if not operation_failed:
                        record_database_error(error, "rollback")
                        raise
                finally:
                    self._session = None
                    self._write_mode = False
                    self._committed = False
                    if transaction_start is not None:
                        observe_duration(
                            db_transaction_duration,
                            transaction_start,
                            dialect,
                            "write" if write else "read",
                            transaction_outcome,
                        )

    @staticmethod
    def _acquire_connection(session: Session, dialect: str) -> Connection:
        started_at = perf_counter()
        outcome = "acquired"
        try:
            return session.connection()
        except TimeoutError:
            outcome = "timeout"
            raise
        except BaseException:
            outcome = "error"
            raise
        finally:
            observe_duration(db_acquire_duration, started_at, dialect, outcome)

    def _translate_error(self, error: BaseException, postgres: bool) -> Exception | None:
        if postgres and isinstance(error, TimeoutError):
            return self._busy_error_factory()
        if not isinstance(error, DBAPIError):
            return None
        if is_database_busy(error):
            return self._busy_error_factory()
        if postgres:
            if is_statement_timeout(error):
                return DatabaseTimeoutError()
            if is_connection_failure(error) or (
                self._phase == "acquire"
                and isinstance(error, OperationalError)
                and sqlstate(error) is None
            ):
                # libpq may fail to connect before it receives a SQLSTATE.
                return DatabaseUnavailableError()
            if sqlstate(error) == "57014":
                logger.warning("query_cancelled_unknown")
        return None

    def lock_row(
        self,
        column: InstrumentedAttribute[int],
        row_id: int,
        *,
        target: Literal["session", "user"] | None = None,
    ) -> bool:
        """Khóa bản ghi do repository chọn trong cùng giao dịch ghi."""
        session = self.session
        if not self._write_mode:
            raise RuntimeError("Row locks require a write unit of work")
        statement = select(column).where(column == row_id)
        dialect = session.get_bind().dialect.name
        if dialect != "postgresql":
            # SQLite's BEGIN IMMEDIATE already protects the whole write operation.
            return session.scalar(statement) is not None

        started_at = perf_counter()
        outcome = "error"
        try:
            found = session.scalar(statement.with_for_update()) is not None
            outcome = "acquired" if found else "missing"
            return found
        except DBAPIError as error:
            if sqlstate(error) == "55P03":
                outcome = "timeout"
            raise
        finally:
            if target is not None:
                observe_duration(db_lock_acquire_duration, started_at, dialect, target, outcome)

    def commit(self) -> None:
        """Commit một lần khi thao tác ghi đã hoàn thành."""
        session = self.session

        if not self._write_mode:
            raise RuntimeError("Cannot commit a read unit of work")

        self._phase = "commit"
        try:
            session.commit()
        except DBAPIError as error:
            if session.get_bind().dialect.name == "postgresql" and is_connection_failure(error):
                raise DatabaseUnavailableError(outcome_unknown=True) from error
            raise
        self._committed = True
        self._phase = "execute"
