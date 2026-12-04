"""FastAPI application entrypoint for the Service Parts Shortage Resolver Agent."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.database import SessionLocal, init_db
from backend.routes import agent, analytics, approvals, inventory, orders
from data.seed_data import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema and load synthetic data only if database is empty."""
    init_db()
    db = SessionLocal()
    try:
        seed_database(db, force=False)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Service Parts Shortage Resolver Agent API",
    description=(
        "Tek-Qubit: Women of Impact 2026 | Team CodeCatalysts — "
        "Automated dealership spare-parts shortage detection, deterministic compatibility gating, "
        "weighted sourcing optimization, and human-in-the-loop approval."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(orders.router)
app.include_router(inventory.router)
app.include_router(agent.router)
app.include_router(approvals.router)
app.include_router(analytics.router)


@app.get("/health")
def health_check():
    """Lightweight health check endpoint."""
    return {"status": "ok", "service": "Service Parts Shortage Resolver Agent"}
