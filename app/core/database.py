"""MariaDB connection, transactions and audit context.

Detailed:
    Every connection the application opens goes through connect_database(),
    so each one uses the same character set, collation and strict SQL mode,
    even on a server whose my.ini was never hardened.

    The Database class is what repositories use:
      * It runs in autocommit mode, so a plain read always sees current data.
      * `with database.transaction():` groups writes; they are committed
        together or rolled back together.
      * It remembers the signed-in user and sets @app_user_id and
        @app_workstation, which the audit triggers read. If the server drops
        the connection, a new one is opened and the context is applied again.
        It never reconnects in the middle of a transaction.
"""

import socket
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import pymysql
from pymysql.cursors import DictCursor

from app.core.exceptions import DatabaseUnavailableError, TransactionAbortedError

CHARSET = "utf8mb4"
COLLATION = "utf8mb4_unicode_ci"
STRICT_SQL_MODE = (
    "STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,"
    "NO_ZERO_IN_DATE,NO_ZERO_DATE,NO_ENGINE_SUBSTITUTION"
)
CONNECT_TIMEOUT_SECONDS = 5

# MariaDB client errors that mean the connection itself is gone
_CONNECTION_LOST_CODES = {2003, 2006, 2013, 2014, 2055, 1927, 1053}


def server_address(host: str) -> str:
    """Summary: Turn "localhost" into the IPv4 loopback address.

    Detailed:
        The server listens only on 127.0.0.1. Windows resolves "localhost" to
        the IPv6 address first, which costs about two seconds per connection
        before falling back.
    """
    return "127.0.0.1" if host.strip().lower() == "localhost" else host.strip()


def connect_database(
    user: str,
    password: str,
    database: str = "rbi_db",
    host: str = "127.0.0.1",
    port: int = 3306,
    autocommit: bool = False,
) -> pymysql.connections.Connection:
    """Summary: Open a strict-mode utf8mb4 connection.

    Detailed:
        With autocommit off (the default, used by scripts and tests) nothing
        is saved until commit() is called. Rows are returned as dictionaries
        keyed by column name.

    Args:
        user: Database account name.
        password: Database account password.
        database: Schema to select.
        host: Server address. The server only listens on this computer.
        port: Server port.
        autocommit: Whether each statement is committed by itself.

    Returns:
        An open PyMySQL connection.

    Raises:
        pymysql.err.OperationalError: The server is unreachable or the login failed.
    """
    return pymysql.connect(
        host=server_address(host),
        port=port,
        user=user,
        password=password,
        database=database,
        charset=CHARSET,
        collation=COLLATION,
        sql_mode=STRICT_SQL_MODE,
        autocommit=autocommit,
        cursorclass=DictCursor,
        connect_timeout=CONNECT_TIMEOUT_SECONDS,
    )


@dataclass(frozen=True)
class ExecuteResult:
    """Outcome of an INSERT, UPDATE, DELETE or CALL."""

    row_count: int
    last_id: int


class Database:
    """One application connection with transactions and audit context."""

    def __init__(
        self,
        connector: Callable[[], pymysql.connections.Connection],
        workstation: str | None = None,
    ) -> None:
        """Summary: Prepare a database object without connecting yet.

        Args:
            connector: Function that returns a new autocommit connection.
            workstation: Computer name stored with audit rows.
        """
        self._connector = connector
        self._workstation = (workstation or socket.gethostname())[:100]
        self._connection: pymysql.connections.Connection | None = None
        self._audit_user_id: int | None = None
        self._depth = 0
        self._failed = False

    @classmethod
    def open(
        cls,
        user: str,
        password: str,
        database: str,
        host: str = "127.0.0.1",
        port: int = 3306,
        workstation: str | None = None,
    ) -> "Database":
        """Summary: Create a Database and connect immediately.

        Raises:
            DatabaseUnavailableError: The server cannot be reached or refused the login.
        """
        instance = cls(
            lambda: connect_database(user, password, database, host, port, autocommit=True),
            workstation,
        )
        instance.connect()
        return instance

    # ------------------------------------------------------------
    # Connection handling
    # ------------------------------------------------------------
    def connect(self) -> None:
        """Summary: Open a connection and apply the audit context.

        Raises:
            DatabaseUnavailableError: The server cannot be reached or refused the login.
        """
        self.close()
        try:
            self._connection = self._connector()
            self._apply_audit_context()
        except pymysql.err.MySQLError as error:
            self._discard_connection()
            code = error.args[0] if error.args else "unknown"
            raise DatabaseUnavailableError(
                f"Cannot connect to the database (error {code}). Check that MySQL is "
                "running in XAMPP and that the connection settings are correct."
            ) from error

    def close(self) -> None:
        """Summary: Close the connection if one is open."""
        self._discard_connection()
        self._depth = 0
        self._failed = False

    def _discard_connection(self) -> None:
        connection, self._connection = self._connection, None
        if connection is not None:
            try:
                connection.close()
            except pymysql.err.Error:
                pass  # already closed or broken

    def _ensure_connected(self) -> pymysql.connections.Connection:
        """Summary: Return a live connection, reconnecting only between transactions."""
        if self._depth:
            if self._connection is None:
                raise DatabaseUnavailableError(
                    "The database connection was lost. Nothing was saved."
                )
            return self._connection
        if self._connection is not None:
            try:
                self._connection.ping()
                return self._connection
            except (pymysql.err.Error, OSError):
                self._discard_connection()
        self.connect()
        return self._connection

    # ------------------------------------------------------------
    # Audit context
    # ------------------------------------------------------------
    def set_audit_user(self, user_id: int | None) -> None:
        """Summary: Record who is acting from now on (None after sign-out).

        Detailed:
            The value is kept here, so it survives a reconnect.
        """
        self._audit_user_id = user_id
        if self._connection is not None:
            try:
                self._apply_audit_context()
            except (pymysql.err.Error, OSError):
                # The next statement reconnects and applies the stored value.
                self._discard_connection()

    def _apply_audit_context(self) -> None:
        with self._connection.cursor() as cursor:
            cursor.execute(
                "SET @app_user_id = %s, @app_workstation = %s",
                (self._audit_user_id, self._workstation),
            )

    # ------------------------------------------------------------
    # Statements
    # ------------------------------------------------------------
    def _run(self, sql: str, params: Sequence[Any] | None) -> tuple[ExecuteResult, list]:
        """Summary: Execute one parameterized statement.

        Detailed:
            Values are always passed separately from the SQL text, which is the
            protection against SQL injection.
        """
        connection = self._ensure_connected()
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                rows = list(cursor.fetchall())
                return ExecuteResult(cursor.rowcount, cursor.lastrowid), rows
        except (pymysql.err.OperationalError, pymysql.err.InterfaceError, OSError) as error:
            code = error.args[0] if error.args else None
            lost = isinstance(error, (pymysql.err.InterfaceError, OSError))
            if lost or code in _CONNECTION_LOST_CODES:
                self._discard_connection()
                raise DatabaseUnavailableError(
                    "The database connection was lost. Please try again."
                ) from error
            raise

    def query_one(self, sql: str, params: Sequence[Any] | None = None) -> dict | None:
        """Summary: First row of a query, or None."""
        rows = self._run(sql, params)[1]
        return rows[0] if rows else None

    def query_all(self, sql: str, params: Sequence[Any] | None = None) -> tuple[dict, ...]:
        """Summary: All rows of a query, as an immutable tuple."""
        return tuple(self._run(sql, params)[1])

    def execute(self, sql: str, params: Sequence[Any] | None = None) -> ExecuteResult:
        """Summary: Run a statement that changes data or calls a procedure."""
        return self._run(sql, params)[0]

    def execute_outside_transaction(
        self, sql: str, params: Sequence[Any] | None = None
    ) -> ExecuteResult:
        """Summary: Run a procedure that manages its own transaction (purge).

        Raises:
            RuntimeError: Called while a transaction is open (a programming error).
        """
        if self._depth:
            raise RuntimeError("This procedure must be called outside a transaction.")
        return self.execute(sql, params)

    # ------------------------------------------------------------
    # Transactions
    # ------------------------------------------------------------
    @property
    def in_transaction(self) -> bool:
        """Whether a transaction() block is currently open."""
        return self._depth > 0

    @contextmanager
    def transaction(self) -> Iterator["Database"]:
        """Summary: Commit the block's changes together, or none of them.

        Detailed:
            A nested block joins the outer transaction. If any nested block
            fails, the whole transaction is rolled back, even when the error
            was caught in between.

        Raises:
            TransactionAbortedError: A nested step failed earlier in the block.
            DatabaseUnavailableError: The connection was lost.
        """
        if self._depth:
            self._depth += 1
            try:
                yield self
            except BaseException:
                self._failed = True
                raise
            finally:
                self._depth -= 1
            return

        connection = self._ensure_connected()
        try:
            connection.begin()
        except (pymysql.err.Error, OSError) as error:
            self._discard_connection()
            raise DatabaseUnavailableError("The database connection was lost.") from error
        self._depth = 1
        self._failed = False
        try:
            yield self
            if self._failed:
                raise TransactionAbortedError("A step failed, so nothing was saved.")
        except BaseException:
            self._rollback()
            raise
        else:
            self._commit()
        finally:
            self._depth = 0
            self._failed = False

    def _commit(self) -> None:
        if self._connection is None:
            raise DatabaseUnavailableError("The database connection was lost. Nothing was saved.")
        try:
            self._connection.commit()
        except (pymysql.err.Error, OSError) as error:
            self._discard_connection()
            raise DatabaseUnavailableError(
                "The database connection was lost while saving."
            ) from error

    def _rollback(self) -> None:
        if self._connection is None:
            return
        try:
            self._connection.rollback()
        except (pymysql.err.Error, OSError):
            # A broken connection is rolled back by the server.
            self._discard_connection()
