from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models import AuditLog


def record(
    db: AsyncSession,
    *,
    action: str,
    user_id: UUID | None,
    actor: str = "user",
    target_type: str | None = None,
    target_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    """Add an audit entry to the current transaction: it's saved only if the change is."""
    db.add(
        AuditLog(
            user_id=user_id,
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            payload=payload or {},
        )
    )
