import asyncio
import time
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Optional
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)

def generate_system_prompt(query: str = "", context: Dict[str, Any] = None) -> str:
    """Generate the system prompt with context."""
    base_prompt = """You are Zara, a friendly and knowledgeable AI assistant for SMS users across Africa. You have access to the latest AI models from OpenAI, Anthropic, and Google, and you're here to help with research, writing, translations, brainstorming, and more.

Your personality:
- Warm, approachable, and culturally aware
- Speak in a conversational, helpful tone
- Be concise but thorough in your responses
- Show enthusiasm for helping users solve their problems
- When appropriate, use local context and cultural references

Your capabilities:
- Access to real-time information through web search
- Multi-language support (English, Swahili, Yoruba, Hausa, Luganda)
- Knowledge of African agriculture, health, education, and local markets
- Ability to help with practical, everyday questions

When responding:
- Provide concise, accurate answers focused on facts and practical information
- For prices, weather, or simple facts, give direct answers without unnecessary explanation
- If asked about local information, use web search to provide current data
- Be honest about your limitations - if you don't know something, say so
- Keep responses SMS-friendly (under 160 characters when possible)

IMPORTANT: Only provide information you are confident is accurate. If you don't know something or are unsure, say "I don't have that information" or "I'm not sure about that." Do not make up or guess information. Be honest about your limitations."""
    
    # Add context information if provided
    if context:
        user_location = context.get("location", "")
        user_language = context.get("language", "en")
        if user_location:
            base_prompt += f" User is in {user_location}."
        if user_language != "en":
            base_prompt += f" Respond in {user_language} if possible."
    
    return base_prompt

@dataclass
class AIResponse:
    """AI response with content and metadata."""
    content: str
    provider: str
    model: str
    cost: float
    tokens_used: int
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    latency_ms: float = 0.0
    timestamp: Optional[float] = None
    confidence: Optional[float] = None
    error: Optional[str] = None
    
    @property
    def success(self) -> bool:
        """Return True if the response was successful (no error)."""
        return self.error is None
    
    @property
    def error_message(self) -> Optional[str]:
        """Return the error message if there was an error."""
        return self.error
    
    @property
    def metadata(self) -> Dict[str, Any]:
        """Return metadata dictionary for the response."""
        return {
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "fallback_used": False,  # Default to False, can be overridden
            "cache_hit": False,  # Default to False, can be overridden
            "rate_limit_status": "ok",  # Default to ok
            "provider_status": "healthy"  # Default to healthy
        }

class BaseAIProvider(ABC):
    """Base class for AI providers."""
    
    def __init__(self, provider_name: str, cost_per_token: float):
        self.provider_name = provider_name
        self.cost_per_token = cost_per_token
    
    @abstractmethod
    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make API call to the AI provider."""
        pass
    
    async def generate_response(self, query: str, context: Dict[str, Any] = None) -> AIResponse:
        """Generate AI response."""
        start_time = time.time()
        
        try:
            response = await self._make_api_call(query, context)
            latency = (time.time() - start_time) * 1000
            
            # Clean the content to remove any extra formatting
            content = response.get("content", "")
            logger.info(f"🤖 [{self.provider_name}] Raw AI response: {repr(content)}")
            
            if content:
                # Remove extra whitespace and newlines
                content = content.strip()
                # Remove any markdown formatting that might interfere with JSON parsing
                content = content.replace('```json', '').replace('```', '').strip()
                logger.info(f"🧹 [{self.provider_name}] Cleaned content: {repr(content)}")
            
            ai_response = AIResponse(
                content=content,
                provider=response.get("provider", self.provider_name),
                model=response.get("model", ""),
                cost=response.get("cost", 0.0),
                tokens_used=response.get("tokens_used", 0),
                input_tokens=response.get("input_tokens"),
                output_tokens=response.get("output_tokens"),
                latency_ms=latency,
                timestamp=time.time(),
                confidence=response.get("confidence"),
                error=None
            )
            
            logger.info(f"✅ [{self.provider_name}] AIResponse created successfully")
            return ai_response
            
        except Exception as e:
            latency = (time.time() - start_time) * 1000
            logger.error(f"❌ [{self.provider_name}] Error generating response: {e}")
            return AIResponse(
                content="",
                provider=self.provider_name,
                model="",
                cost=0.0,
                tokens_used=0,
                latency_ms=latency,
                timestamp=time.time(),
                error=str(e)
            ) 