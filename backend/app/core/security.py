"""Signed short-lived JWTs, Argon2 password verification and current DB identity."""
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy import select

from app.core.errors import ApiError
from app.db import models as m

PASSWORD=PasswordHash.recommended()
BEARER=HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Identity:
    user_id: UUID
    merchant_id: UUID
    email: str
    role: str
    auth_version: int


def unauthenticated():
    return ApiError(401,"UNAUTHENTICATED","Invalid or expired credentials.")


def signing_key(settings):
    key=settings.jwt_secret.get_secret_value() if settings.jwt_secret is not None else ""
    if (len(key.encode("utf-8"))<32 or key.startswith(("replace-","change-"))
            or not settings.jwt_issuer or not settings.jwt_audience):
        raise ApiError(503,"AUTH_UNAVAILABLE","Authentication is not configured.")
    return key


def identity(row):
    return Identity(row["id"],row["merchant_id"],row["email"],row["role"],row["auth_version"])


def issue_token(user,settings):
    key=signing_key(settings)
    now=int(datetime.now(UTC).timestamp())
    return jwt.encode({"sub":str(user.user_id),"merchant_id":str(user.merchant_id),"role":user.role,
        "auth_version":user.auth_version,"iss":settings.jwt_issuer,"aud":settings.jwt_audience,
        "iat":now,"nbf":now,"exp":now+settings.access_token_ttl_seconds,"jti":str(uuid4())},
        key,algorithm="HS256")


def authenticate_token(token,settings,conn):
    key=signing_key(settings)
    if not isinstance(token,str) or len(token)>4096:
        raise unauthenticated()
    try:
        claims=jwt.decode(token,key,algorithms=["HS256"],issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,options={"require":["sub","merchant_id","role","auth_version",
            "iss","aud","iat","nbf","exp","jti"],"strict_aud":True})
        uid=UUID(claims["sub"])
        mid=UUID(claims["merchant_id"])
        UUID(claims["jti"])
        if (any(type(claims[k]) is not int for k in ("iat","nbf","exp","auth_version"))
                or claims["auth_version"]<1 or claims["role"] not in {"ANALYST","REVIEWER"}
                or claims["nbf"]!=claims["iat"] or not 0<claims["exp"]-claims["iat"]<=900):
            raise ValueError("invalid claims")
    except (jwt.InvalidTokenError,ValueError,TypeError,KeyError,AttributeError):
        raise unauthenticated() from None
    row=conn.execute(select(m.users).where(m.users.c.id==uid)).mappings().one_or_none()
    if (row is None or not row["active"] or row["merchant_id"]!=mid
            or row["role"]!=claims["role"] or row["auth_version"]!=claims["auth_version"]):
        raise unauthenticated()
    return identity(row)


def authenticate_password(conn,email,password,dummy_hash):
    row=conn.execute(select(m.users).where(m.users.c.email==email)).mappings().one_or_none()
    encoded=row["password_hash"] if row else dummy_hash
    try:
        valid=PASSWORD.verify(password,encoded)
    except (ValueError,TypeError):
        valid=False
    if not valid or row is None or not row["active"]:
        raise unauthenticated()
    return identity(row)


def current_identity(request: Request,credentials: Annotated[HTTPAuthorizationCredentials | None,Depends(BEARER)]):
    if credentials is None or credentials.scheme.casefold()!="bearer":
        raise unauthenticated()
    with request.app.state.engine.connect() as conn:
        return authenticate_token(credentials.credentials,request.app.state.settings,conn)


def require_role(role):
    def dependency(user: Annotated[Identity,Depends(current_identity)]):
        if user.role!=role:
            raise ApiError(403,"FORBIDDEN","Access denied.")
        return user
    return dependency


def scoped_one(conn,table,key,user):
    """Shared scoped ID lookup; missing and out-of-scope are indistinguishable."""
    row=conn.execute(select(table).where(table.c.id==key,
        table.c.merchant_id==user.merchant_id)).mappings().one_or_none()
    if row is None:
        raise ApiError(404,"NOT_FOUND","Resource not found.")
    return row
