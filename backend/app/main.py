"""ACII FastAPI entrypoint."""
from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.api.routes import router
from app.security.origin import check_request
from app.core.state import settings

logging.basicConfig(
    level=logging.INFO,
    format='{"t":"%(asctime)s","lvl":"%(levelname)s","msg":"%(message)s"}'
)

log = logging.getLogger("acii")

app = FastAPI(
    title="Autonomous Codebase & Incident Investigator",
    version="0.1.0",
    description="Single-user v1. Do not expose publicly: there is no authentication."
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"]
)

_hits: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """Rate limit write requests per client IP."""

    reason = check_request(
        request.method,
        request.headers.get("host"),
        request.headers.get("origin")
    )

    if reason:
        return JSONResponse(
            {"detail": reason},
            status_code=403
        )

    ip = request.client.host if request.client else "?"
    now = time.time()
    limit = 30

    q = _hits[ip]

    while q and now - q[0] > 60:
        q.popleft()

    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if len(q) >= limit:
            return JSONResponse(
                {"detail": "rate limit exceeded"},
                status_code=429
            )
        q.append(now)

    log.info("%s %s", request.method, request.url.path)

    return await call_next(request)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.error("unhandled %s: %s", type(exc).__name__, exc)

    return JSONResponse(
        {"detail": "internal server error"},
        status_code=500
    )


app.include_router(router)