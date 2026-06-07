import logging
from db.session import SessionLocal
from core.db_models import Message

logger = logging.getLogger(__name__)

class AnalyticsService:
    """
    Handles permanent storage of messages in PostgreSQL for long-term analytics.
    """
    def log_message(self, phone: str, role: str, content: str):
        """Save message permanently for analytics."""
        db = SessionLocal()
        try:
            new_msg = Message(phone=phone, role=role, content=content)
            db.add(new_msg)
            db.commit()
        except Exception as e:
            logger.error(f"PostgreSQL analytics log failed: {e}")
            db.rollback()
        finally:
            db.close()
