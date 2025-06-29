import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Optional
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)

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