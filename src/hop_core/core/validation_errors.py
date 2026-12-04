"""Request validation errors that do not echo what was submitted.

FastAPI's default 422 response includes each failing item's ``input`` — for a
malformed body, the whole body. On the credentials and auth routes that is a
password or an API token, sent back in the response and into whatever logs
it. hop-core replaces the handler so a 422 says where and why, never what.
"""

from typing import Any, Dict, Iterable, List

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

#: The keys of a validation error that describe it without repeating it.
#: ``input`` is the submitted value; ``ctx`` can hold it too (a failed
#: constraint's offending value), and ``url`` is pydantic's documentation link.
SAFE_ERROR_KEYS = ("type", "loc", "msg")


def safe_validation_errors(errors: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Validation errors reduced to ``type``, ``loc`` and ``msg``."""
    return [{key: error[key] for key in SAFE_ERROR_KEYS if key in error} for error in errors]


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """A 422 shaped like FastAPI's, minus the submitted values."""
    return JSONResponse(
        status_code=422,
        content={"detail": jsonable_encoder(safe_validation_errors(exc.errors()))},
    )
