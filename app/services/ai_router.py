"""
Cost-optimized AI routing system for SMS-Based AI Chat Service.
Intelligently routes queries to the most cost-effective AI provider.
"""

import time
import asyncio
import httpx
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime, timezone, timedelta
from enum import Enum
import re

from ..core.config import settings
from ..core.logging import log_ai_query, log_error, logger
from ..models.base import AIProvider, Language
from app.services.base_provider import BaseAIProvider, AIResponse
from app.services.gemini_provider import GeminiFlashProvider
from app.services.claude_provider import ClaudeSonnetProvider
from app.services.gpt_provider import GPT4oProvider
from app.services.message_classifier import MessageClassifier
from app.services.regional_detector import regional_detector, Region
from app.core.regional_config import RegionalPricing


class QueryType(str, Enum):
    """Query classification types for routing decisions."""
    SIMPLE_FACTUAL = "simple_factual"      # Prices, weather, basic facts
    MODERATE_REASONING = "moderate_reasoning"  # How-to, advice, explanations
    COMPLEX_ANALYSIS = "complex_analysis"   # Multi-step reasoning, analysis
    MULTILINGUAL = "multilingual"          # Non-English queries


class ProviderHealth:
    """Tracks provider health and failure patterns."""
    
    def __init__(self, provider_name: str):
        self.provider_name = provider_name
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time = None
        self.last_success_time = None
        self.is_healthy = True
        self.failure_threshold = 3  # Mark as unhealthy after 3 consecutive failures
        self.recovery_time = 300  # 5 minutes to recover from unhealthy state
    
    def record_success(self):
        """Record a successful request."""
        self.success_count += 1
        self.last_success_time = datetime.now()
        self.failure_count = 0
        self.is_healthy = True
        logger.info(f"✅ [{self.provider_name}] Health check: Success recorded")
    
    def record_failure(self, error: str = None):
        """Record a failed request."""
        self.failure_count += 1
        self.last_failure_time = datetime.now()
        
        if self.failure_count >= self.failure_threshold:
            self.is_healthy = False
            logger.warning(f"⚠️ [{self.provider_name}] Marked as unhealthy after {self.failure_count} failures")
        
        logger.error(f"❌ [{self.provider_name}] Failure recorded: {error}")
    
    def should_retry(self) -> bool:
        """Check if provider should be retried after being marked unhealthy."""
        if self.is_healthy:
            return True
        
        if not self.last_failure_time:
            return True
        
        # Check if enough time has passed for recovery
        time_since_failure = (datetime.now() - self.last_failure_time).total_seconds()
        if time_since_failure > self.recovery_time:
            self.is_healthy = True
            self.failure_count = 0
            logger.info(f"🔄 [{self.provider_name}] Recovered from unhealthy state")
            return True
        
        return False
    
    def get_health_score(self) -> float:
        """Calculate health score (0.0 to 1.0)."""
        if self.success_count == 0 and self.failure_count == 0:
            return 1.0  # New provider, assume healthy
        
        total_requests = self.success_count + self.failure_count
        if total_requests == 0:
            return 1.0
        
        base_score = self.success_count / total_requests
        
        # Penalize for recent failures
        if not self.is_healthy:
            base_score *= 0.1
        
        return max(0.0, min(1.0, base_score))


class QueryClassifier:
    """Classifies queries to determine optimal AI provider using AI."""
    
    def __init__(self):
        self.classifier = MessageClassifier()
    
    async def classify_query(self, query: str, phone_number: str = None) -> str:
        """Classify query using the AI-powered message classifier."""
        try:
            result = await self.classifier.classify_message(query, phone_number)
            # Use the summary or a new query_type field if present
            # For now, map summary to query_type if possible
            if hasattr(result, 'query_type') and result.query_type:
                return result.query_type
            summary = (result.summary or '').lower()
            if 'simple' in summary or 'fact' in summary:
                return 'simple_factual'
            if 'complex' in summary or 'analysis' in summary:
                return 'complex_analysis'
            if 'reasoning' in summary or 'advice' in summary:
                return 'moderate_reasoning'
            if 'multilingual' in summary or 'non-english' in summary:
                return 'multilingual'
            return 'moderate_reasoning'  # Default fallback
        except Exception as e:
            logger.error(f"❌ [QUERY_CLASSIFIER] Classification failed: {e}")
            return 'moderate_reasoning'  # Safe fallback


class AIRouter:
    """Main AI routing service with cost optimization and smart fallback."""
    
    def __init__(self):
        self.providers: Dict[str, BaseAIProvider] = {}
        self.provider_health: Dict[str, ProviderHealth] = {}
        self.classifier = QueryClassifier()
        self.cost_tracker = CostTracker()
        
        self._initialize_providers()
    
    def _initialize_providers(self):
        """Initialize available AI providers."""
        
        # Initialize providers based on available API keys
        try:
            if settings.ai_provider.gemini_api_key:
                self.providers["gemini-flash"] = GeminiFlashProvider()
                self.provider_health["gemini-flash"] = ProviderHealth("gemini-flash")
                logger.info("✅ Gemini Flash provider initialized")
        except Exception as e:
            logger.warning(f"⚠️ Failed to initialize Gemini Flash: {e}")
        
        try:
            if settings.ai_provider.claude_api_key:
                self.providers["claude-sonnet"] = ClaudeSonnetProvider()
                self.provider_health["claude-sonnet"] = ProviderHealth("claude-sonnet")
                logger.info("✅ Claude Sonnet provider initialized")
        except Exception as e:
            logger.error(f"❌ Failed to initialize Claude Sonnet provider: {e}")
        
        try:
            if settings.ai_provider.openai_api_key:
                self.providers["gpt-4o"] = GPT4oProvider()
                self.provider_health["gpt-4o"] = ProviderHealth("gpt-4o")
                logger.info("✅ GPT-4o provider initialized")
        except Exception as e:
            logger.error(f"❌ Failed to initialize GPT-4o provider: {e}")
        
        if not self.providers:
            raise RuntimeError("No AI providers could be initialized")
        
        logger.info(f"🚀 AI Router initialized with providers: {list(self.providers.keys())}")
    
    def _get_healthy_providers(self) -> List[str]:
        """Get list of healthy providers sorted by health score."""
        healthy_providers = []
        
        for provider_name, health in self.provider_health.items():
            if health.should_retry():
                healthy_providers.append((provider_name, health.get_health_score()))
        
        # Sort by health score (highest first)
        healthy_providers.sort(key=lambda x: x[1], reverse=True)
        return [name for name, score in healthy_providers]
    
    async def select_provider(self, query: str, phone_number: str = None, context: Dict[str, Any] = None) -> str:
        """Select optimal AI provider based on AI-driven query analysis and health."""
        try:
            query_type = await self.classifier.classify_query(query, phone_number)
            healthy_providers = self._get_healthy_providers()
            
            if not healthy_providers:
                logger.error("❌ No healthy providers available")
                return list(self.providers.keys())[0]  # Return first available as last resort
            
            logger.info(f"🔍 [ROUTER] Query type: {query_type}, Healthy providers: {healthy_providers}")
            
            # Routing logic based on AI classification and health
            if query_type == "simple_factual":
                for provider in healthy_providers:
                    if provider == "gemini-flash":
                        return provider
            elif query_type == "multilingual":
                for provider in healthy_providers:
                    if provider == "claude-sonnet":
                        return provider
            elif query_type == "complex_analysis":
                for provider in healthy_providers:
                    if provider == "gpt-4o":
                        return provider
            
            # Fallback to best healthy provider
            return healthy_providers[0]
            
        except Exception as e:
            logger.error(f"❌ [ROUTER] Provider selection failed: {e}")
            healthy_providers = self._get_healthy_providers()
            return healthy_providers[0] if healthy_providers else list(self.providers.keys())[0]
    
    async def select_optimal_provider(
        self, 
        query: str, 
        phone_number: str = None, 
        context: Dict[str, Any] = None
    ) -> str:
        """Select optimal provider considering region and cost."""
        
        # Get region information
        region = regional_detector.detect_region(phone_number) if phone_number else Region.GLOBAL
        region_info = regional_detector.get_region_info(region)
        
        # Get query classification
        query_type = await self.classifier.classify_query(query, phone_number)
        
        # Get healthy providers
        healthy_providers = self._get_healthy_providers()
        
        logger.info(f"🌍 [ROUTER] Regional selection - Region: {region.value}, Query type: {query_type}")
        
        # Regional provider selection logic
        if region == Region.AFRICA:
            # Prefer Claude Sonnet for African users (better local knowledge)
            if "claude-sonnet" in healthy_providers:
                logger.info("🎯 [ROUTER] Selected Claude Sonnet for African region")
                return "claude-sonnet"
        
        elif region == Region.INDIA:
            # Prefer GPT-4o for Indian users (better English/technical)
            if "gpt-4o" in healthy_providers:
                logger.info("🎯 [ROUTER] Selected GPT-4o for Indian region")
                return "gpt-4o"
        
        # Fallback to cost-optimized selection
        return await self._select_cost_optimized_provider(
            query_type, healthy_providers, region_info
        )
    
    async def _select_cost_optimized_provider(
        self, 
        query_type: str, 
        healthy_providers: List[str],
        region_info: Dict[str, Any]
    ) -> str:
        """Select provider based on cost optimization."""
        
        # Cost-based provider ranking (USD per token)
        provider_costs = {
            "gemini-flash": 0.00005625,  # Cheapest
            "claude-sonnet": 0.0027,     # Medium
            "gpt-4o": 0.00225            # Most expensive
        }
        
        # Filter by query type requirements
        suitable_providers = []
        for provider in healthy_providers:
            if self._is_provider_suitable(query_type, provider):
                suitable_providers.append(provider)
        
        if not suitable_providers:
            suitable_providers = healthy_providers
        
        # Return cheapest suitable provider
        selected_provider = min(suitable_providers, key=lambda p: provider_costs.get(p, float('inf')))
        logger.info(f"💰 [ROUTER] Cost-optimized selection: {selected_provider}")
        return selected_provider
    
    def _is_provider_suitable(self, query_type: str, provider: str) -> bool:
        """Check if provider is suitable for query type."""
        if query_type == "multilingual":
            return provider in ["claude-sonnet", "gpt-4o"]
        elif query_type == "complex_analysis":
            return provider in ["gpt-4o", "claude-sonnet"]
        else:
            return True  # All providers suitable for simple queries
    
    async def process_with_regional_optimization(
        self, 
        query: str, 
        user_id: str, 
        phone_number: str = None, 
        context: Dict[str, Any] = None
    ) -> AIResponse:
        """Process query with regional optimization."""
        
        logger.info(f"🌍 [ROUTER] Starting regional query processing")
        
        # Select optimal provider with regional consideration
        provider_name = await self.select_optimal_provider(query, phone_number, context)
        provider = self.providers[provider_name]
        
        logger.info(f"🎯 [ROUTER] Regionally optimized provider: {provider_name}")
        
        # Check cost limits
        if not self.cost_tracker.can_afford_query(user_id, provider.cost_per_token):
            return AIResponse(
                content="",
                provider=provider_name,
                model="",
                cost=0.0,
                tokens_used=0,
                error="Query would exceed cost limits"
            )
        
        # Generate response
        try:
            response = await provider.generate_response(query, context)
            
            # Track success/failure
            if not response.error:
                self.provider_health[provider_name].record_success()
            self.cost_tracker.record_query_cost(user_id, response.cost)
            log_ai_query(query, provider_name, response.cost, response.latency_ms)
            logger.info(f"✅ [ROUTER] {provider_name} succeeded with regional optimization")
            return response
        except Exception as e:
            self.provider_health[provider_name].record_failure(str(e))
            logger.error(f"❌ [ROUTER] {provider_name} exception: {e}")
            return AIResponse(
                content="",
                provider=provider_name,
                model="",
                cost=0.0,
                tokens_used=0,
                error=f"Provider error: {str(e)}"
            )
    
    async def process_query(self, query: str, user_id: str, phone_number: str = None, context: Dict[str, Any] = None) -> AIResponse:
        """Process query with optimal provider selection."""
        
        # Select provider
        provider_name = await self.select_provider(query, phone_number, context)
        provider = self.providers[provider_name]
        
        logger.info(f"🎯 [ROUTER] Selected provider: {provider_name}")
        
        # Check cost limits
        if not self.cost_tracker.can_afford_query(user_id, provider.cost_per_token):
            return AIResponse(
                content="",
                provider=provider_name,
                model="",
                cost=0.0,
                tokens_used=0,
                error="Query would exceed cost limits"
            )
        
        # Generate response
        try:
            response = await provider.generate_response(query, context)
            
            # Track success/failure
            if not response.error:
                self.provider_health[provider_name].record_success()
            self.cost_tracker.record_query_cost(user_id, response.cost)
            log_ai_query(query, provider_name, response.cost, response.latency_ms)
            logger.info(f"✅ [ROUTER] {provider_name} succeeded")
            return response
        except Exception as e:
            self.provider_health[provider_name].record_failure(str(e))
            logger.error(f"❌ [ROUTER] {provider_name} exception: {e}")
            return AIResponse(
                content="",
                provider=provider_name,
                model="",
                cost=0.0,
                tokens_used=0,
                error=f"Provider error: {str(e)}"
            )
    
    async def process_with_fallback(self, query: str, user_id: str, phone_number: str = None, context: Dict[str, Any] = None) -> AIResponse:
        """Process query with intelligent fallback to other providers."""
        
        logger.info(f"🚀 [ROUTER] Starting query processing with fallback")
        
        # Get all healthy providers
        healthy_providers = self._get_healthy_providers()
        
        if not healthy_providers:
            logger.error("❌ [ROUTER] No healthy providers available")
            return AIResponse(
                content="",
                provider="",
                model="",
                cost=0.0,
                tokens_used=0,
                error="All AI providers are currently unavailable"
            )
        
        # Try each healthy provider in order
        for provider_name in healthy_providers:
            logger.info(f"🔄 [ROUTER] Attempting provider: {provider_name}")
            provider = self.providers[provider_name]
            # Check cost limits
            if not self.cost_tracker.can_afford_query(user_id, provider.cost_per_token):
                logger.warning(f"⚠️ [ROUTER] {provider_name} exceeds cost limits, skipping")
                continue
            try:
                response = await provider.generate_response(query, context)
                if not response.error:
                    # Success!
                    self.provider_health[provider_name].record_success()
                    self.cost_tracker.record_query_cost(user_id, response.cost)
                    log_ai_query(query, provider_name, response.cost, response.latency_ms)
                    logger.info(f"✅ [ROUTER] {provider_name} succeeded on attempt")
                    return response
                else:
                    # Provider failed
                    self.provider_health[provider_name].record_failure(response.error)
                    logger.warning(f"⚠️ [ROUTER] {provider_name} failed: {response.error}")
            except Exception as e:
                # Provider exception
                self.provider_health[provider_name].record_failure(str(e))
                logger.error(f"❌ [ROUTER] {provider_name} exception: {e}")
        
        # All providers failed
        logger.error("❌ [ROUTER] All AI providers failed for query")
        return AIResponse(
            content="",
            provider="",
            model="",
            cost=0.0,
            tokens_used=0,
            error="All AI providers are currently experiencing issues. Please try again in a few moments."
        )
    
    def get_available_providers(self) -> List[str]:
        """Get list of available providers."""
        return list(self.providers.keys())
    
    def get_provider_costs(self) -> Dict[str, float]:
        """Get cost mapping for all providers."""
        return {name: provider.cost_per_query for name, provider in self.providers.items()}
    
    def get_provider_health_status(self) -> Dict[str, Dict[str, Any]]:
        """Get health status of all providers."""
        status = {}
        for provider_name, health in self.provider_health.items():
            status[provider_name] = {
                "is_healthy": health.is_healthy,
                "health_score": health.get_health_score(),
                "success_count": health.success_count,
                "failure_count": health.failure_count,
                "last_success": health.last_success_time.isoformat() if health.last_success_time else None,
                "last_failure": health.last_failure_time.isoformat() if health.last_failure_time else None
            }
        return status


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