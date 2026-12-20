"""FastAPI application entrypoint for the Kumido API."""

from fastapi import FastAPI

from src.interfaces.api.auth import router as auth_router

app = FastAPI(title="Kumido API", version="0.1.0")
app.include_router(auth_router, prefix="/api/auth", tags=["auth"])


@app.get("/health")
async def health() -> dict[str, str]:
    """Return a minimal liveness payload for Docker and the reverse proxy."""
    return {"status": "ok"}
