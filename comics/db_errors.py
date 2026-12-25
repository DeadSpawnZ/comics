"""What a database error means, for the code that answers it instead of failing: a unique value
repeated by a concurrent request, or a row lock waited for too long. Django's database errors keep
the driver's arguments, so the error is told by the MySQL error code first, or by SQLite's message
(the test settings' database)."""

from __future__ import annotations

from django.db import IntegrityError, OperationalError

# MySQL's ER_DUP_ENTRY, and the start of SQLite's message for the same refusal.
MYSQL_DUPLICATE_ENTRY = 1062
SQLITE_UNIQUE_FAILED = "UNIQUE constraint failed"
# MySQL's ER_LOCK_WAIT_TIMEOUT: a statement waited for a row lock longer than innodb_lock_wait_timeout.
MYSQL_LOCK_WAIT_TIMEOUT = 1205


def is_duplicate_key(error: IntegrityError) -> bool:
    """Whether the database refused the statement of `error` for repeating a unique value, and not for
    another constraint (e.g. a foreign key to a deleted row)."""
    first = error.args[0] if error.args else None
    return first == MYSQL_DUPLICATE_ENTRY or (isinstance(first, str) and first.startswith(SQLITE_UNIQUE_FAILED))


def is_lock_wait_timeout(error: OperationalError) -> bool:
    """Whether `error` is MySQL's lock wait timeout (MYSQL_LOCK_WAIT_TIMEOUT)."""
    return bool(error.args) and error.args[0] == MYSQL_LOCK_WAIT_TIMEOUT
