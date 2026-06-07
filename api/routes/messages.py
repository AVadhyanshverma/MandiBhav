"""
Message Processing Route
Handles incoming WhatsApp messages using non-blocking async architecture and hybrid storage.
"""

import json
import re
import os
import logging
import random
import httpx
import asyncio
from fastapi import APIRouter, Request
from pydantic import BaseModel
from typing import Optional, Dict, Any, Tuple

from core.config import MANDIBHAV_DB, PORT, ADMIN_API_KEY, BACKEND_URL
from api.utils import make_response
from core.ai_client import NVIDIAClient
from core.models._wrapper import ChatMessage, ChatRequestParams
from core.prompt_builder import build_system_prompt, get_model_config
from api.rate_limiter import RateLimiter
from services.message_service import MessageService

logger = logging.getLogger(__name__)
router = APIRouter()

msg_limiter = RateLimiter(requests_limit=20, window_seconds=60)
message_service = MessageService()

class MessageProcessRequest(BaseModel):
    phone: str
    text: str

TEMPLATES_CACHE = None
TEMPLATES_MTIME = 0

def _load_templates() -> Dict[str, str]:
    global TEMPLATES_CACHE, TEMPLATES_MTIME
    try:
        mtime = os.path.getmtime("templates.json")
        if TEMPLATES_CACHE is None or mtime > TEMPLATES_MTIME:
            with open("templates.json", "r", encoding="utf-8") as f:
                TEMPLATES_CACHE = json.load(f)
            TEMPLATES_MTIME = mtime
    except Exception as e:
        logger.error(f"Failed to load templates.json: {e}")
        if TEMPLATES_CACHE is None:
            TEMPLATES_CACHE = {
                "welcome": "Welcome to MandiBhav!",
                "language_selection": "Please select your language:\n1. Hindi\n2. English",
            }
    return TEMPLATES_CACHE

FRIENDLY_FALLBACKS = {
    "Hindi": ["🌾 Abhi humari mandi se taza bhav aa rahe hain... Thoda intezaar karein!"],
    "English": ["🌾 We're fetching the latest mandi prices for you... Please try again in a moment!"],
    "Bengali": ["🌾 অনুগ্রহ করে অপেক্ষা করুন, আমি তথ্য সংগ্রহ করছি..."],
    "Telugu": ["🌾 దయచేసి వేచి ఉండండి, నేను సమాచారాన్ని పొందుతున్నాను..."],
    "Marathi": ["🌾 कृपया प्रतीक्षा करा, मी माहिती मिळवत आहे..."],
    "Tamil": ["🌾 தயவுசெய்து காத்திருக்கவும், நான் தகவலைப் பெறுகிறேன்..."],
    "Gujarati": ["🌾 કૃપા કરીને રાહ જુઓ, હું માહિતી લાવી રહ્યો છું..."],
    "Kannada": ["🌾 దయవిట్టు నిరీక్షిసి, నాను మాహితియన్ను పడెయుత్తిద్దేనె..."],
    "Malayalam": ["🌾 ദയവായി కాത്തിരിക്കുക, ഞാൻ വിവരങ്ങൾ ശേഖരിക്കുന്നു..."],
    "Punjabi": ["🌾 ਕਿਰਪਾ ਕਰਕੇ ਉਡੀਕ ਕਰੋ, ਮੈਂ ਜਾਣਕਾਰੀ ਪ੍ਰਾਪਤ ਕਰ ਰਿਹਾ ਹਾਂ..."]
}

def _get_friendly_fallback(language: str) -> str:
    messages = FRIENDLY_FALLBACKS.get(language, FRIENDLY_FALLBACKS.get("English", ["🌾 Please wait..."]))
    return random.choice(messages)

LANGUAGES = {
    "1": "Hindi", "2": "English", "3": "Bengali", "4": "Telugu", "5": "Marathi",
    "6": "Tamil", "7": "Gujarati", "8": "Kannada", "9": "Malayalam", "10": "Punjabi",
    "hindi": "Hindi", "english": "English", "bengali": "Bengali", "telugu": "Telugu",
    "marathi": "Marathi", "tamil": "Tamil", "gujarati": "Gujarati", "kannada": "Kannada",
    "malayalam": "Malayalam", "punjabi": "Punjabi"
}

from db.session import SessionLocal
from core.db_models import User

from sqlalchemy import text

def _handle_user_state(phone: str, text_msg: str, templates: dict) -> Tuple[Optional[str], Optional[str], Optional[Dict]]:
    """Synchronous DB logic for user registration and state management."""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.phone == phone).first()
        
        if not user:
            new_user = User(phone=phone, language=None, country=None)
            db.add(new_user)
            db.commit()
            return None, None, {"reply": templates.get("language_selection", "Please select your language:\n1. Hindi\n2. English\n3. Bengali\n4. Telugu\n5. Marathi\n6. Tamil\n7. Gujarati\n8. Kannada\n9. Malayalam\n10. Punjabi")}

        if user.language is None:
            clean_text = re.sub(r'[^\w\s]', '', text_msg.lower()).strip()
            selected_lang = LANGUAGES.get(clean_text)
            if selected_lang:
                user.language = selected_lang
                db.commit()
                return None, None, {"reply": templates.get("country_selection", "Please reply with your country name:")}
            return None, None, {"reply": templates.get("language_selection", "Please select your language")}
            
        if user.country is None:
            if len(text_msg) > 25 or len(text_msg) < 2:
                user.country = "India"
            else:
                user.country = text_msg.strip().title()
            db.commit()
            return user.language, user.country, {"reply": templates.get("welcome", "Welcome!")}
            
        return user.language, user.country, None
    finally:
        db.close()

ALLOWED_TOOL_ROUTES = [
    r"^/api/commodities.*$",
    r"^/api/markets.*$",
    r"^/api/rates.*$",
    r"^/api/trends.*$",
    r"^/api/scrape.*$",
    r"^/api/users.*$"
]

async def _execute_ai_tools(reply: str) -> Optional[Dict[str, Any]]:
    """Parses tool calls from the AI response and executes them securely."""
    call_matches = list(re.finditer(r'\(call\s+(?:(GET|POST)\s+)?([^\s\)]+)(?:\s+(\{.*?\}))?\)', reply, re.IGNORECASE | re.DOTALL))
    if not call_matches:
        return None
        
    all_api_results = {}
    async with httpx.AsyncClient(timeout=30.0) as http_client:
        for match in call_matches:
            method = (match.group(1) or "GET").upper()
            route_url = match.group(2).strip()
            json_body = match.group(3)
            
            is_allowed = any(re.match(pattern, route_url) for pattern in ALLOWED_TOOL_ROUTES)
            if not is_allowed or ".." in route_url:
                logger.warning(f"Blocked malicious tool call attempt: {method} {route_url}")
                continue
                
            full_url = f"{BACKEND_URL.rstrip('/')}/{route_url.lstrip('/')}"
            headers = {"X-API-Key": ADMIN_API_KEY} if "/scrape" in route_url else {}
            
            try:
                if method == "POST":
                    data = json.loads(json_body) if json_body else {}
                    res = await http_client.post(full_url, json=data, headers=headers)
                else:
                    res = await http_client.get(full_url, headers=headers)
                    
                api_data = res.json() if res.is_success else {"ok": False, "status": res.status_code}
            except Exception as e:
                logger.warning(f"Tool call failed ({route_url}): {e}")
                api_data = {"ok": False, "error": "Service unreachable"}
                
            all_api_results[route_url] = api_data
            
    return all_api_results

@router.post("/process")
async def process_message(request: MessageProcessRequest, request_obj: Request):
    await msg_limiter.check(request_obj)
    phone = request.phone
    text_msg = request.text.strip()
    templates = await asyncio.to_thread(_load_templates)
    
    language, country, early_response = await asyncio.to_thread(_handle_user_state, phone, text_msg, templates)
    
    if early_response:
        return make_response(data=early_response)
        
    # HYBRID STORAGE: Fast Redis fetch for history
    history = await message_service.get_context(phone)
    
    # HYBRID STORAGE: Persist current message to both layers
    await message_service.persist_interaction(phone, "user", text_msg)
    
    try:
        client = NVIDIAClient()
        system_prompt = await asyncio.to_thread(build_system_prompt, language=language, phone=phone, country=country, port=PORT)
        model_config = await asyncio.to_thread(get_model_config)
        
        messages = [ChatMessage(role="system", content=system_prompt)]
        if history:
            messages.extend(history)
        messages.append(ChatMessage(role="user", content=text_msg))
        
        params = ChatRequestParams(
            model=model_config.get("model"),
            messages=messages,
            temperature=model_config.get("temperature", 0.7),
            max_tokens=model_config.get("max_tokens", 2048),
            stream=False,
        )
        
        max_iterations = 5
        for _ in range(max_iterations):
            response = await client.chat_completions_create_async(params)
            reply = response.content
            tool_results = await _execute_ai_tools(reply)
            
            if not tool_results:
                break 
                
            messages.append(ChatMessage(role="assistant", content=reply))
            messages.append(ChatMessage(role="system", content=f"API Results: {json.dumps(tool_results)}"))
            params.messages = messages
            
        await client.aclose()
        
        # Sanitize output
        reply = re.sub(r'\(call.*?\)', '', reply, flags=re.IGNORECASE | re.DOTALL).strip()
        
        # HYBRID STORAGE: Persist assistant reply to both layers
        await message_service.persist_interaction(phone, "assistant", reply)
        
        return make_response(data={"reply": reply})
        
    except Exception as e:
        logger.error(f"AI processing error for {phone}: {e}", exc_info=True)
        return make_response(data={"reply": _get_friendly_fallback(language)})
