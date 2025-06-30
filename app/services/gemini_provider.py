import asyncio
import time
import uuid
from typing import Any, Dict
from app.services.base_provider import BaseAIProvider, generate_system_prompt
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
        self.timeout = 25.0  # 25 second timeout for Gemini (faster than others)

    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make Gemini API call with structured output (JSON schema mode)."""
        start_time = time.time()
        request_id = str(uuid.uuid4())
        
        # Check if this is a structured query (for cost agent)
        is_structured = context and context.get("structured_output")
        schema = context.get("json_schema") if context else None
        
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
        
        if is_structured and schema:
            # For structured output (like cost agent), use JSON schema
            system_prompt = """You are a structured data analyzer. Respond with valid JSON that matches the provided schema exactly. Do not include any text outside the JSON object."""
            full_prompt = f"{system_prompt}\n\nSchema: {schema}\n\nQuery: {query}\n\nRespond with JSON only:"
        else:
            # Regular SMS response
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
            
            if is_structured and schema:
                # Use structured generation for JSON output with timeout
                response = await asyncio.wait_for(
                    loop.run_in_executor(
                        None,
                        lambda: self.model.generate_content(
                            full_prompt,
                            generation_config=genai.types.GenerationConfig(
                                temperature=0.1,
                                max_output_tokens=500,  # More tokens for JSON
                                top_p=0.8
                            )
                        )
                    ),
                    timeout=self.timeout
                )
            else:
                # Regular generation for SMS responses with timeout
                response = await asyncio.wait_for(
                    loop.run_in_executor(
                        None,
                        lambda: self.model.generate_content(
                            full_prompt,
                            generation_config=genai.types.GenerationConfig(
                                temperature=0.1,
                                max_output_tokens=150,
                                top_p=0.8
                            )
                        )
                    ),
                    timeout=self.timeout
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
        except asyncio.TimeoutError:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(f"❌ [GEMINI] Request timed out after {self.timeout}s")
            raise Exception(f"Gemini request timed out after {self.timeout} seconds")
        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(f"❌ [GEMINI] API error: {str(e)}")
            raise Exception(f"Gemini API error: {str(e)}") 