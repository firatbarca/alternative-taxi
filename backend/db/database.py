"""SQLAlchemy engine and session management with strict 0600 SQLite file permissions."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def _extract_sqlite_file_path(database_url: str) -> Path | None:
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return None
    raw_path = database_url[len(prefix) :]
    if raw_path == ":memory:" or raw_path.startswith("file:"):
        return None
    return Path(raw_path)


def ensure_secure_sqlite_permissions(database_url: str) -> None:
    """Create parent dir (0700) and enforce 0600 permissions on local SQLite database files."""
    db_path = _extract_sqlite_file_path(database_url)
    if db_path is None:
        return
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(db_path.parent, 0o700)
    if not db_path.exists():
        fd = os.open(str(db_path), os.O_WRONLY | os.O_CREAT, 0o600)
        os.close(fd)
    if os.name == "posix":
        os.chmod(db_path, 0o600)


class DatabaseManager:
    """Manages SQLAlchemy engine and transactional sessions without mutating schema at startup."""

    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        ensure_secure_sqlite_permissions(database_url)
        connect_args: dict[str, object] = {}
        if database_url.startswith("sqlite:///"):
            connect_args["check_same_thread"] = False
        self.engine: Engine = create_engine(
            database_url,
            connect_args=connect_args,
            future=True,
            pool_pre_ping=True,
        )
        self._session_factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )

    def get_session(self) -> Generator[Session, None, None]:
        session = self._session_factory()
        try:
            yield session
        finally:
            session.close()

    def session(self) -> Session:
        return self._session_factory()

    def dispose(self) -> None:
        self.engine.dispose()
