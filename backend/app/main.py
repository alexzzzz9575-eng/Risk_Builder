"""FastAPI risk matrix service."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import reset_store, router
from app.assessments import router as assessments_router
from app.db import init_db
from app.matrices import router as matrices_router
from app.risk_records import router as risk_records_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Risk Matrix", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
app.include_router(assessments_router)
app.include_router(matrices_router)
app.include_router(risk_records_router)

__all__ = ["app", "reset_store"]
