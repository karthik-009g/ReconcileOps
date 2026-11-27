"""Authentication only; no business writes or browser token persistence."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.core.security import (
    Identity,
    authenticate_password,
    current_identity,
    issue_token,
    signing_key,
)

router=APIRouter(prefix="/auth",tags=["auth"])


class LoginRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True,hide_input_in_errors=True)
    email: str=Field(min_length=3,max_length=254)
    password: SecretStr=Field(min_length=1,max_length=256)


class UserResponse(BaseModel):
    model_config=ConfigDict(extra="forbid")
    user_id: UUID
    merchant_id: UUID
    email: str
    role: Literal["ANALYST","REVIEWER"]


class LoginResponse(BaseModel):
    model_config=ConfigDict(extra="forbid")
    access_token: str
    token_type: Literal["bearer"]="bearer"
    expires_in: int


@router.post("/login",response_model=LoginResponse)
def login(body: LoginRequest,request: Request,response: Response):
    settings=request.app.state.settings
    signing_key(settings)
    with request.app.state.engine.connect() as conn:
        user=authenticate_password(conn,body.email.strip().casefold(),
                                   body.password.get_secret_value(),request.app.state.dummy_password_hash)
    response.headers["Cache-Control"]="no-store"
    return LoginResponse(access_token=issue_token(user,settings),expires_in=settings.access_token_ttl_seconds)


@router.get("/me",response_model=UserResponse)
def me(user: Annotated[Identity,Depends(current_identity)],response: Response):
    response.headers["Cache-Control"]="no-store"
    return UserResponse(user_id=user.user_id,merchant_id=user.merchant_id,email=user.email,role=user.role)
