from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import Identity
from app.services import audit
from core.db.models import User
from core.domain.accounts import PURGE_AFTER


async def upsert_from_identity(db: AsyncSession, identity: Identity) -> User:
    """Find the user for this identity, creating the row the first time they sign in.

    ON CONFLICT makes it safe when two first requests arrive at once: both try to insert,
    one wins, the other just updates the same row.
    """
    # Fast path, almost every request: the user exists and nothing changed. A read only.
    existing = await db.scalar(select(User).where(User.auth_provider_id == identity.subject))
    if existing is not None and existing.email == identity.email:
        return existing

    stmt = insert(User).values(auth_provider_id=identity.subject, email=identity.email)
    stmt = stmt.on_conflict_do_update(
        index_elements=[User.auth_provider_id], set_={"email": stmt.excluded.email}
    ).returning(User.id)
    try:
        user_id = await db.scalar(stmt)
        await db.commit()
    except IntegrityError as e:
        # The email belongs to a different sign-in identity (e.g. a second auth provider).
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "this email is already linked to another sign-in"
        ) from e
    user = await db.scalar(
        select(User).where(User.id == user_id).execution_options(populate_existing=True)
    )
    assert user is not None
    return user


def purge_due_at(user: User) -> datetime | None:
    return user.deleted_at + PURGE_AFTER if user.deleted_at else None


async def schedule_deletion(db: AsyncSession, user: User) -> User:
    if user.deleted_at is None:
        user.deleted_at = datetime.now(UTC)
        audit.record(db, action="account.deletion_requested", user_id=user.id,
                     target_type="user", target_id=str(user.id))  # fmt: skip
        await db.commit()
    return user


async def restore(db: AsyncSession, user: User) -> User:
    if user.deleted_at is not None:
        user.deleted_at = None
        audit.record(db, action="account.deletion_cancelled", user_id=user.id,
                     target_type="user", target_id=str(user.id))  # fmt: skip
        await db.commit()
    return user
