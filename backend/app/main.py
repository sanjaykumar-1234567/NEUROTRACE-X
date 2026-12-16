import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import CORS_ORIGINS
from .database import SessionLocal, init_db
from .routers import adaptive, analytics, auth, cognitive, curriculum, datasets, health, ml, practice, reports, research, studios
from .seed import seed_database
from .services.ml_bkt import backfill_missing_bkt_states

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("neurotrace")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Initializing NEUROTRACE SQLite database...")
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
        recomputed = backfill_missing_bkt_states(db)
        logger.info("Database schema and baseline curriculum seeded (BKT backfilled=%s).", recomputed)
    finally:
        db.close()
    yield


app = FastAPI(
    title="NEUROTRACE API",
    description="Cognitive Learning Pattern & Knowledge Intelligence Platform",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(curriculum.router)
app.include_router(practice.router)
app.include_router(analytics.router)
app.include_router(datasets.router)
app.include_router(ml.router)
app.include_router(adaptive.router)
app.include_router(reports.router)
app.include_router(cognitive.router)
app.include_router(studios.router)
app.include_router(research.router)
