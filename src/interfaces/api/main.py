"""FastAPI application entrypoint for the Kumido API."""

from fastapi import FastAPI

from src.interfaces.api.auth import router as auth_router
from src.interfaces.api.cards import router as cards_router
from src.interfaces.api.deps import lifespan
from src.interfaces.api.errors import register_exception_handlers
from src.interfaces.api.projects import router as projects_router
from src.interfaces.api.runs import router as runs_router


def create_app() -> FastAPI:
    """Build the API application with lifespan resources and routers."""
    app = FastAPI(title="Kumido API", version="0.1.0", lifespan=lifespan)
    register_exception_handlers(app)
    app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
    app.include_router(projects_router)
    app.include_router(cards_router)
    app.include_router(runs_router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        """Return a minimal liveness payload for Docker and the reverse proxy."""
        return {"status": "ok"}

    return app


app = create_app()
