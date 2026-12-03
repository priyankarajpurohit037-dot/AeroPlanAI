"""
AeroPlan-Agent :: Database session management (SQLAlchemy + PostgreSQL)
Falls back to SQLite automatically if PostgreSQL is unreachable, so the
project runs out-of-the-box for demos without requiring a DB server.
"""
from contextlib import contextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from backend.core.config import get_settings

settings = get_settings()

try:
    if "postgresql" in settings.DATABASE_URL:
        engine = create_engine(
            settings.DATABASE_URL,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 2},
        )
    else:
        engine = create_engine(settings.DATABASE_URL)
    with engine.connect():
        pass
except Exception:
    # Demo-mode fallback: local SQLite file, zero external dependencies
    engine = create_engine("sqlite:///./aeroplan_demo.db", connect_args={"check_same_thread": False})

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def get_db_session():
    """Context manager for standalone/service database sessions."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _run_additive_column_migrations():
    """Safely adds new lifecycle/evidence columns to existing SQLite/Postgres tables."""
    from sqlalchemy import inspect, text

    migrations = {
        "emergencies": [
            ("response_status", "VARCHAR DEFAULT 'detected'"),
            ("evidence_path", "VARCHAR"),
            ("assigned_department", "VARCHAR"),
            ("assigned_team", "VARCHAR"),
            ("acknowledged_by", "VARCHAR"),
            ("acknowledged_at", "DATETIME"),
            ("escalated_at", "DATETIME"),
            ("escalation_level", "INTEGER DEFAULT 0"),
        ],
        "assistance_requests": [
            ("acknowledged_by", "VARCHAR"),
            ("acknowledged_at", "DATETIME"),
            ("evidence_path", "VARCHAR"),
            ("escalation_count", "INTEGER DEFAULT 0"),
            ("escalated_at", "DATETIME"),
        ],
    }

    try:
        insp = inspect(engine)
        with engine.begin() as conn:
            for table_name, cols in migrations.items():
                if not insp.has_table(table_name):
                    continue
                existing = {c["name"] for c in insp.get_columns(table_name)}
                for col_name, col_def in cols:
                    if col_name not in existing:
                        conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))
    except Exception:
        pass


def init_db():
    from backend.models import db_models  # noqa: F401  (ensures models are registered)
    Base.metadata.create_all(bind=engine)
    _run_additive_column_migrations()

