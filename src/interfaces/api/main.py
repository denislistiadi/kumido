"""FastAPI application entrypoint for the Kumido API."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from src.config import Settings, get_settings
from src.interfaces.api.auth import router as auth_router
from src.interfaces.api.cards import router as cards_router
from src.interfaces.api.deps import lifespan
from src.interfaces.api.errors import register_exception_handlers
from src.interfaces.api.plans import router as plans_router
from src.interfaces.api.projects import router as projects_router
from src.interfaces.api.runs import router as runs_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API application with lifespan resources, middleware, and routers."""
    resolved_settings = settings or get_settings()
    app = FastAPI(title="Kumido API", version="0.1.0", lifespan=lifespan)
    if resolved_settings.trusted_hosts:
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=resolved_settings.trusted_hosts,
        )
    if resolved_settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=resolved_settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["*"],
        )
    register_exception_handlers(app)
    app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
    app.include_router(projects_router)
    app.include_router(cards_router)
    app.include_router(runs_router)
    app.include_router(plans_router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        """Return a minimal liveness payload for Docker and the reverse proxy."""
        return {"status": "ok"}

    return app


app = create_app()
