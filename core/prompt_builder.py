"""
Prompt Builder Module
Loads prompt engineering config from prompts.json and builds system prompts dynamically.
Supports hot-reload: re-reads the JSON on every call (file is small, ~2KB).
"""

import json
import os
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

# Path to the prompts config file (project root)
PROMPTS_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "prompts.json"
)

_PROMPTS_CACHE = None
_PROMPTS_MTIME = 0

def _load_prompts() -> Dict[str, Any]:
    """
    Load prompts.json from disk with hot-reload support using MTIME cache.
    """
    global _PROMPTS_CACHE, _PROMPTS_MTIME
    try:
        current_mtime = os.path.getmtime(PROMPTS_FILE)
        if _PROMPTS_CACHE is None or current_mtime > _PROMPTS_MTIME:
            with open(PROMPTS_FILE, "r", encoding="utf-8") as f:
                _PROMPTS_CACHE = json.load(f)
            _PROMPTS_MTIME = current_mtime
            logger.info("Loaded prompts.json (hot-reload)")
        return _PROMPTS_CACHE
    except FileNotFoundError:
        logger.error(f"prompts.json not found at {PROMPTS_FILE}")
        return {}
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in prompts.json: {e}")
        return _PROMPTS_CACHE or {}


def build_system_prompt(language: str, phone: str, country: str = "India", port: int = 8000) -> str:
    """
    Build the full system prompt string from prompts.json config.
    
    Args:
        language: User's preferred language (e.g., "Hindi", "English")
        phone: User's phone/WhatsApp ID
        country: User's country
        port: Backend server port for API route URLs
        
    Returns:
        Formatted system prompt string ready for the AI model.
    """
    config = _load_prompts()
    sp = config.get("system_prompt", {})
    
    # Core identity
    identity = sp.get("identity", "You are a helpful assistant.")
    purpose = sp.get("purpose", "")
    lang_instruction = sp.get("language_instruction", "").format(language=language)
    user_context = sp.get("user_context", "").format(phone=phone, country=country)
    base_url = sp.get("base_url", "http://localhost:8000").format(port=port)
    
    # Build API routes section
    routes = sp.get("api_routes", [])
    routes_text = ""
    if routes:
        routes_text = f"\n\nAvailable API routes (Base URL: {base_url}):\n"
        for route in routes:
            method = route.get("method", "GET")
            path = route.get("path", "")
            desc = route.get("description", "")
            routes_text += f"- {method} {path} ({desc})\n"
            if "body_schema" in route:
                routes_text += f"  Body: {json.dumps(route['body_schema'])}\n"
    
    # Build guidelines section
    guidelines = sp.get("guidelines", [])
    guidelines_text = ""
    if guidelines:
        guidelines_text = "\n\nGuidelines:\n"
        for i, guideline in enumerate(guidelines, 1):
            guidelines_text += f"{i}. {guideline}\n"
    
    # Assemble final prompt
    prompt = f"""{identity}
{purpose}
{lang_instruction}
{user_context}
{routes_text}
{guidelines_text}"""
    
    return prompt.strip()


def get_model_config() -> Dict[str, Any]:
    """
    Get the model configuration from prompts.json.
    
    Returns:
        Dict with model params (model, temperature, max_tokens, etc.)
        Falls back to sensible defaults if prompts.json is missing/broken.
    """
    config = _load_prompts()
    defaults = {
        "model": "meta/llama-3.1-8b-instruct", # Safer generic default
        "temperature": 0.7,
        "max_tokens": 2048,
        "top_p": 0.9,
        "thinking": False,
        "stream": False,
    }
    
    model_config = config.get("model_config", {})
    
    # Merge: config values override defaults
    result = {**defaults, **model_config}
    return result
