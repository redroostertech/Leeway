import asyncio
import time
import uuid
from typing import Any, Dict
from app.services.base_provider import BaseAIProvider
from app.core.config import settings
from anthropic import AsyncAnthropic
import logging

logger = logging.getLogger(__name__)

class ClaudeHaikuProvider(BaseAIProvider):
    """Anthropic Claude Haiku provider for structured, reasoning queries."""

    def __init__(self):
        super().__init__("claude-haiku", settings.ai_provider.claude_haiku_cost)
        if not settings.ai_provider.claude_api_key:
            raise ValueError("Claude API key not configured")
        self.client = AsyncAnthropic(api_key=settings.ai_provider.claude_api_key)

    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make Claude API call with structured output (function calling/JSON schema mode)."""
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
            response = await self.client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=150,
                temperature=0.1,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": query}
                ]
            )
            
            if not response.content or not response.content[0].text:
                raise ValueError("Empty response from Claude")
            
            content = "".join([block.text for block in response.content if hasattr(block, 'text')]).strip()
            latency_ms = (time.time() - start_time) * 1000
            tokens_used = response.usage.input_tokens + response.usage.output_tokens if response.usage else 0
            
            # After receiving the response from Claude API
            logger.info(f"[CLAUDE] Raw response: {repr(response)}")
            
            return {
                "content": content,
                "tokens_used": tokens_used,
                "input_tokens": response.usage.input_tokens if response.usage else 0,
                "output_tokens": response.usage.output_tokens if response.usage else 0,
                "metadata": {
                    "model": "claude-3-haiku-20240307",
                    "finish_reason": response.stop_reason,
                    "provider": "claude-haiku",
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
            raise Exception(f"Claude API error: {str(e)}") 