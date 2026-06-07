from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import subprocess
import os
import signal
import time

from core.config import DEBUG, HOST, PORT
from db.session import init_db
from api.middleware import log_requests
from api.rate_limiter import RateLimiter
from fastapi import Request

from api.routes import health, rates, meta, logs, scrape, commodities, users, messages, webchat, search, sources, admin

global_limiter = RateLimiter(requests_limit=100, window_seconds=60)

from contextlib import asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup logic
    init_db()
    yield
    # Shutdown logic
    pass

app = FastAPI(title="MandiBhav API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Custom HTTP middleware for request logging
app.middleware("http")(log_requests)

@app.middleware("http")
async def global_rate_limit_middleware(request: Request, call_next):
    if request.url.path.startswith("/api"):
        try:
            await global_limiter.check(request)
        except Exception as e:
            if hasattr(e, "status_code") and e.status_code == 429:
                from api.utils import make_response
                from fastapi.responses import JSONResponse
                return JSONResponse(status_code=429, content={"ok": False, "error": "Too many requests. Please try again later."})
            raise e
    return await call_next(request)

# Include Routers
app.include_router(health.router)
app.include_router(rates.router, prefix="/api")
app.include_router(meta.router, prefix="/api")
app.include_router(logs.router, prefix="/api")
app.include_router(scrape.router, prefix="/api")
app.include_router(commodities.router, prefix="/api/commodities")
app.include_router(users.router, prefix="/api/users")
app.include_router(messages.router, prefix="/api/messages")
app.include_router(webchat.router, prefix="/chat")
app.include_router(search.router, prefix="/api")
app.include_router(sources.router, prefix="/api/sources")
app.include_router(admin.router, prefix="/api/admin")

if __name__ == "__main__":
    uvicorn.run("main:app", host=HOST, port=PORT, reload=DEBUG)

