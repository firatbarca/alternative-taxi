"""SQLAlchemy-backed TTL cache for strictly non-PII payloads (FX rates & quantized routes)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import CursorResult, delete, select
from sqlalchemy.exc import SQLAlchemyError

from backend.db.database import DatabaseManager
from backend.db.models import TTLCacheRow

logger = logging.getLogger(__name__)


class TTLCacheService:
    """Stores short-lived non-personal JSON payloads with explicit expiration."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def get(self, cache_key: str) -> dict[str, Any] | None:
        now = datetime.now(UTC)
        try:
            with self._db.session() as session:
                row = session.execute(
                    select(TTLCacheRow).where(TTLCacheRow.cache_key == cache_key)
                ).scalar_one_or_none()
                if row is None:
                    return None
                expires = row.expires_at
                if expires.tzinfo is None:
                    expires = expires.replace(tzinfo=UTC)
                if expires <= now:
                    session.delete(row)
                    session.commit()
                    return None
                loaded: Any = json.loads(row.payload_json)
                return loaded if isinstance(loaded, dict) else None
        except (SQLAlchemyError, ValueError) as exc:
            logger.warning("Cache read skipped due to %s", type(exc).__name__)
            return None

    def set(
        self, cache_key: str, namespace: str, payload: dict[str, Any], ttl_seconds: int
    ) -> None:
        expires_at = datetime.now(UTC) + timedelta(seconds=ttl_seconds)
        serialized = json.dumps(payload, default=str)
        try:
            with self._db.session() as session:
                existing = session.get(TTLCacheRow, cache_key)
                if existing is None:
                    session.add(
                        TTLCacheRow(
                            cache_key=cache_key,
                            namespace=namespace,
                            payload_json=serialized,
                            expires_at=expires_at,
                        )
                    )
                else:
                    existing.payload_json = serialized
                    existing.expires_at = expires_at
                session.commit()
        except SQLAlchemyError as exc:
            logger.warning("Cache write skipped due to %s", type(exc).__name__)

    def purge_expired(self) -> int:
        now = datetime.now(UTC)
        try:
            with self._db.session() as session:
                result = session.execute(delete(TTLCacheRow).where(TTLCacheRow.expires_at <= now))
                session.commit()
                if isinstance(result, CursorResult):
                    return int(result.rowcount or 0)
                return 0
        except SQLAlchemyError as exc:
            logger.warning("Cache purge skipped due to %s", type(exc).__name__)
            return 0
