"""
Kết nối database bằng SQLAlchemy.
Mặc định dùng SQLite cho local test/dev để app vẫn chạy khi MySQL chưa sẵn sàng.
Nếu muốn dùng MySQL thật, set USE_SQLITE=false và điền biến DB_* trong .env.
"""
import os
from urllib.parse import quote_plus
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from backend.app.core.config import APP_ENV, PROJECT_ROOT

USE_SQLITE = os.getenv("USE_SQLITE", "true").lower() in {"1", "true", "yes", "y"}
CONFIGURED_DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

if APP_ENV == "production" and not CONFIGURED_DATABASE_URL:
    raise RuntimeError(
        "Production requires DATABASE_URL. Refusing to use ephemeral SQLite because data would be lost after a restart."
    )

DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_NAME = os.getenv("DB_NAME", "scam_detector")
LOCAL_DATABASE_URL = f"sqlite:///{(PROJECT_ROOT / 'scam_detector.db').as_posix()}"


def configured_engine_options(database_url: str) -> dict:
    options = {"pool_pre_ping": True, "pool_recycle": 300}
    if database_url.startswith(("sqlite://", "sqlite+pysqlite://")):
        options["connect_args"] = {"check_same_thread": False}
    return options


if CONFIGURED_DATABASE_URL:
    DATABASE_URL = CONFIGURED_DATABASE_URL
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
    elif DATABASE_URL.startswith("postgresql://"):
        DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(DATABASE_URL, **configured_engine_options(DATABASE_URL))
elif USE_SQLITE:
    DATABASE_URL = LOCAL_DATABASE_URL
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        connect_args={"check_same_thread": False},
    )
else:
    DATABASE_URL = (
        f"mysql+pymysql://{quote_plus(DB_USER)}:{quote_plus(DB_PASSWORD)}@"
        f"{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    )
    try:
        engine = create_engine(
            DATABASE_URL,
            pool_pre_ping=True,
            pool_recycle=3600,
            connect_args={"connect_timeout": 2},
        )
        with engine.connect() as _conn:
            pass
    except Exception:
        if APP_ENV == "production":
            raise
        # Local development may fall back to SQLite when MySQL is unavailable.
        DATABASE_URL = LOCAL_DATABASE_URL
        engine = create_engine(
            DATABASE_URL,
            pool_pre_ping=True,
            connect_args={"check_same_thread": False},
        )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """Dependency dùng trong FastAPI để lấy session DB cho mỗi request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
