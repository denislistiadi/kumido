"""FastAPI application entrypoint for the Kumido API."""

from fastapi import FastAPI

app = FastAPI(title="Kumido API", version="0.1.0")


@app.get("/health")
async def health() -> dict[str, str]:
    """Return a minimal liveness payload for Docker and the reverse proxy."""
    return {"status": "ok"}
