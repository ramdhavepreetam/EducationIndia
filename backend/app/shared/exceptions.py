import logging
import re

from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse

from app.config import settings

logger = logging.getLogger(__name__)


# ── Base ──────────────────────────────────────────────────────────────────────

class ScholarPathException(HTTPException):
    """Base class for all ScholarPath HTTP exceptions."""
    pass


# ── 4xx Client errors ─────────────────────────────────────────────────────────

class BadRequest(ScholarPathException):
    def __init__(self, detail: str = "Bad request"):
        super().__init__(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


class Unauthorized(ScholarPathException):
    def __init__(self, detail: str = "Authentication required"):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )


class Forbidden(ScholarPathException):
    def __init__(self, detail: str = "Insufficient permissions"):
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


class NotFound(ScholarPathException):
    def __init__(self, detail: str = "Resource not found"):
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


class Conflict(ScholarPathException):
    def __init__(self, detail: str = "Resource already exists"):
        super().__init__(status_code=status.HTTP_409_CONFLICT, detail=detail)


class UnprocessableEntity(ScholarPathException):
    def __init__(self, detail: str = "Unprocessable entity"):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=detail
        )


# ── Exception handlers ────────────────────────────────────────────────────────
# Register these with app.add_exception_handler() in main.py

async def scholarpath_exception_handler(
    request: Request, exc: ScholarPathException
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail, "status_code": exc.status_code},
        headers=exc.headers or None,
    )


def _is_allowed_origin(origin: str) -> bool:
    if not origin:
        return False
    allowed = {settings.FRONTEND_URL.rstrip("/")}
    if settings.DEBUG:
        allowed.update({
            "http://localhost:5173",
            "http://localhost:5174",
            "http://localhost:3000",
        })
    if origin.rstrip("/") in allowed:
        return True
    root = (settings.TENANT_ROOT_DOMAIN or "").strip(".").lower()
    if root:
        pattern = r"^https://([a-z0-9-]+\.)?" + re.escape(root) + r"$"
        return bool(re.match(pattern, origin.lower()))
    return False


def _cors_headers(request: Request) -> dict:
    """
    Return CORS headers for unhandled 500 responses (which bypass CORSMiddleware).
    Reflects the request Origin only if it is explicitly allowed — never pairs
    Access-Control-Allow-Origin: * with Access-Control-Allow-Credentials: true.
    """
    origin = request.headers.get("origin", "")
    if _is_allowed_origin(origin):
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
        }
    return {}


async def generic_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "-")
    logger.exception(
        "Unhandled exception on %s %s [request_id=%s]",
        request.method,
        request.url.path,
        request_id,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": "Internal server error", "status_code": 500, "request_id": request_id},
        headers=_cors_headers(request),
    )
