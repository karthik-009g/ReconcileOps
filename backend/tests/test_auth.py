"""Real PG identity, signed claims, revocation and common error contract."""
from datetime import UTC, datetime
from secrets import token_hex
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import PASSWORD, authenticate_token, require_role, scoped_one
from app.db import models as m
from app.db.session import build_engine
from app.main import create_app

PASSWORD_TEXT="temporary-ci-only-password"


@pytest.fixture
def world():
    settings=Settings(jwt_secret=token_hex(32))
    assert settings.app_env=="test"
    engine=build_engine(settings)
    with engine.begin() as conn:
        mids=[]
        users=[]
        for role in ("ANALYST","REVIEWER"):
            mid=conn.execute(m.merchants.insert().values(code=f"A-{uuid4().hex}").returning(m.merchants.c.id)).scalar_one()
            email=f"{uuid4()}@test.invalid"
            uid=conn.execute(m.users.insert().values(merchant_id=mid,email=email,role=role,
                password_hash=PASSWORD.hash(PASSWORD_TEXT)).returning(m.users.c.id)).scalar_one()
            mids.append(mid)
            users.append((uid,email))
    try:
        with TestClient(create_app(settings)) as client:
            yield client,engine,settings,mids,users
    finally:
        engine.dispose()


def login(world,index=0):
    response=world[0].post("/api/v1/auth/login",json={"email":world[4][index][1],"password":PASSWORD_TEXT})
    assert response.status_code==200,response.text
    assert response.headers["Cache-Control"]=="no-store"
    return response.json()["access_token"]


def me(world,token):
    return world[0].get("/api/v1/auth/me",headers={"Authorization":"Bearer "+token})


def test_login_and_current_identity(world):
    token=login(world)
    result=me(world,token)
    assert result.status_code==200
    assert result.json()=={"user_id":str(world[4][0][0]),"email":world[4][0][1],
                           "merchant_id":str(world[3][0]),"role":"ANALYST"}
    assert result.headers["X-Correlation-ID"]
    assert "password" not in result.text
    assert me(world,login(world,1)).json()["role"]=="REVIEWER"


@pytest.mark.parametrize("kind",["wrong_password","unknown_user","missing_token","forged","expired","wrong_audience","wrong_merchant"])
def test_unauthenticated_controls(world,kind):
    if kind=="wrong_password" or kind=="unknown_user":
        email=world[4][0][1] if kind=="wrong_password" else "absent@test.invalid"
        result=world[0].post("/api/v1/auth/login",json={"email":email,"password":"invalid"})
    elif kind=="missing_token":
        result=world[0].get("/api/v1/auth/me")
    else:
        token=login(world)
        key=world[2].jwt_secret.get_secret_value()
        claims=jwt.decode(token,key,algorithms=["HS256"],audience=world[2].jwt_audience)
        if kind=="forged":
            key=token_hex(32)
        elif kind=="expired":
            now=int(datetime.now(UTC).timestamp())-1000
            claims.update(iat=now,nbf=now,exp=now+60)
        elif kind=="wrong_audience":
            claims["aud"]="other"
        else:
            claims["merchant_id"]=str(world[3][1])
        result=me(world,jwt.encode(claims,key,algorithm="HS256"))
    assert result.status_code==401 and result.json()["error"]["code"]=="UNAUTHENTICATED"
    assert result.headers["WWW-Authenticate"]=="Bearer"
    assert result.headers["X-Correlation-ID"]==result.json()["correlation_id"]


@pytest.mark.parametrize("changes",[{"active":False},{"auth_version":2},{"role":"REVIEWER"}])
def test_revoked_version_active_or_changed_role(world,changes):
    token=login(world)
    with world[1].begin() as conn:
        conn.execute(m.users.update().where(m.users.c.id==world[4][0][0]).values(**changes))
    assert me(world,token).status_code==401


def test_scoped_lookup_and_role_never_writes_business_data(world):
    token=login(world,1)
    with world[1].connect() as conn:
        user=authenticate_token(token,world[2],conn)
        assert scoped_one(conn,m.users,world[4][1][0],user)["role"]=="REVIEWER"
        with pytest.raises(ApiError) as e:
            scoped_one(conn,m.users,world[4][0][0],user)
        assert e.value.status==404
        with pytest.raises(ApiError) as e:
            require_role("ANALYST")(user)
        assert e.value.status==403
        assert conn.execute(select(func.count()).select_from(m.import_batches).where(
            m.import_batches.c.merchant_id.in_(world[3]))).scalar_one()==0


def test_validation_does_not_echo_password(world):
    raw="do-not-echo-secret"
    response=world[0].post("/api/v1/auth/login",json={"email":"x","password":raw,"merchant_id":"fake"})
    assert response.status_code==422 and response.json()["error"]["code"]=="VALIDATION_ERROR"
    assert raw not in response.text
    assert "merchant_id" in response.text
