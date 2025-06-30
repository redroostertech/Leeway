import asyncio
import time
import uuid
from typing import Any, Dict
from app.services.base_provider import BaseAIProvider, generate_system_prompt
from app.core.config import settings
from openai import AsyncOpenAI
import logging

logger = logging.getLogger(__name__)

class GPT4oProvider(BaseAIProvider):
    """OpenAI GPT-4o provider with web search for real-time information."""

    def __init__(self):
        super().__init__("gpt-4o", settings.ai_provider.gpt_4o_cost)
        if not settings.ai_provider.openai_api_key:
            raise ValueError("OpenAI API key not configured")
        self.client = AsyncOpenAI(api_key=settings.ai_provider.openai_api_key)
        self.timeout = 30.0  # 30 second timeout for GPT-4o

    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make GPT-4o API call with web search for real-time information."""
        start_time = time.time()
        request_id = str(uuid.uuid4())
        
        # Extract user context and other parameters from context
        user_id = context.get("user_id", "unknown") if context else "unknown"
        detected_language = context.get("detected_language", "en") if context else "en"
        previous_context = context.get("previous_context") if context else None
        user_context = context.get("user_context") if context else None
        
        system_prompt = generate_system_prompt(
            user_id=user_id,
            detected_language=detected_language,
            previous_context=previous_context,
            user_context=user_context
        )
        
        try:
            # Use asyncio.wait_for to add timeout
            response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model="gpt-4o",
                    max_tokens=500,  # Increased for more detailed responses
                    temperature=0.1,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": query}
                    ],
                    # Enable web search for real-time information
                    tools=[{"type": "web_search"}]
                ),
                timeout=self.timeout
            )
            
            if not response.choices or not response.choices[0].message.content:
                raise ValueError("Empty response from GPT-4o")
            
            content = response.choices[0].message.content.strip()
            latency_ms = (time.time() - start_time) * 1000
            tokens_used = response.usage.total_tokens if response.usage else 0
            
            # After receiving the response from OpenAI API
            logger.info(f"[GPT-4O] Raw response: {repr(response)}")
            
            return {
                "content": content,
                "tokens_used": tokens_used,
                "input_tokens": response.usage.prompt_tokens if response.usage else 0,
                "output_tokens": response.usage.completion_tokens if response.usage else 0,
                "metadata": {
                    "model": "gpt-4o",
                    "finish_reason": response.choices[0].finish_reason,
                    "provider": "gpt-4o",
                    "cost": self.cost_per_token,
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                    "cache_hit": False,
                    "rate_limit_status": "ok",
                    "provider_status": "healthy",
                    "error_type": None,
                    "fallback_used": False,
                    "web_search_used": True
                }
            }
        except asyncio.TimeoutError:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(f"❌ [GPT-4O] Request timed out after {self.timeout}s")
            raise Exception(f"GPT-4o request timed out after {self.timeout} seconds")
        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(f"❌ [GPT-4O] API error: {str(e)}")
            raise Exception(f"GPT-4o API error: {str(e)}") 