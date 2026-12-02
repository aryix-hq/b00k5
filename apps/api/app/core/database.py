from __future__ import annotations
import uuid
from typing import AsyncGenerator, Optional, Union
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import declarative_base, Session
from sqlalchemy import text, event, select
from app.core.config import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    future=True,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    pool_recycle=300
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False
)

Base = declarative_base()

async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Base session generator without tenant context (for auth, setup, public endpoints)."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()

get_db = get_db_session

async def set_tenant_context(
    session: AsyncSession,
    tenant_id: str | uuid.UUID,
    user_id: Optional[str | uuid.UUID] = None,
    role: Optional[str] = None
) -> None:
    """
    Enforces PostgreSQL Row-Level Security (RLS) for the current session transaction.
    Switches to the non-superuser role `b00k5_app` (NOBYPASSRLS) and sets:
      app.current_tenant
      app.current_user_id
      app.current_user_role
    using transaction-scoped SET LOCAL so pooled connections never leak state.
    """
    tenant_str = str(tenant_id)
    # Validate UUID format to prevent SQL injection in session setting
    uuid.UUID(tenant_str)
    await session.execute(text("SET LOCAL ROLE b00k5_app"))
    await session.execute(text(f"SET LOCAL app.current_tenant = '{tenant_str}'"))
    if user_id:
        u_str = str(user_id)
        uuid.UUID(u_str)
        await session.execute(text(f"SET LOCAL app.current_user_id = '{u_str}'"))
    if role:
        r_str = str(role).lower().replace("'", "").strip()
        await session.execute(text(f"SET LOCAL app.current_user_role = '{r_str}'"))


@event.listens_for(Session, "before_flush")
def _enforce_journal_entry_period_lock(session: Session, flush_context, instances) -> None:
    """
    RES-BIZ-01: Global SQLAlchemy guard preventing any module from inserting a JournalEntry
    into a closed financial period or closed FiscalYear.
    """
    from app.models.ledger import JournalEntry, FiscalYear
    from app.models.tenant import Tenant
    from app.services.period_close_engine import PeriodCloseEngine

    new_entries = [
        obj for obj in session.new
        if isinstance(obj, JournalEntry)
        and getattr(obj, "reference_type", None) != "year_end_close"
        and getattr(obj, "entry_date", None) is not None
        and getattr(obj, "tenant_id", None) is not None
    ]
    if not new_entries:
        return

    checked_tenants = {}
    for entry in new_entries:
        tid = entry.tenant_id
        if tid not in checked_tenants:
            checked_tenants[tid] = session.execute(
                select(Tenant).where(Tenant.id == tid)
            ).scalar_one_or_none()
        tenant_obj = checked_tenants[tid]
        if tenant_obj:
            PeriodCloseEngine.verify_period_is_open(tenant_obj, entry.entry_date)

        closed_fy = session.execute(
            select(FiscalYear.id).where(
                FiscalYear.tenant_id == tid,
                FiscalYear.is_closed == True,
                FiscalYear.start_date <= entry.entry_date,
                FiscalYear.end_date >= entry.entry_date,
            )
        ).scalar_one_or_none()
        if closed_fy:
            raise PermissionError(
                f"Period Lockout Error: Entry date {entry.entry_date} falls inside a closed FiscalYear."
            )


