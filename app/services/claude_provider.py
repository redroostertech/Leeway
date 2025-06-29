import asyncio
import time
import uuid
from typing import Any, Dict
from app.services.base_provider import BaseAIProvider, generate_system_prompt
from app.core.config import settings
from anthropic import AsyncAnthropic
import logging

logger = logging.getLogger(__name__)

class ClaudeSonnetProvider(BaseAIProvider):
    """Anthropic Claude 3.5 Sonnet provider with web search for real-time information."""

    def __init__(self):
        super().__init__("claude-sonnet", settings.ai_provider.claude_sonnet_cost)
        if not settings.ai_provider.claude_api_key:
            raise ValueError("Claude API key not configured")
        self.client = AsyncAnthropic(api_key=settings.ai_provider.claude_api_key)
        self.timeout = 30.0  # 30 second timeout for Claude

    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make Claude API call with web search for real-time information."""
        start_time = time.time()
        request_id = str(uuid.uuid4())
        
        system_prompt = generate_system_prompt(query, context)
        
        try:
            # Use asyncio.wait_for to add timeout
            response = await asyncio.wait_for(
                self.client.messages.create(
                    model="claude-3-5-sonnet-20241022",
                    max_tokens=500,  # Increased for more detailed responses
                    temperature=0.1,
                    system=system_prompt,
                    messages=[
                        {"role": "user", "content": query}
                    ],
                    # Enable web search for real-time information
                    tools=[{"type": "web_search"}]
                ),
                timeout=self.timeout
            )
            
            if not response.content or not response.content[0].text:
                raise ValueError("Empty response from Claude")
            
            content = "".join([block.text for block in response.content if hasattr(block, 'text')]).strip()
            latency_ms = (time.time() - start_time) * 1000
            tokens_used = response.usage.input_tokens + response.usage.output_tokens if response.usage else 0
            
            # After receiving the response from Claude API
            logger.info(f"[CLAUDE SONNET] Raw response: {repr(response)}")
            
            return {
                "content": content,
                "tokens_used": tokens_used,
                "input_tokens": response.usage.input_tokens if response.usage else 0,
                "output_tokens": response.usage.output_tokens if response.usage else 0,
                "metadata": {
                    "model": "claude-3-5-sonnet-20241022",
                    "finish_reason": response.stop_reason,
                    "provider": "claude-sonnet",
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
            logger.error(f"❌ [CLAUDE] Request timed out after {self.timeout}s")
            raise Exception(f"Claude request timed out after {self.timeout} seconds")
        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(f"❌ [CLAUDE] API error: {str(e)}")
            raise Exception(f"Claude Sonnet API error: {str(e)}") 