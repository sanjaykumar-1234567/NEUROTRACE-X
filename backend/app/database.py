from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    """Yield a SQLAlchemy session for a single request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all database tables idempotently and apply additive columns safely."""
    from . import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(users)").fetchall()]
        if "cohort_type" not in cols:
            conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN cohort_type VARCHAR(32) NOT NULL DEFAULT 'real'"
            )
        ce_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(cognitive_evidence)").fetchall()]
        if "source_activity_key" not in ce_cols:
            conn.exec_driver_sql(
                "ALTER TABLE cognitive_evidence ADD COLUMN source_activity_key VARCHAR(128)"
            )
        for idx_sql in (
            "CREATE INDEX IF NOT EXISTS ix_qa_user_created ON question_attempts(user_id, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_ms_user_method_time ON mastery_snapshots(user_id, estimation_method, computed_at)",
            "CREATE INDEX IF NOT EXISTS ix_ce_user_type_time ON cognitive_evidence(user_id, evidence_type, created_at)",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_ce_user_source_key ON cognitive_evidence(user_id, source_activity_key) WHERE source_activity_key IS NOT NULL",
            "CREATE INDEX IF NOT EXISTS ix_ls_user_start ON learning_sessions(user_id, started_at)",
        ):
            conn.exec_driver_sql(idx_sql)
