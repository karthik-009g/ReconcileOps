"""T04 application shell: liveness is distinct from database readiness."""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from secrets import token_hex

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.auth import router as auth_router
from app.api.v1.financial import router as financial_router
from app.api.v1.investigations import router as investigations_router
from app.api.v1.resolution import router as resolution_router
from app.core.config import Settings
from app.core.errors import install_errors
from app.core.logging import configure_logging, get_logger
from app.core.request_limits import BoundedBodyMiddleware
from app.core.security import PASSWORD
from app.db.session import build_engine, build_session_factory


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configure_logging()
        actual_settings = settings or Settings()
        actual_settings.validate_startup(require_provider_key=False)
        engine = build_engine(actual_settings)
        get_logger("reconcileops.api").info(
            "api_started",
            app_env=actual_settings.app_env,
            live_enabled=actual_settings.live_enabled,
            llm_mode=actual_settings.llm_mode,
        )
        application.state.settings = actual_settings
        application.state.dummy_password_hash = PASSWORD.hash(token_hex(32))
        application.state.engine = engine
        application.state.session_factory = build_session_factory(engine)
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(title="ReconcileOps", version="0.1.0", lifespan=lifespan)
    install_errors(application)
    application.add_middleware(BoundedBodyMiddleware)
    application.include_router(auth_router,prefix="/api/v1")
    application.include_router(financial_router,prefix="/api/v1")
    application.include_router(resolution_router,prefix="/api/v1")
    application.include_router(investigations_router,prefix="/api/v1")

    @application.get("/health/live")
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/health/ready")
    def ready(request: Request) -> JSONResponse:
        try:
            with request.app.state.engine.connect() as connection:
                if connection.execute(text("SELECT 1")).scalar_one() != 1:
                    return JSONResponse({"status": "unavailable"}, status_code=503)
        except SQLAlchemyError:
            # Do not return or log credentials or driver exception strings.
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return JSONResponse({"status": "ok"})

    return application


app = create_app()
