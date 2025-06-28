"""
Cost and usage tracking service for AI, memory, and SMS operations.
Provides real-time cost estimation and tracking for compliance and billing.
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from enum import Enum

from ..core.config import settings
from ..core.logging import logger
from ..models.base import BaseModelWithId, PyObjectId, Field
from ..models.analytics import CostEntry, UsageMetrics, CostEvent, UserCostLimit
from motor.motor_asyncio import AsyncIOMotorClient
import redis.asyncio as redis


class CostType(str, Enum):
    """Types of costs that can be tracked."""
    AI_QUERY = "ai_query"
    SMS_SEND = "sms_send"
    SMS_RECEIVE = "sms_receive"
    MEMORY_STORAGE = "memory_storage"
    MEMORY_RETRIEVAL = "memory_retrieval"
    API_CALL = "api_call"


class CostTracker:
    """Real-time cost tracking and estimation service."""
    
    def __init__(self):
        """Initialize cost tracker with pricing configuration."""
        self.initialized = False
        
        # Budget and limits
        self.daily_budget_usd = 50.0
        self.user_daily_limit_usd = 5.0
        self.emergency_threshold_usd = 45.0
        
        self.pricing = {
            # AI Provider costs per 1K tokens
            "gemini-flash": {"input": 0.075, "output": 0.30},
            "claude-haiku": {"input": 0.25, "output": 1.25},
            "gpt-4o-mini": {"input": 0.15, "output": 0.60},
            
            # SMS costs per message
            "sms_send": 0.02,  # $0.02 per SMS
            "sms_receive": 0.00,  # Free to receive
            
            # Memory costs per MB per day
            "memory_storage": 0.001,  # $0.001 per MB per day
            "memory_retrieval": 0.0001,  # $0.0001 per retrieval
        }
        
        # Provider-specific costs
        self.ai_provider_costs = {
            "gemini-flash": {"cost_per_query": 0.05},
            "claude-haiku": {"cost_per_query": 0.10},
            "gpt-4o-mini": {"cost_per_query": 0.08}
        }
        
        self.sms_provider_costs = {
            "africas_talking": {"cost_per_sms": 0.02},
            "twilio": {"cost_per_sms": 0.025}
        }
        
        # Real-time usage tracking
        self.daily_usage = {
            "ai_queries": 0,
            "sms_sent": 0,
            "sms_received": 0,
            "memory_operations": 0,
            "total_cost": 0.0
        }
        
        # User-specific limits and costs
        self.user_limits = {
            "daily_queries": 100,
            "daily_cost": 10.0,
            "monthly_cost": 50.0
        }
        
        self.mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
        self.db = self.mongo_client.sms_ai_service
        self.cost_events_collection = self.db.cost_events
        self.user_limits_collection = self.db.user_cost_limits
        self.redis = redis.from_url(settings.database.redis_url, decode_responses=True)
    
    async def initialize(self):
        """Initialize the cost tracker service."""
        logger.info("Initializing cost tracker service")
        self.initialized = True
        logger.info("Cost tracker service initialized")
    
    async def estimate_ai_cost(
        self, 
        provider: str, 
        input_tokens: int, 
        output_tokens: int = 0
    ) -> float:
        """Estimate cost for AI query."""
        if provider not in self.pricing:
            logger.warning(f"Unknown AI provider: {provider}")
            return 0.0
        
        provider_pricing = self.pricing[provider]
        input_cost = (input_tokens / 1000) * provider_pricing["input"]
        output_cost = (output_tokens / 1000) * provider_pricing["output"]
        
        total_cost = input_cost + output_cost
        logger.info(f"AI cost estimate: {total_cost:.4f} for {provider}")
        return total_cost
    
    async def estimate_sms_cost(self, direction: str, message_count: int = 1) -> float:
        """Estimate cost for SMS operations."""
        if direction == "outbound":
            cost = self.pricing["sms_send"] * message_count
        else:
            cost = self.pricing["sms_receive"] * message_count
        
        logger.info(f"SMS cost estimate: {cost:.4f} for {direction}")
        return cost
    
    async def estimate_memory_cost(
        self, 
        operation: str, 
        data_size_mb: float = 0.1
    ) -> float:
        """Estimate cost for memory operations."""
        if operation == "storage":
            cost = self.pricing["memory_storage"] * data_size_mb
        elif operation == "retrieval":
            cost = self.pricing["memory_retrieval"]
        else:
            cost = 0.0
        
        logger.info(f"Memory cost estimate: {cost:.6f} for {operation}")
        return cost
    
    async def get_user_limit(self, user_id: str) -> UserCostLimit:
        # Try Redis first
        key = f"user_limit:{user_id}"
        cached = await self.redis.get(key)
        if cached:
            import json
            return UserCostLimit(**json.loads(cached))
        # Fallback to MongoDB
        doc = await self.user_limits_collection.find_one({"user_id": user_id})
        if doc:
            limit = UserCostLimit(**doc)
            await self.redis.set(key, limit.json(), ex=3600)  # cache for 1 hour
            return limit
        # Default limit if not set
        limit = UserCostLimit(user_id=user_id)
        await self.user_limits_collection.insert_one(limit.dict(by_alias=True))
        await self.redis.set(key, limit.json(), ex=3600)
        return limit

    async def set_user_limit(self, user_id: str, daily_limit: float, monthly_limit: float, is_active: bool = True):
        limit = UserCostLimit(user_id=user_id, daily_limit=daily_limit, monthly_limit=monthly_limit, is_active=is_active)
        await self.user_limits_collection.update_one(
            {"user_id": user_id},
            {"$set": limit.dict(exclude={"id", "created_at"}, by_alias=True)},
            upsert=True
        )
        await self.redis.set(f"user_limit:{user_id}", limit.json(), ex=3600)

    async def get_user_usage(self, user_id: str, period: str) -> float:
        # period: 'daily' or 'monthly'
        now = datetime.now(timezone.utc)
        if period == 'daily':
            key = f"user_usage:{user_id}:{now.strftime('%Y%m%d')}"
        else:
            key = f"user_usage:{user_id}:{now.strftime('%Y%m')}"
        usage = await self.redis.get(key)
        return float(usage) if usage else 0.0

    async def increment_user_usage(self, user_id: str, amount: float, period: str):
        now = datetime.now(timezone.utc)
        if period == 'daily':
            key = f"user_usage:{user_id}:{now.strftime('%Y%m%d')}"
            expire = 60*60*24*2  # 2 days
        else:
            key = f"user_usage:{user_id}:{now.strftime('%Y%m')}"
            expire = 60*60*24*32  # 32 days
        await self.redis.incrbyfloat(key, amount)
        await self.redis.expire(key, expire)

    async def can_user_afford_query(self, user_id: str, estimated_cost: float) -> bool:
        # Get user limits
        limit = await self.get_user_limit(user_id)
        if not limit.is_active:
            return True
        # Get usage
        daily_usage = await self.get_user_usage(user_id, 'daily')
        monthly_usage = await self.get_user_usage(user_id, 'monthly')
        # Enforce limits
        if (daily_usage + estimated_cost) > limit.daily_limit:
            logger.warning(f"User {user_id} exceeded daily limit: {daily_usage + estimated_cost} > {limit.daily_limit}")
            return False
        if (monthly_usage + estimated_cost) > limit.monthly_limit:
            logger.warning(f"User {user_id} exceeded monthly limit: {monthly_usage + estimated_cost} > {limit.monthly_limit}")
            return False
        return True
    
    async def can_afford_query(self, user_id: str, cost_per_query: float) -> bool:
        """Check if user can afford a query (legacy method)."""
        return await self.can_user_afford_query(user_id, cost_per_query)
    
    async def record_ai_cost(
        self, 
        user_id: str, 
        provider: str, 
        tokens: int, 
        cost: float, 
        query_type: str = "general"
    ):
        """Record AI query cost."""
        await self.track_cost(
            user_id=user_id,
            cost_type=CostType.AI_QUERY,
            amount=cost,
            metadata={
                "provider": provider,
                "tokens": tokens,
                "query_type": query_type
            }
        )
    
    async def record_sms_cost(
        self, 
        user_id: str, 
        provider: str, 
        message_count: int, 
        cost: float, 
        phone_number: str
    ):
        """Record SMS cost."""
        await self.track_cost(
            user_id=user_id,
            cost_type=CostType.SMS_SEND,
            amount=cost,
            metadata={
                "provider": provider,
                "message_count": message_count,
                "phone_number": phone_number
            }
        )
    
    async def record_query_cost(self, user_id: str, cost: float):
        """Record query cost (legacy method)."""
        await self.track_cost(
            user_id=user_id,
            cost_type=CostType.AI_QUERY,
            amount=cost
        )
    
    async def track_cost(
        self,
        user_id: str,
        cost_type: CostType,
        amount: float,
        metadata: Optional[Dict[str, Any]] = None
    ) -> CostEntry:
        """Track a cost entry and log to MongoDB."""
        cost_entry = CostEntry(
            user_id=user_id,
            cost_type=cost_type.value,
            amount=amount,
            timestamp=datetime.now(timezone.utc),
            metadata=metadata or {}
        )
        
        # Update daily usage
        self.daily_usage["total_cost"] += amount
        
        if cost_type == CostType.AI_QUERY:
            self.daily_usage["ai_queries"] += 1
        elif cost_type in [CostType.SMS_SEND, CostType.SMS_RECEIVE]:
            if cost_type == CostType.SMS_SEND:
                self.daily_usage["sms_sent"] += 1
            else:
                self.daily_usage["sms_received"] += 1
        elif cost_type in [CostType.MEMORY_STORAGE, CostType.MEMORY_RETRIEVAL]:
            self.daily_usage["memory_operations"] += 1
        
        logger.info(f"Tracked cost: {amount:.4f} for {cost_type.value}")
        
        # Increment usage in Redis
        await self.increment_user_usage(user_id, amount, 'daily')
        await self.increment_user_usage(user_id, amount, 'monthly')
        
        # Log to MongoDB
        event = CostEvent(
            user_id=user_id,
            event_type=cost_type.value,
            amount=amount,
            provider=metadata.get("provider") if metadata else None,
            metadata=metadata or {},
            timestamp=datetime.now(timezone.utc)
        )
        try:
            await self.cost_events_collection.insert_one(event.dict(by_alias=True))
            logger.info(f"Logged cost event to MongoDB: {event.event_type} ${event.amount:.4f} for user {user_id}")
        except Exception as e:
            logger.error(f"Failed to log cost event to MongoDB: {e}")
        
        return cost_entry
    
    async def check_user_limits(self, user_id: str, estimated_cost: float) -> Dict[str, Any]:
        """Check if user has exceeded limits."""
        # TODO: Implement user-specific limit checking from database
        # For now, return basic limits
        return {
            "within_limits": True,
            "daily_queries_remaining": self.user_limits["daily_queries"] - self.daily_usage["ai_queries"],
            "daily_cost_remaining": self.user_limits["daily_cost"] - self.daily_usage["total_cost"],
            "estimated_cost": estimated_cost
        }
    
    async def get_usage_metrics(self, user_id: Optional[str] = None) -> UsageMetrics:
        """Get current usage metrics."""
        return UsageMetrics(
            total_queries=self.daily_usage["ai_queries"],
            total_sms_sent=self.daily_usage["sms_sent"],
            total_sms_received=self.daily_usage["sms_received"],
            total_memory_operations=self.daily_usage["memory_operations"],
            total_cost=self.daily_usage["total_cost"],
            timestamp=datetime.now(timezone.utc)
        )
    
    async def get_daily_usage_summary(self) -> Dict[str, Any]:
        """Get daily usage summary for admin dashboard."""
        return {
            "total_queries": self.daily_usage["ai_queries"],
            "total_sms_sent": self.daily_usage["sms_sent"],
            "total_sms_received": self.daily_usage["sms_received"],
            "total_cost": self.daily_usage["total_cost"],
            "budget_remaining": self.daily_budget_usd - self.daily_usage["total_cost"]
        }
    
    async def get_cost_breakdown(self, period_days: int = 7) -> Dict[str, Any]:
        """Get cost breakdown for the specified period."""
        # TODO: Implement database query for historical data
        return {
            "period_days": period_days,
            "total_cost": self.daily_usage["total_cost"],
            "ai_costs": self.daily_usage["ai_queries"] * 0.05,  # Rough estimate
            "sms_costs": self.daily_usage["sms_sent"] * 0.02,
            "memory_costs": self.daily_usage["memory_operations"] * 0.001
        }
    
    async def get_daily_cost(self) -> float:
        """Get today's total cost."""
        return self.daily_usage["total_cost"]
    
    async def get_daily_cost_trends(self, period_days: int = 7) -> List[Dict[str, Any]]:
        """Get daily cost trends for the specified period."""
        # TODO: Implement database query for historical trends
        return [{"date": datetime.now().strftime("%Y-%m-%d"), "cost": self.daily_usage["total_cost"]}]
    
    async def get_provider_cost_comparison(self, period_days: int = 7) -> Dict[str, Any]:
        """Get cost comparison across providers."""
        # TODO: Implement database query for provider-specific costs
        return {
            "gemini-flash": self.daily_usage["ai_queries"] * 0.05,
            "claude-haiku": 0.0,
            "gpt-4o-mini": 0.0
        }
    
    async def cleanup_old_records(self) -> Dict[str, Any]:
        """Clean up old cost records (for data retention compliance)."""
        # TODO: Implement cleanup of old records from database
        logger.info("Cost records cleanup completed")
        return {"cleaned_records": 0, "retention_days": 30}
    
    async def reset_daily_usage(self):
        """Reset daily usage counters (called by scheduler)."""
        self.daily_usage = {
            "ai_queries": 0,
            "sms_sent": 0,
            "sms_received": 0,
            "memory_operations": 0,
            "total_cost": 0.0
        }
        logger.info("Daily usage counters reset")


# Global cost tracker instance
cost_tracker = CostTracker()
