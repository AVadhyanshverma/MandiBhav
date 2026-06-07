import json
import redis
import logging
from typing import List, Optional
from core.config import REDIS_URL
from core.models._wrapper import ChatMessage

logger = logging.getLogger(__name__)

class ChatMemoryService:
    """
    Handles fast, volatile conversation memory in Redis.
    Messages expire after 24 hours to keep building prompts efficient.
    """
    def __init__(self, ttl: int = 86400):
        self.redis = redis.from_url(REDIS_URL, decode_responses=True)
        self.ttl = ttl

    def get_history(self, phone: str, limit: int = 10) -> List[ChatMessage]:
        """Fetch last N messages for a user."""
        key = f"chat_history:{phone}"
        try:
            raw_msgs = self.redis.lrange(key, 0, limit - 1)
            # Redis stores them newest first if we use LPUSH, 
            # but for AI prompt we want chronological order.
            history = []
            for m in reversed(raw_msgs):
                data = json.loads(m)
                history.append(ChatMessage(role=data["role"], content=data["content"]))
            return history
        except Exception as e:
            logger.error(f"Redis history fetch failed for {phone}: {e}")
            return []

    def add_message(self, phone: str, role: str, content: str):
        """Add a message to volatile memory."""
        key = f"chat_history:{phone}"
        msg_data = json.dumps({"role": role, "content": content})
        try:
            pipe = self.redis.pipeline()
            pipe.lpush(key, msg_data)
            pipe.ltrim(key, 0, 20) # Keep last 20 messages max
            pipe.expire(key, self.ttl)
            pipe.execute()
        except Exception as e:
            logger.error(f"Redis history save failed for {phone}: {e}")
