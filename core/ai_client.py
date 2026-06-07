"""
NVIDIA API Client Wrapper
OpenAI-compatible client for NVIDIA NIM endpoints with robust error handling.
"""

import os
import httpx
from typing import Optional, Dict, Any, Union
from openai import OpenAI, AsyncOpenAI
from core.models._wrapper import NVIDIAChatResponse, NVIDIAClientError, ChatRequestParams
from dotenv import load_dotenv
import logging

load_dotenv()
logger = logging.getLogger(__name__)

class NVIDIAClient:
    """
    Reusable wrapper for NVIDIA NIM API using OpenAI-compatible client.
    Supports both synchronous and asynchronous operations.
    """
    
    DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
    DEFAULT_TIMEOUT = 120.0
    DEFAULT_MAX_RETRIES = 3
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
    ):
        self.api_key = api_key or os.getenv("NVIDIA_API_KEY")
        if not self.api_key:
            raise NVIDIAClientError("API key not provided. Set $NVIDIA_API_KEY.")
        
        self.base_url = base_url or self.DEFAULT_BASE_URL
        
        # Synchronous client
        self._sync_client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout),
            max_retries=max_retries,
        )
        
        # Asynchronous client
        self._async_client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout),
            max_retries=max_retries,
        )
        
    def _handle_api_error(self, error: Exception, context: str = "") -> None:
        msg = f"{type(error).__name__}{': ' + context if context else ''}: {str(error)}"
        logger.error(msg)
        raise NVIDIAClientError(msg, error) from error

    def _build_request_kwargs(self, params: ChatRequestParams) -> Dict[str, Any]:
        kwargs = {
            "model": params.model,
            "messages": [m.model_dump() for m in params.messages],
            "temperature": params.temperature,
            "top_p": params.top_p,
            "max_tokens": params.max_tokens,
            "stream": params.stream,
        }
        if params.stop: kwargs["stop"] = params.stop
        if params.frequency_penalty is not None: kwargs["frequency_penalty"] = params.frequency_penalty
        if params.presence_penalty is not None: kwargs["presence_penalty"] = params.presence_penalty
        return kwargs

    def chat_completions_create(self, params: Union[ChatRequestParams, Dict[str, Any]]) -> NVIDIAChatResponse:
        """Synchronous chat completion."""
        if isinstance(params, dict): params = ChatRequestParams(**params)
        try:
            response = self._sync_client.chat.completions.create(**self._build_request_kwargs(params))
            result = NVIDIAChatResponse()
            result.content = response.choices[0].message.content or ""
            result.finish_reason = response.choices[0].finish_reason
            return result
        except Exception as e:
            self._handle_api_error(e, "during sync chat completion")

    async def chat_completions_create_async(self, params: Union[ChatRequestParams, Dict[str, Any]]) -> NVIDIAChatResponse:
        """Asynchronous chat completion."""
        if isinstance(params, dict): params = ChatRequestParams(**params)
        try:
            response = await self._async_client.chat.completions.create(**self._build_request_kwargs(params))
            result = NVIDIAChatResponse()
            result.content = response.choices[0].message.content or ""
            result.finish_reason = response.choices[0].finish_reason
            return result
        except Exception as e:
            self._handle_api_error(e, "during async chat completion")

    def close(self) -> None:
        self._sync_client.close()
        
    async def aclose(self) -> None:
        await self._async_client.close()
