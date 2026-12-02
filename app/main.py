from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api import health, resolve

app = FastAPI(title=settings.PROJECT_NAME)

# The static frontend lives on a different origin (Cloudflare Pages), so the
# browser needs CORS headers to call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(health.router, tags=["Health"])
app.include_router(resolve.router, tags=["Resolve"])
