"""Explicit synthetic fixture identities; never deletes or resets a database."""
from datetime import UTC, datetime
from uuid import uuid4

from pwdlib import PasswordHash
from sqlalchemy import Connection, select, text

from app.core.config import database_allowed
from app.db.models import fixture_ownership, merchants, users

OWNER = "reconcileops-synthetic-v2"


def seed(conn: Connection, analyst_password: str, reviewer_password: str) -> dict:
    if min(len(analyst_password), len(reviewer_password)) < 12 or analyst_password == reviewer_password:
        raise ValueError("distinct passwords of at least 12 characters required")
    database = conn.execute(text("select current_database()")).scalar_one()
    if not (database_allowed("development",database) or database_allowed("test",database)):
        raise ValueError("not an allowed synthetic database")
    conn.execute(text("select pg_advisory_xact_lock(14032602)"))
    marker = conn.execute(select(fixture_ownership)).mappings().one_or_none()
    if marker is None:
        if conn.execute(select(merchants.c.id).limit(1)).first():
            raise ValueError("refuse to claim a nonempty unowned database")
        conn.execute(fixture_ownership.insert().values(
            id=1, owner_tag=OWNER, installation_id=uuid4(), database_name=database, created_at=datetime.now(UTC)))
    elif marker["owner_tag"] != OWNER or marker["database_name"] != database:
        raise ValueError("invalid fixture ownership marker")
    result = {}
    for code in ("M-001", "M-002"):
        merchant_id = conn.execute(select(merchants.c.id).where(merchants.c.code == code)).scalar_one_or_none()
        if merchant_id is None:
            merchant_id = conn.execute(merchants.insert().values(code=code).returning(merchants.c.id)).scalar_one()
        result[code] = merchant_id
        for role, password in (("ANALYST", analyst_password), ("REVIEWER", reviewer_password)):
            email = f"{role.lower()}@{code.lower()}.invalid"
            row = conn.execute(select(users).where(users.c.email == email)).mappings().one_or_none()
            if row is None:
                user_id = conn.execute(users.insert().values(
                    email=email, merchant_id=merchant_id, role=role,
                    password_hash=PasswordHash.recommended().hash(password),
                ).returning(users.c.id)).scalar_one()
            else:
                if row["merchant_id"] != merchant_id or row["role"] != role or not row["active"]:
                    raise ValueError("fixture identity conflicts with existing identity")
                if not PasswordHash.recommended().verify(password,row["password_hash"]):
                    raise ValueError("existing fixture credentials do not match")
                user_id = row["id"]
            result[f"{code}:{role}"] = user_id
    return result
