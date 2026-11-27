"""Fail-closed target validation before any synthetic fixture reset.

Only verifies ownership in this slice; T38 must implement and validate
the destructive transaction on a fresh isolated volume, never the shared CI DB.
"""
from uuid import UUID

from sqlalchemy import select, text

from app.db.models import fixture_ownership
from app.db.seed import OWNER

ALLOWED={"development":"reconcileops_demo","test":"reconcileops_test"}
HOSTS={"localhost","127.0.0.1","::1","db"}


class ResetRefused(ValueError):
    pass


def validate_target(conn,app_env,target,confirm,installation):
    url=conn.engine.url
    if (app_env not in ALLOWED or target!=ALLOWED[app_env] or confirm!=target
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
