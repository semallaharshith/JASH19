"""BhashaGuard AI backend entry point.

Run: uvicorn main:app --reload --port 8000
"""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import db
from routes import benchmark, documents, samples, verification

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("bhashaguard")

app = FastAPI(title="BhashaGuard AI", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(verification.router)
app.include_router(benchmark.router)
app.include_router(documents.router)
app.include_router(samples.router)

db.init_db()


@app.get("/")
def root():
    return {"service": "BhashaGuard AI backend", "docs": "/docs",
            "health": "/api/health"}
