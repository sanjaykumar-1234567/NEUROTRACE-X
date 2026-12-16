import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"

DB_PATH = Path(os.getenv("NEUROTRACE_DB_PATH", str(BASE_DIR / "neurotrace.db")))
DATABASE_URL = os.getenv("NEUROTRACE_DATABASE_URL", f"sqlite:///{DB_PATH}")

SECRET_KEY = os.getenv("NEUROTRACE_SECRET_KEY", "neurotrace-dev-secret-change-in-production")
TOKEN_EXPIRE_MINUTES = int(os.getenv("NEUROTRACE_TOKEN_EXPIRE_MINUTES", "720"))

CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
