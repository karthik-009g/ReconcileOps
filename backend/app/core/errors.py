"""Stable public error envelope; no SQL, secrets, raw request data or stack traces."""
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.core.logging import bind_log_context, clear_log_context, get_logger

_LOG = get_logger("reconcileops.http")


class ApiError(Exception):
    def __init__(self,status,code,message,details=None):
        super().__init__(code)
        self.status=status
        self.code=code
        self.message=message
        self.details=details or {}


def failure(request,status,code,message,details=None):
    correlation=getattr(request.state,"correlation_id",str(uuid4()))
    headers={"X-Correlation-ID":correlation,"Cache-Control":"no-store"}
    if status==401:
        headers["WWW-Authenticate"]="Bearer"
    return JSONResponse({"error":{"code":code,"message":message,"details":details or {}},
                         "correlation_id":correlation},status_code=status,headers=headers)


def install_errors(app: FastAPI):
    @app.middleware("http")
    async def correlate(request,call_next):
        correlation_id=str(uuid4())
        request.state.correlation_id=correlation_id
        clear_log_context()
        bind_log_context(correlation_id=correlation_id,method=request.method,path=request.url.path)
        try:
            response=await call_next(request)
        except Exception as exc:
            _LOG.error("unhandled_request_error",status=500,error_code=type(exc).__name__)
            response=failure(request,500,"INTERNAL_ERROR","Request could not be completed.")
        finally:
            clear_log_context()
        response.headers["X-Correlation-ID"]=correlation_id
        return response

    @app.exception_handler(ApiError)
    async def api_error(request: Request,exc: ApiError):
        _LOG.warning("api_error",status=exc.status,error_code=exc.code)
        return failure(request,exc.status,exc.code,exc.message,exc.details)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request,exc: RequestValidationError):
        # Location only, never Pydantic input values or error strings.
        _LOG.warning("request_validation_error",status=422,error_code="VALIDATION_ERROR")
        return failure(request,422,"VALIDATION_ERROR","Invalid request.",
                       {"fields":[[str(part) for part in err["loc"]] for err in exc.errors()]})

    @app.exception_handler(SQLAlchemyError)
    async def database_unavailable(request: Request,exc: SQLAlchemyError):
        _LOG.error("database_unavailable",status=503,error_code="DATABASE_UNAVAILABLE")
        return failure(request,503,"DATABASE_UNAVAILABLE","Database unavailable.")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request,exc: HTTPException):
        codes={401:("UNAUTHENTICATED","Authentication required."),
               403:("FORBIDDEN","Access denied."),404:("NOT_FOUND","Resource not found."),
               405:("METHOD_NOT_ALLOWED","Method not allowed.")}
        code,message=codes.get(exc.status_code,("HTTP_ERROR","Request rejected."))
        _LOG.warning("http_error",status=exc.status_code,error_code=code)
        return failure(request,exc.status_code,code,message)
