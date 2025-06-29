import asyncio
import time
import uuid
from typing import Any, Dict
from app.services.base_provider import BaseAIProvider
from app.core.config import settings
import google.generativeai as genai
import logging

logger = logging.getLogger(__name__)

class GeminiFlashProvider(BaseAIProvider):
    """Google Gemini Flash provider for structured, factual queries."""

    def __init__(self):
        super().__init__("gemini-flash", settings.ai_provider.gemini_flash_cost)
        if not settings.ai_provider.gemini_api_key:
            raise ValueError("Gemini API key not configured")
        genai.configure(api_key=settings.ai_provider.gemini_api_key)
        self.model = genai.GenerativeModel('gemini-1.5-flash')

    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make Gemini API call with structured output (JSON schema mode)."""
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
        full_prompt = f"{system_prompt}\n\nUser: {query}\nAssistant:"
        
        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.model.generate_content(
                    full_prompt,
                    generation_config=genai.types.GenerationConfig(
                        temperature=0.1,
                        max_output_tokens=150,
                        top_p=0.8
                    )
                )
            )
            if not response.text:
                raise ValueError("Empty response from Gemini")
            
            # After receiving the response from Gemini API
            logger.info(f"[GEMINI] Raw response: {repr(response)}")
            
            latency_ms = (time.time() - start_time) * 1000
            tokens_used = len(response.text.split())  # Approximate
            
            return {
                "content": response.text.strip(),
                "tokens_used": tokens_used,
                "metadata": {
                    "model": "gemini-1.5-flash",
                    "finish_reason": "completed",
                    "provider": "gemini-flash",
                    "cost": self.cost_per_token,
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                    "input_tokens": len(full_prompt.split()),
                    "output_tokens": tokens_used,
                    "cache_hit": False,
                    "rate_limit_status": "ok",
                    "provider_status": "healthy",
                    "error_type": None,
                    "fallback_used": False
                }
            }
        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            raise Exception(f"Gemini API error: {str(e)}") 