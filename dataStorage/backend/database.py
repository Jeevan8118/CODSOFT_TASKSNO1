import logging
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base
from backend.config import settings

logger = logging.getLogger("datastorage.database")
logging.basicConfig(level=logging.INFO)

Base = declarative_base()

def init_db_engine():
    """
    Attempts to connect to MySQL database.
    If MySQL connection fails or server is unreachable, falls back to SQLite smoothly.
    """
    mysql_url = settings.DATABASE_URL
    try:
        engine = create_engine(
            mysql_url,
            pool_pre_ping=True,
            pool_recycle=3600,
            connect_args={"connect_timeout": 5}
        )
        # Test connection
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info(f"Successfully connected to MySQL database: {mysql_url.split('@')[-1]}")
        return engine, "mysql"
    except Exception as e:
        logger.warning(f"Failed to connect to MySQL database ({e}). Falling back to SQLite database.")
        sqlite_url = settings.SQLITE_FALLBACK_URL
        engine = create_engine(
            sqlite_url,
            connect_args={"check_same_thread": False}
        )
        return engine, "sqlite"

engine, DB_TYPE = init_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    """Dependency for obtaining database session in FastAPI routes."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
