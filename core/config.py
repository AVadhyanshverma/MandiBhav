import os

# BASE_DIR is now one level up because this file is in core/
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MANDIBHAV_DB = os.path.join(BASE_DIR, "mandibhav.db")
# Fallback to user-provided PostgreSQL credentials if no env var is set
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:kali@localhost:5432/mandibhav_db")
LOGGERS_DB = os.path.join(BASE_DIR, "loggers.db")

DEBUG = True
HOST = "0.0.0.0"
PORT = 8000
BACKEND_URL = os.getenv("BACKEND_URL", f"http://localhost:{PORT}")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# Security: Force production to set ADMIN_API_KEY
ADMIN_API_KEY = os.environ.get("ADMIN_API_KEY")
if not ADMIN_API_KEY:
    if not DEBUG:
        raise RuntimeError("CRITICAL: ADMIN_API_KEY must be set in production environment (DEBUG=False)")
    ADMIN_API_KEY = "mandi_debug_key_123"
