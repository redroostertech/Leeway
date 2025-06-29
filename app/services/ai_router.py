"""
Cost-optimized AI routing system for SMS-Based AI Chat Service.
Intelligently routes queries to the most cost-effective AI provider.
"""

import time
import asyncio
import httpx
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime, timezone
from enum import Enum
from dataclasses import dataclass
import re

import google.generativeai as genai
from anthropic import Anthropic
from openai import AsyncOpenAI

from ..core.config import settings
from ..core.logging import log_ai_query, log_error, logger
from ..models.base import AIProvider, Language


class QueryType(str, Enum):
    """Query classification types for routing decisions."""
    SIMPLE_FACTUAL = "simple_factual"      # Prices, weather, basic facts
    MODERATE_REASONING = "moderate_reasoning"  # How-to, advice, explanations
    COMPLEX_ANALYSIS = "complex_analysis"   # Multi-step reasoning, analysis
    MULTILINGUAL = "multilingual"          # Non-English queries


@dataclass
class AIResponse:
    """Standardized AI response."""
    success: bool
    content: str = ""
    provider: str = ""
    cost: float = 0.0
    latency_ms: float = 0.0
    tokens_used: int = 0
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class BaseAIProvider:
    """Base class for AI providers."""
    
    def __init__(self, provider_name: str, cost_per_query: float):
        self.provider_name = provider_name
        self.cost_per_query = cost_per_query
        self.max_retries = 2
        self.timeout = 30
    
    async def generate_response(self, query: str, context: Dict[str, Any] = None) -> AIResponse:
        """Generate AI response."""
        start_time = time.time()
        
        try:
            response = await self._make_api_call(query, context)
            latency = (time.time() - start_time) * 1000
            
            # Clean the content to remove any extra formatting
            content = response["content"]
            if content:
                # Remove extra whitespace and newlines
                content = content.strip()
                # Remove any markdown formatting that might interfere with JSON parsing
                content = content.replace('```json', '').replace('```', '').strip()
            
            return AIResponse(
                success=True,
                content=content,
                provider=self.provider_name,
                cost=self.cost_per_query,
                latency_ms=latency,
                tokens_used=response.get("tokens_used", 0),
                metadata=response.get("metadata", {})
            )
            
        except Exception as e:
            latency = (time.time() - start_time) * 1000
            log_error(e, {"provider": self.provider_name, "query": query[:100]})
            
            return AIResponse(
                success=False,
                provider=self.provider_name,
                cost=0.0,
                latency_ms=latency,
                error_message=str(e)
            )
    
    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make the actual API call. To be implemented by subclasses."""
        raise NotImplementedError


class GeminiFlashProvider(BaseAIProvider):
    """Google Gemini Flash provider for simple factual queries."""
    
    def __init__(self):
        super().__init__("gemini-flash", settings.ai_provider.gemini_flash_cost)
        
        if not settings.ai_provider.gemini_api_key:
            raise ValueError("Gemini API key not configured")
        
        genai.configure(api_key=settings.ai_provider.gemini_api_key)
        self.model = genai.GenerativeModel('gemini-1.5-flash')
    
    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make Gemini API call."""
        
        # Create SMS-optimized prompt
        system_prompt = """You are an AI assistant for SMS users in Africa. Provide concise, accurate answers in 160 characters or less. Focus on facts and practical information. If asked about prices, weather, or simple facts, give direct answers without explanation."""
        
        # Add context if available
        if context:
            user_location = context.get("location", "")
            user_language = context.get("language", "en")
            
            if user_location:
                system_prompt += f" User is in {user_location}."
            if user_language != "en":
                system_prompt += f" Respond in {user_language} if possible."
        
        full_prompt = f"{system_prompt}\n\nUser: {query}\nAssistant:"
        
        try:
            # Run in thread pool since Gemini SDK is synchronous
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.model.generate_content(
                    full_prompt,
                    generation_config=genai.types.GenerationConfig(
                        temperature=0.1,
                        max_output_tokens=150,
                        top_p=0.8,
                    )
                )
            )
            
            if not response.text:
                raise ValueError("Empty response from Gemini")
            
            return {
                "content": response.text.strip(),
                "tokens_used": len(response.text.split()),  # Approximate
                "metadata": {
                    "model": "gemini-1.5-flash",
                    "finish_reason": "completed"
                }
            }
            
        except Exception as e:
            raise Exception(f"Gemini API error: {str(e)}")


class ClaudeHaikuProvider(BaseAIProvider):
    """Anthropic Claude Haiku provider for reasoning and multilingual queries."""
    
    def __init__(self):
        super().__init__("claude-haiku", settings.ai_provider.claude_haiku_cost)
        
        if not settings.ai_provider.claude_api_key:
            raise ValueError("Claude API key not configured")
        
        self.client = Anthropic(api_key=settings.ai_provider.claude_api_key)
    
    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make Claude API call."""
        
        # Create context-aware system prompt
        system_prompt = """You are an AI assistant helping people in Africa via SMS. Provide helpful, concise answers in 160 characters or less. You understand multiple African languages and cultural contexts. Focus on practical advice for farming, health, education, and daily life."""
        
        # Add specific context
        if context:
            user_location = context.get("location", "")
            user_language = context.get("language", "en")
            user_occupation = context.get("occupation", "")
            
            context_parts = []
            if user_location:
                context_parts.append(f"Location: {user_location}")
            if user_occupation:
                context_parts.append(f"Occupation: {user_occupation}")
            if user_language != "en":
                context_parts.append(f"Preferred language: {user_language}")
            
            if context_parts:
                system_prompt += f"\n\nUser context: {', '.join(context_parts)}"
        
        try:
            response = await asyncio.to_thread(
                self.client.messages.create,
                model="claude-3-haiku-20240307",
                max_tokens=150,
                temperature=0.3,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": query}
                ]
            )
            
            if not response.content:
                raise ValueError("Empty response from Claude")
            
            content = response.content[0].text if response.content else ""
            
            return {
                "content": content.strip(),
                "tokens_used": response.usage.input_tokens + response.usage.output_tokens,
                "metadata": {
                    "model": "claude-3-haiku-20240307",
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "finish_reason": response.stop_reason
                }
            }
            
        except Exception as e:
            raise Exception(f"Claude API error: {str(e)}")


class GPT4OMiniProvider(BaseAIProvider):
    """OpenAI GPT-4o-mini provider for complex analysis."""
    
    def __init__(self):
        super().__init__("gpt-4o-mini", settings.ai_provider.gpt4o_mini_cost)
        
        if not settings.ai_provider.openai_api_key:
            raise ValueError("OpenAI API key not configured")
        
        self.client = AsyncOpenAI(api_key=settings.ai_provider.openai_api_key)
    
    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make OpenAI API call."""
        
        # Create comprehensive system prompt
        system_prompt = """You are an AI assistant for SMS users in Africa. Provide detailed but concise analysis and advice in 160 characters or less. You help with complex problems requiring multi-step reasoning, analysis, and comprehensive guidance."""
        
        # Build messages with context
        messages = [{"role": "system", "content": system_prompt}]
        
        if context:
            context_msg = []
            if context.get("location"):
                context_msg.append(f"User location: {context['location']}")
            if context.get("occupation"):
                context_msg.append(f"User occupation: {context['occupation']}")
            if context.get("previous_queries"):
                context_msg.append(f"Recent topics: {', '.join(context['previous_queries'][-3:])}")
            
            if context_msg:
                messages.append({"role": "system", "content": "Context: " + "; ".join(context_msg)})
        
        messages.append({"role": "user", "content": query})
        
        try:
            response = await self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                max_tokens=150,
                temperature=0.4,
                top_p=0.9
            )
            
            if not response.choices:
                raise ValueError("Empty response from OpenAI")
            
            content = response.choices[0].message.content
            
            return {
                "content": content.strip(),
                "tokens_used": response.usage.total_tokens,
                "metadata": {
                    "model": "gpt-4o-mini",
                    "input_tokens": response.usage.prompt_tokens,
                    "output_tokens": response.usage.completion_tokens,
                    "finish_reason": response.choices[0].finish_reason
                }
            }
            
        except Exception as e:
            raise Exception(f"OpenAI API error: {str(e)}")


class QueryClassifier:
    """Classifies queries to determine optimal AI provider."""
    
    def __init__(self):
        # Keywords for different query types
        self.simple_factual_keywords = {
            "en": ["price", "cost", "weather", "temperature", "time", "date", "what is", "how much"],
            "sw": ["bei", "gharama", "hali ya hewa", "joto", "wakati", "tarehe"],
            "yo": ["owo", "idiyele", "oju-ojo", "igba", "deede"],
            "ha": ["farashi", "kudiri", "yanayi", "lokaci", "kwanan wata"],
            "lg": ["emiwendo", "ssente", "obudde", "ekiseera", "olunaku"]
        }
        
        self.reasoning_keywords = {
            "en": ["how to", "how do", "advice", "help", "explain", "why", "should i", "best way"],
            "sw": ["jinsi ya", "namna ya", "ushauri", "msaada", "eleza", "kwa nini"],
            "yo": ["bawo ni", "iru", "imoran", "iranlowo", "salaye", "kilode"],
            "ha": ["yadda", "ta yaya", "shawara", "taimako", "bayyana", "me yasa"],
            "lg": ["engeri", "nga", "okubuuza", "obuyambi", "kunnyonnyola", "lwaki"]
        }
        
        self.complex_keywords = {
            "en": ["analyze", "compare", "strategy", "plan", "solution", "complex", "multiple", "steps"],
            "sw": ["changanua", "linganisha", "mkakati", "mpango", "suluhisho", "ngumu", "hatua"],
            "yo": ["itupalẹ", "fiwekan", "ọgbọn", "ero", "ojutu", "idiju", "ọpọ"],
            "ha": ["binincika", "kwatanta", "dabara", "shiri", "mafita", "hadaddun", "matakai"],
            "lg": ["okwekenneenya", "okugeraageranya", "enteekateeka", "okuteekateeka", "ekyokugonjoolamu"]
        }
    
    def classify_query(self, query: str, detected_language: str = "en") -> QueryType:
        """Classify query to determine routing."""
        query_lower = query.lower()
        
        # Check for simple factual queries first (cheapest option)
        simple_keywords = self.simple_factual_keywords.get(detected_language, [])
        simple_keywords.extend(self.simple_factual_keywords["en"])  # Always include English
        
        if any(keyword in query_lower for keyword in simple_keywords):
            # Additional checks for simple queries
            if len(query) <= 80 and any(word in query_lower for word in ["price", "bei", "owo", "farashi"]):
                return QueryType.SIMPLE_FACTUAL
        
        # Check for complex analysis keywords
        complex_keywords = self.complex_keywords.get(detected_language, [])
        complex_keywords.extend(self.complex_keywords["en"])
        
        if any(keyword in query_lower for keyword in complex_keywords):
            return QueryType.COMPLEX_ANALYSIS
        
        # Check for reasoning/advice keywords
        reasoning_keywords = self.reasoning_keywords.get(detected_language, [])
        reasoning_keywords.extend(self.reasoning_keywords["en"])
        
        if any(keyword in query_lower for keyword in reasoning_keywords):
            return QueryType.MODERATE_REASONING
        
        # Check if multilingual (non-English)
        if detected_language != "en":
            return QueryType.MULTILINGUAL
        
        # Default to moderate reasoning for general queries
        return QueryType.MODERATE_REASONING
    
    def estimate_complexity_score(self, query: str) -> float:
        """Estimate query complexity (0.0 = simple, 1.0 = complex)."""
        score = 0.0
        
        # Length factor
        if len(query) > 100:
            score += 0.3
        elif len(query) > 50:
            score += 0.1
        
        # Question complexity
        question_words = len(re.findall(r'\b(how|why|what|when|where|which|who)\b', query.lower()))
        score += min(question_words * 0.2, 0.4)
        
        # Multiple concepts
        sentences = len(re.split(r'[.!?]+', query))
        if sentences > 1:
            score += 0.2
        
        # Conditional language
        conditionals = len(re.findall(r'\b(if|unless|whether|suppose|assume)\b', query.lower()))
        score += min(conditionals * 0.3, 0.6)
        
        return min(score, 1.0)


class AIRouter:
    """Main AI routing service with cost optimization."""
    
    def __init__(self):
        self.providers: Dict[str, BaseAIProvider] = {}
        self.classifier = QueryClassifier()
        self.cost_tracker = CostTracker()
        
        self._initialize_providers()
    
    def _initialize_providers(self):
        """Initialize available AI providers."""
        
        # Initialize providers based on available API keys
        try:
            if settings.ai_provider.gemini_api_key:
                self.providers["gemini-flash"] = GeminiFlashProvider()
                logger.info("Gemini Flash provider initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize Gemini Flash: {e}")
        
        try:
            if settings.ai_provider.claude_api_key:
                self.providers["claude-haiku"] = ClaudeHaikuProvider()
                logger.info("Claude Haiku provider initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize Claude Haiku: {e}")
        
        try:
            if settings.ai_provider.openai_api_key:
                self.providers["gpt-4o-mini"] = GPT4OMiniProvider()
                logger.info("GPT-4o-mini provider initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize GPT-4o-mini: {e}")
        
        if not self.providers:
            raise RuntimeError("No AI providers could be initialized")
        
        logger.info(f"AI Router initialized with providers: {list(self.providers.keys())}")
    
    def select_provider(self, query: str, detected_language: str = "en", 
                       context: Dict[str, Any] = None) -> str:
        """Select optimal AI provider based on query analysis."""
        
        if not settings.ai_provider.ai_routing_enabled:
            # If routing is disabled, use first available provider
            return next(iter(self.providers.keys()))
        
        query_type = self.classifier.classify_query(query, detected_language)
        
        # Routing logic based on PRD specifications
        if query_type == QueryType.SIMPLE_FACTUAL:
            # Price, weather, basic facts -> Gemini Flash (cheapest)
            if "gemini-flash" in self.providers:
                return "gemini-flash"
        
        elif query_type == QueryType.MULTILINGUAL:
            # Non-English queries -> Claude Haiku (better multilingual support)
            if "claude-haiku" in self.providers:
                return "claude-haiku"
        
        elif query_type == QueryType.COMPLEX_ANALYSIS:
            # Complex reasoning -> GPT-4o-mini (most capable)
            if "gpt-4o-mini" in self.providers:
                return "gpt-4o-mini"
        
        # Default: moderate reasoning -> Claude Haiku (good balance)
        if "claude-haiku" in self.providers:
            return "claude-haiku"
        
        # Fallback to any available provider
        return next(iter(self.providers.keys()))
    
    async def process_query(self, query: str, user_id: str, 
                          detected_language: str = "en",
                          context: Dict[str, Any] = None) -> AIResponse:
        """Process query with optimal provider selection."""
        
        # Select provider
        provider_name = self.select_provider(query, detected_language, context)
        provider = self.providers[provider_name]
        
        # Check cost limits
        if not self.cost_tracker.can_afford_query(user_id, provider.cost_per_query):
            return AIResponse(
                success=False,
                error_message="Query would exceed cost limits",
                provider=provider_name
            )
        
        # Generate response
        response = await provider.generate_response(query, context)
        
        # Track costs and performance
        if response.success:
            self.cost_tracker.record_query_cost(user_id, response.cost)
            log_ai_query(query, provider_name, response.cost, response.latency_ms)
        
        return response
    
    async def process_with_fallback(self, query: str, user_id: str,
                                  detected_language: str = "en",
                                  context: Dict[str, Any] = None) -> AIResponse:
        """Process query with automatic fallback to other providers."""
        
        # Try primary provider
        response = await self.process_query(query, user_id, detected_language, context)
        
        if response.success:
            return response
        
        # Try fallback providers
        primary_provider = self.select_provider(query, detected_language, context)
        
        for provider_name in self.providers:
            if provider_name == primary_provider:
                continue  # Skip the one we already tried
            
            logger.info(f"Attempting fallback to {provider_name}")
            
            provider = self.providers[provider_name]
            if not self.cost_tracker.can_afford_query(user_id, provider.cost_per_query):
                continue
            
            fallback_response = await provider.generate_response(query, context)
            
            if fallback_response.success:
                self.cost_tracker.record_query_cost(user_id, fallback_response.cost)
                log_ai_query(query, provider_name, fallback_response.cost, fallback_response.latency_ms)
                logger.info(f"Fallback to {provider_name} succeeded")
                return fallback_response
        
        # All providers failed
        logger.error("All AI providers failed for query")
        return response  # Return the original failure
    
    def get_available_providers(self) -> List[str]:
        """Get list of available providers."""
        return list(self.providers.keys())
    
    def get_provider_costs(self) -> Dict[str, float]:
        """Get cost mapping for all providers."""
        return {name: provider.cost_per_query for name, provider in self.providers.items()}


class CostTracker:
    """Tracks and manages AI query costs per user."""
    
    def __init__(self):
        self.user_costs: Dict[str, float] = {}
        self.user_query_counts: Dict[str, int] = {}
        self.daily_limits: Dict[str, float] = {}
    
    def can_afford_query(self, user_id: str, cost: float) -> bool:
        """Check if user can afford this query."""
        if not settings.ai_provider.cost_tracking_enabled:
            return True
        
        current_cost = self.user_costs.get(user_id, 0.0)
        max_cost = settings.ai_provider.max_cost_per_query
        
        # Check per-query limit
        if cost > max_cost:
            return False
        
        # Check daily limit (if set)
        daily_limit = self.daily_limits.get(user_id)
        if daily_limit and (current_cost + cost) > daily_limit:
            return False
        
        return True
    
    def record_query_cost(self, user_id: str, cost: float):
        """Record cost for a user query."""
        self.user_costs[user_id] = self.user_costs.get(user_id, 0.0) + cost
        self.user_query_counts[user_id] = self.user_query_counts.get(user_id, 0) + 1
    
    def get_user_stats(self, user_id: str) -> Dict[str, Any]:
        """Get cost statistics for a user."""
        return {
            "total_cost": self.user_costs.get(user_id, 0.0),
            "query_count": self.user_query_counts.get(user_id, 0),
            "average_cost": (
                self.user_costs.get(user_id, 0.0) / max(self.user_query_counts.get(user_id, 1), 1)
            ),
            "daily_limit": self.daily_limits.get(user_id)
        }
    
    def set_daily_limit(self, user_id: str, limit: float):
        """Set daily cost limit for user."""
        self.daily_limits[user_id] = limit
    
    def reset_daily_costs(self):
        """Reset daily costs (to be called by scheduler)."""
        self.user_costs.clear()
        self.user_query_counts.clear()


# Global AI router instance
ai_router = AIRouter()