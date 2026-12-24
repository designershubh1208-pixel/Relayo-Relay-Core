from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.config import get_settings
from backend.app.logging_utils import configure_logging, log_event
from backend.internal.api_routes import router
from backend.internal.db import init_db_pool, run_migrations
from backend.internal.queue import RedisQueue
from backend.internal.repository import JobRepository


def create_app() -> FastAPI:
    settings = get_settings()
    logger = configure_logging("api")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.validate_security_settings()
        pool = await init_db_pool(settings.database_url)
        applied = await run_migrations(pool)
        if applied:
            log_event(logger, logging.INFO, f"Applied migrations: {applied}")
        redis_queue = RedisQueue.from_url(settings.redis_url)
        repo = JobRepository(pool=pool, redis_queue=redis_queue)

        app.state.pool = pool
        app.state.redis = redis_queue
        app.state.repo = repo
        app.state.logger = logger
        log_event(logger, logging.INFO, "API server initialized")
        try:
            yield
        finally:
            await redis_queue.close()
            await pool.close()
            log_event(logger, logging.INFO, "API server shut down cleanly")

    app = FastAPI(
        title="Distributed Task Scheduler & Worker Engine",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict) and "code" in exc.detail:
            error_body = {
                "error": {
                    "code": exc.detail.get("code", "HTTP_ERROR"),
                    "message": exc.detail.get("message", "Request error"),
                    "field": exc.detail.get("field"),
                }
            }
        else:
            error_body = {
                "error": {
                    "code": "HTTP_ERROR",
                    "message": str(exc.detail),
                    "field": None,
                }
            }
        return JSONResponse(status_code=exc.status_code, content=error_body)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        first = errors[0] if errors else {}
        loc = [str(part) for part in first.get("loc", []) if part != "body"]
        field_name = ".".join(loc) if loc else None
        msg = first.get("msg", "Invalid request payload")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": msg,
                    "field": field_name,
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        log_event(logger, logging.ERROR, f"Unhandled API error: {exc}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An unexpected internal error occurred",
                    "field": None,
                }
            },
        )

    app.include_router(router)
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run(
        "backend.app.main_api:app",
        host=cfg.api_host,
        port=cfg.api_port,
        log_level="warning",
    )
