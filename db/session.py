from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from core.config import DATABASE_URL
from core.db_models import Base
import os

# Create engine based on the URL type
if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        DATABASE_URL, 
        connect_args={"check_same_thread": False, "timeout": 30}
    )
else:
    # PostgreSQL or other production DBs
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

from sqlalchemy import text

def init_db():
    Base.metadata.create_all(bind=engine)
    
    # Manual migration for missing columns (idempotent)
    with engine.begin() as conn:
        try:
            # Check if column exists
            if DATABASE_URL.startswith("sqlite"):
                conn.execute(text("SELECT country FROM users LIMIT 1"))
            else:
                # PostgreSQL check
                conn.execute(text("SELECT country FROM users WHERE 1=0"))
        except Exception:
            try:
                conn.execute(text("ALTER TABLE users ADD COLUMN country TEXT"))
                print("✅ Added 'country' column to 'users' table")
            except Exception as e:
                # If it fails, maybe it already exists or other issue, just log it
                print(f"ℹ️ Migration note (country column): {e}")
