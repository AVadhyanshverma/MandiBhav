from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, validator
from openai.types.chat import ChatCompletionChunk


class ChatMessage(BaseModel):
    """Represents a chat message."""
    role: str = Field(..., pattern="^(system|user|assistant|tool)$")
    content: str = Field(..., min_length=1)


class ChatRequestParams(BaseModel):
    """Validated parameters for chat completion requests."""
    model: str = Field(...)
    messages: List[ChatMessage] = Field(..., min_length=1)
    temperature: float = Field(default=1.0, ge=0.0, le=2.0)
    top_p: float = Field(default=0.95, ge=0.0, le=1.0)
    max_tokens: int = Field(default=16384, ge=1, le=32768)
    thinking: bool = Field(default=False)
    stream: bool = Field(default=True)
    stop: Optional[List[str]] = None
    frequency_penalty: Optional[float] = Field(default=None, ge=-2.0, le=2.0)
    presence_penalty: Optional[float] = Field(default=None, ge=-2.0, le=2.0)

    @validator('model')
    def validate_model(cls, v):
        if not v or not isinstance(v, str):
            raise ValueError("Model name must be a non-empty string")
        return v


class NVIDIAClientError(Exception):
    """Custom exception for NVIDIA client errors."""
    def __init__(self, message: str, original_error: Optional[Exception] = None):
        self.original_error = original_error
        self.message = message
        super().__init__(message)


class NVIDIAChatResponse:
    """Structured response handler for streaming and non-streaming completions."""
    
    def __init__(self):
        self.content: str = ""
        self.finish_reason: Optional[str] = None
        self.usage: Optional[Dict[str, Any]] = None
        self.error: Optional[str] = None
    
    def add_chunk(self, chunk: ChatCompletionChunk) -> None:
        """Accumulate content from streaming chunks."""
        if chunk.choices and chunk.choices[0].delta.content:
            self.content += chunk.choices[0].delta.content
        if chunk.choices and chunk.choices[0].finish_reason:
            self.finish_reason = chunk.choices[0].finish_reason
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "content": self.content,
            "finish_reason": self.finish_reason,
            "usage": self.usage,
            "error": self.error
        }
