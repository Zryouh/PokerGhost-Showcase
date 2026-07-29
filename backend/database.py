from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool
from config import settings

# --- CONFIGURATION DYNAMIQUE ---
# Dev: SQLite local | Prod: PostgreSQL Supabase
SQLALCHEMY_DATABASE_URL = settings.database_url

# SQLite nécessite check_same_thread=False, PostgreSQL non
if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        connect_args={"check_same_thread": False}
    )
else:
    # PostgreSQL (Supabase) via PgBouncer Transaction Mode (port 6543)
    # 🔥 CRITICAL: NullPool requis pour PgBouncer Transaction Mode
    # PgBouncer recycle les connexions entre transactions → pas de pooling côté client
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        poolclass=NullPool,   # ✅ Laisser PgBouncer gérer le pooling
        connect_args={
            "options": "-c statement_timeout=60000 -c idle_in_transaction_session_timeout=60000"
        }
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """Générateur de session DB pour FastAPI Depends()"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()