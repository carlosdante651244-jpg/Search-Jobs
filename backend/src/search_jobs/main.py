from http import HTTPStatus

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.search_jobs.infrastructure.config import settings
from src.search_jobs.presentation.api.v1.routers.health import router as health_router
from src.search_jobs.presentation.api.v1.routers.master_cv import router as master_cv_router
from src.search_jobs.presentation.api.v1.routers.sessions import router as sessions_router

app = FastAPI(
    title="Search-Jobs API",
    description="ATS Resume Tailoring Platform API",
    version="0.1.0"
)


def _problem_response(
    request: Request,
    status_code: int,
    detail: str,
    **extensions: object,
) -> JSONResponse:
    try:
        title = HTTPStatus(status_code).phrase
    except ValueError:
        title = "Request failed"
    return JSONResponse(
        status_code=status_code,
        media_type="application/problem+json",
        content=jsonable_encoder({
            "type": "about:blank",
            "title": title,
            "status": status_code,
            "detail": detail,
            "instance": request.url.path,
            **extensions,
        }),
    )


@app.exception_handler(HTTPException)
async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "The request could not be completed."
    extensions: dict[str, object] = (
        {"errors": exc.detail} if not isinstance(exc.detail, str) else {}
    )
    return _problem_response(request, exc.status_code, detail, **extensions)


@app.exception_handler(RequestValidationError)
async def handle_validation_exception(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return _problem_response(
        request,
        422,
        "The request did not satisfy validation requirements.",
        errors=jsonable_encoder(exc.errors()),
    )


# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(health_router, prefix="/api/v1")
app.include_router(master_cv_router, prefix="/api/v1")
app.include_router(sessions_router, prefix="/api/v1")

@app.get("/")
def root():
    return {
        "name": "Search-Jobs API",
        "version": "0.1.0",
        "docs_url": "/docs"
    }
