import asyncio
import time
import uuid
from typing import Any, Dict
from app.services.base_provider import BaseAIProvider
from app.core.config import settings
from openai import AsyncOpenAI
import logging

logger = logging.getLogger(__name__)

class GPT4OMiniProvider(BaseAIProvider):
    """OpenAI GPT-4o-mini provider for structured, complex analysis."""

    def __init__(self):
        super().__init__("gpt-4o-mini", settings.ai_provider.gpt4o_mini_cost)
        if not settings.ai_provider.openai_api_key:
            raise ValueError("OpenAI API key not configured")
        self.client = AsyncOpenAI(api_key=settings.ai_provider.openai_api_key)

    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make OpenAI API call with structured output (function calling/JSON schema mode)."""
        start_time = time.time()
        request_id = str(uuid.uuid4())
        
        system_prompt = """You are an AI assistant for SMS users in Africa. Provide concise, accurate answers in 160 characters or less. Focus on facts and practical information. If asked about prices, weather, or simple facts, give direct answers without explanation."""
        if context:
            user_location = context.get("location", "")
            user_language = context.get("language", "en")
            if user_location:
                system_prompt += f" User is in {user_location}."
            if user_language != "en":
                system_prompt += f" Respond in {user_language} if possible."
        
        try:
            response = await self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": query}
                ],
                max_tokens=150,
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            if not response.choices or not response.choices[0].message.content:
                raise ValueError("Empty response from OpenAI")
            
            content = response.choices[0].message.content.strip()
            latency_ms = (time.time() - start_time) * 1000
            tokens_used = response.usage.total_tokens if response.usage else 0
            
            # After receiving the response from OpenAI API
            logger.info(f"[GPT] Raw response: {repr(response)}")
            
            return {
                "content": content,
                "tokens_used": tokens_used,
                "input_tokens": response.usage.prompt_tokens if response.usage else 0,
                "output_tokens": response.usage.completion_tokens if response.usage else 0,
                "metadata": {
                    "model": "gpt-4o-mini",
                    "finish_reason": response.choices[0].finish_reason,
                    "provider": "gpt-4o-mini",
                    "cost": self.cost_per_token,
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                    "cache_hit": False,
                    "rate_limit_status": "ok",
                    "provider_status": "healthy",
                    "error_type": None,
                    "fallback_used": False
                }
            }
        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            raise Exception(f"OpenAI API error: {str(e)}") 