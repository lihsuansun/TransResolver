from fastapi import FastAPI
from app.core.config import settings
from app.api import health, resolve

app = FastAPI(title=settings.PROJECT_NAME)

app.include_router(health.router, tags=["Health"])
app.include_router(resolve.router, tags=["Resolve"])
