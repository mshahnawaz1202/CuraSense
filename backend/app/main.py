"""
CuraSense — FastAPI application entry point.

Research Prototype — not medical advice.
This is a clinical decision-support prototype for a Final Year Project (FAST-NUCES, 2026).
It does NOT administer treatment, interact with real patients, or replace physicians.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="CuraSense API",
    description="Research Prototype — not medical advice.",
    version="0.1.0",
)

# Allow the Vite dev server (localhost:5173) to call the API during development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    """Basic liveness probe — confirms the API is running."""
    return {"status": "ok", "project": "CuraSense", "phase": 0}
