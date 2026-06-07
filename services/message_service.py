import logging
import asyncio
from typing import Optional, Dict, List, Tuple
from core.models._wrapper import ChatMessage
from services.storage.chat_memory import ChatMemoryService
from services.storage.analytics import AnalyticsService

logger = logging.getLogger(__name__)

class MessageService:
    """
    Orchestrator for message processing, combining hybrid storage.
    """
    def __init__(self):
        self.memory = ChatMemoryService()
        self.analytics = AnalyticsService()

    async def get_context(self, phone: str) -> List[ChatMessage]:
        """Get fast context from Redis."""
        return await asyncio.to_thread(self.memory.get_history, phone)

    async def persist_interaction(self, phone: str, role: str, content: str):
        """
        Save to both Redis (volatile memory) and PostgreSQL (persistent analytics).
        Run PostgreSQL save in background thread to avoid blocking.
        """
        # Save to fast Redis immediately (blocking here is cheap)
        await asyncio.to_thread(self.memory.add_message, phone, role, content)
        
        # Save to PostgreSQL for permanent records (async/background)
        # Using to_thread for SQLAlchemy sync calls
        asyncio.create_task(asyncio.to_thread(self.analytics.log_message, phone, role, content))
