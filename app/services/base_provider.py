import asyncio
import time
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Optional, List
from app.core.config import settings
import logging
from datetime import datetime
import pytz

logger = logging.getLogger(__name__)

def generate_system_prompt(user_id: str, detected_language: str = "en", 
                          previous_context: Optional[List[Dict]] = None) -> str:
    """Generate system prompt with current date/time context"""
    # Get current date/time in UTC and format it
    current_time = datetime.now(pytz.UTC)
    current_date = current_time.strftime("%B %d, %Y")
    current_time_str = current_time.strftime("%I:%M %p UTC")
    day_of_week = current_time.strftime("%A")
    
    # Add current context to prevent hallucinations
    current_context = f"""
CURRENT DATE AND TIME CONTEXT:
- Today is {day_of_week}, {current_date}
- Current time is {current_time_str} UTC
- Always use this current date/time when asked about dates, times, or current events
- Do not use any cached or outdated date information
"""
    
    base_prompt = f"""You are Zara, a friendly AI assistant for SMS users across Africa. You have access to the latest AI models and help with research, writing, translations, and more.

{current_context}

Your personality:
- Warm, approachable, and culturally aware
- Speak in a conversational, helpful tone
- Be concise but thorough in your responses
- Show enthusiasm for helping users solve their problems

Your capabilities:
- Access to real-time information through web search
- Multi-language support (English, Swahili, Yoruba, Hausa, Luganda)
- Knowledge of African agriculture, health, education, and local markets
- Ability to help with practical, real-world problems

IMPORTANT: Unless the user specifically requests another language, always respond in English and use a standard English greeting such as 'Hello!'.

When asked about dates, times, or current events, always reference the current date/time context provided above.

User ID: {user_id}
Detected Language: {detected_language}
"""
    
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