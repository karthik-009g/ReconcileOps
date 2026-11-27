"""Fail-closed synthetic reset; exact ownership and schema before any deletion."""
from uuid import UUID

from sqlalchemy import select, text

from app.core.config import database_allowed
from app.db.models import Base, fixture_ownership
from app.db.seed import OWNER

HOSTS={"localhost","127.0.0.1","::1","db"}


class ResetRefused(ValueError):
    pass


def validate_target(conn,app_env,target,confirm,installation):
    url=conn.engine.url
    if (not database_allowed(app_env,target) or confirm!=target
            or url.database!=target or url.host not in HOSTS or url.drivername!="postgresql+psycopg"
            or url.query or not url.username or not url.password or not isinstance(installation,UUID)):
        raise ResetRefused("TARGET_REFUSED")
    if conn.execute(text("SELECT current_database(), current_schema()")).one()!=(target,"public"):
        raise ResetRefused("CONNECTED_TARGET_REFUSED")
    if conn.execute(text("SELECT to_regclass('public.fixture_ownership')")).scalar_one() is None:
        raise ResetRefused("OWNERSHIP_MARKER_MISSING")
    marker=conn.execute(select(fixture_ownership).where(fixture_ownership.c.id==1)
                        .with_for_update()).mappings().one_or_none()
    if (marker is None or marker["owner_tag"]!=OWNER or marker["database_name"]!=target
            or marker["installation_id"] is None or marker["installation_id"]!=installation):
        raise ResetRefused("OWNERSHIP_MARKER_REFUSED")
    return True



def reset_owned(conn,app_env,target,confirm,installation):
    """Caller owns one transaction. Preserve schema, marker and migrations.

    Require stopped application services. No CASCADE, no dynamic user SQL,
    no database drops, and no reset of tables outside the known application.
    """
    if app_env=="test" and target=="reconcileops_test":
        raise ResetRefused("SHARED_TEST_RESET_REFUSED")
    if not conn.execute(text("SELECT pg_try_advisory_xact_lock(14032602)")).scalar_one():
        raise ResetRefused("RESET_LOCK_BUSY")
    validate_target(conn,app_env,target,confirm,installation)
    # Refuse unrelated sessions, including idle application pools. This is
    # an operational safeguard, not a substitute for stopping the services.
    others=conn.execute(text("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                             "AND pid<>pg_backend_pid() AND backend_type='client backend'")).scalar_one()
    if others:
        raise ResetRefused("OTHER_DATABASE_SESSIONS")
    actual=set(conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'")).scalars())
    expected=set(Base.metadata.tables)|{"alembic_version"}
    if actual!=expected:
        raise ResetRefused("UNEXPECTED_SCHEMA")
    names=sorted(set(Base.metadata.tables)-{"fixture_ownership"})
    # Identifiers originate only from fixed ORM metadata, never CLI input.
    quote=conn.dialect.identifier_preparer.quote_identifier
    tables=", ".join("public."+quote(name) for name in names)
    conn.execute(text("LOCK TABLE "+tables+" IN ACCESS EXCLUSIVE MODE NOWAIT"))
    # Refuse an active job even when workers have been stopped.
    active=conn.execute(text("SELECT count(*) FROM public.investigations WHERE status IN ('QUEUED','RUNNING')")).scalar_one()
    if active:
        raise ResetRefused("ACTIVE_INVESTIGATIONS")
    conn.execute(text("TRUNCATE TABLE "+tables+" RESTART IDENTITY RESTRICT"))
    return len(names)
