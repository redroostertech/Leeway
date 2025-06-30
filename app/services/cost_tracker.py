# MOVED: This file is now located at app/services/payments/cost_tracker.py
"""
Cost and usage tracking service for AI, memory, and SMS operations.
Provides real-time cost estimation and tracking for compliance and billing.
"""

import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, List, Union
from dataclasses import dataclass
from enum import Enum
import json
import redis.asyncio as redis
from motor.motor_asyncio import AsyncIOMotorClient
from app.core.config import settings
from app.core.logging import logger
from app.models.analytics import CostEntry, UsageMetrics, CostEvent, UserCostLimit
from app.services.credit_calculator import credit_calculator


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
            return UserCostLimit(**json.loads(cached))
        # Fallback to MongoDB
        doc = await self.user_limits_collection.find_one({"user_id": user_id})
        if doc:
            limit = UserCostLimit(**doc)
            await self.redis.set(key, limit.json(), ex=3600)  # cache for 1 hour
            return limit
        # Default limit if not set
        limit = UserCostLimit(
            user_id=user_id,
            daily_credits=settings.ai_provider.free_credits_per_day,
            monthly_credits=settings.ai_provider.free_credits_per_day * 30,
            daily_limit_usd=settings.ai_provider.free_credits_per_day * settings.ai_provider.credit_cost_usd,
            monthly_limit_usd=settings.ai_provider.free_credits_per_day * 30 * settings.ai_provider.credit_cost_usd
        )
        await self.user_limits_collection.insert_one(limit.dict(by_alias=True))
        await self.redis.set(key, limit.json(), ex=3600)
        return limit

    async def set_user_limit(self, user_id: str, daily_credits: int, monthly_credits: int, is_active: bool = True):
        # Calculate USD equivalents
        daily_limit_usd = daily_credits * settings.ai_provider.credit_cost_usd
        monthly_limit_usd = monthly_credits * settings.ai_provider.credit_cost_usd
        
        limit = UserCostLimit(
            user_id=user_id, 
            daily_credits=daily_credits, 
            monthly_credits=monthly_credits,
            daily_limit_usd=daily_limit_usd,
            monthly_limit_usd=monthly_limit_usd,
            is_active=is_active
        )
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
        if (daily_usage + estimated_cost) > limit.daily_limit_usd:
            logger.warning(f"User {user_id} exceeded daily limit: {daily_usage + estimated_cost} > {limit.daily_limit_usd}")
            return False
        if (monthly_usage + estimated_cost) > limit.monthly_limit_usd:
            logger.warning(f"User {user_id} exceeded monthly limit: {monthly_usage + estimated_cost} > {limit.monthly_limit_usd}")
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
        # Get user limits from database
        user_limit = await self.get_user_limit(user_id)
        
        # Get current usage from Redis
        daily_usage = await self.get_user_usage(user_id, 'daily')
        monthly_usage = await self.get_user_usage(user_id, 'monthly')
        
        # Calculate remaining limits
        daily_remaining = max(0, user_limit.daily_limit_usd - daily_usage)
        monthly_remaining = max(0, user_limit.monthly_limit_usd - monthly_usage)
        
        # Check if within limits
        within_daily = (daily_usage + estimated_cost) <= user_limit.daily_limit_usd
        within_monthly = (monthly_usage + estimated_cost) <= user_limit.monthly_limit_usd
        within_limits = within_daily and within_monthly and user_limit.is_active
        
        return {
            "within_limits": within_limits,
            "daily_usage": daily_usage,
            "daily_limit": user_limit.daily_limit_usd,
            "daily_remaining": daily_remaining,
            "monthly_usage": monthly_usage,
            "monthly_limit": user_limit.monthly_limit_usd,
            "monthly_remaining": monthly_remaining,
            "estimated_cost": estimated_cost,
            "limit_active": user_limit.is_active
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
        # Calculate date range
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=period_days)
        
        # Aggregate cost events by type and provider
        pipeline = [
            {
                "$match": {
                    "timestamp": {"$gte": start_date, "$lte": end_date}
                }
            },
            {
                "$group": {
                    "_id": {
                        "event_type": "$event_type",
                        "provider": "$provider"
                    },
                    "total_cost": {"$sum": "$amount"},
                    "count": {"$sum": 1}
                }
            },
            {
                "$group": {
                    "_id": "$_id.event_type",
                    "providers": {
                        "$push": {
                            "provider": "$_id.provider",
                            "cost": "$total_cost",
                            "count": "$count"
                        }
                    },
                    "total_cost": {"$sum": "$total_cost"},
                    "total_count": {"$sum": "$count"}
                }
            }
        ]
        
        try:
            results = await self.cost_events_collection.aggregate(pipeline).to_list(None)
            
            # Format results
            breakdown = {
                "period_days": period_days,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "total_cost": 0.0,
                "by_type": {},
                "by_provider": {}
            }
            
            for result in results:
                event_type = result["_id"]
                total_cost = result["total_cost"]
                breakdown["total_cost"] += total_cost
                breakdown["by_type"][event_type] = {
                    "total_cost": total_cost,
                    "count": result["total_count"],
                    "providers": result["providers"]
                }
                
                # Aggregate by provider
                for provider_info in result["providers"]:
                    provider = provider_info["provider"] or "unknown"
                    if provider not in breakdown["by_provider"]:
                        breakdown["by_provider"][provider] = {"total_cost": 0.0, "count": 0}
                    breakdown["by_provider"][provider]["total_cost"] += provider_info["cost"]
                    breakdown["by_provider"][provider]["count"] += provider_info["count"]
            
            return breakdown
            
        except Exception as e:
            logger.error(f"Failed to get cost breakdown: {e}")
            return {
                "period_days": period_days,
                "total_cost": self.daily_usage["total_cost"],
                "error": str(e)
            }
    
    async def get_daily_cost(self) -> float:
        """Get today's total cost."""
        return self.daily_usage["total_cost"]
    
    async def get_daily_cost_trends(self, period_days: int = 7) -> List[Dict[str, Any]]:
        """Get daily cost trends for the specified period."""
        # Calculate date range
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=period_days)
        
        # Aggregate cost events by date
        pipeline = [
            {
                "$match": {
                    "timestamp": {"$gte": start_date, "$lte": end_date}
                }
            },
            {
                "$group": {
                    "_id": {
                        "year": {"$year": "$timestamp"},
                        "month": {"$month": "$timestamp"},
                        "day": {"$dayOfMonth": "$timestamp"}
                    },
                    "total_cost": {"$sum": "$amount"},
                    "count": {"$sum": 1},
                    "by_type": {
                        "$push": {
                            "event_type": "$event_type",
                            "amount": "$amount"
                        }
                    }
                }
            },
            {
                "$sort": {"_id": 1}
            }
        ]
        
        try:
            results = await self.cost_events_collection.aggregate(pipeline).to_list(None)
            
            trends = []
            for result in results:
                date_obj = datetime(
                    result["_id"]["year"],
                    result["_id"]["month"],
                    result["_id"]["day"],
                    tzinfo=timezone.utc
                )
                
                # Group by event type for this date
                type_breakdown = {}
                for event in result["by_type"]:
                    event_type = event["event_type"]
                    if event_type not in type_breakdown:
                        type_breakdown[event_type] = 0.0
                    type_breakdown[event_type] += event["amount"]
                
                trends.append({
                    "date": date_obj.strftime("%Y-%m-%d"),
                    "cost": result["total_cost"],
                    "count": result["count"],
                    "by_type": type_breakdown
                })
            
            return trends
            
        except Exception as e:
            logger.error(f"Failed to get daily cost trends: {e}")
            return [{"date": datetime.now().strftime("%Y-%m-%d"), "cost": self.daily_usage["total_cost"]}]
    
    async def get_provider_cost_comparison(self, period_days: int = 7) -> Dict[str, Any]:
        """Get cost comparison across providers."""
        # Calculate date range
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=period_days)
        
        # Aggregate cost events by provider
        pipeline = [
            {
                "$match": {
                    "timestamp": {"$gte": start_date, "$lte": end_date},
                    "provider": {"$exists": True, "$ne": None}
                }
            },
            {
                "$group": {
                    "_id": {
                        "provider": "$provider",
                        "event_type": "$event_type"
                    },
                    "total_cost": {"$sum": "$amount"},
                    "count": {"$sum": 1},
                    "avg_cost": {"$avg": "$amount"}
                }
            },
            {
                "$group": {
                    "_id": "$_id.provider",
                    "event_types": {
                        "$push": {
                            "event_type": "$_id.event_type",
                            "total_cost": "$total_cost",
                            "count": "$count",
                            "avg_cost": "$avg_cost"
                        }
                    },
                    "total_cost": {"$sum": "$total_cost"},
                    "total_count": {"$sum": "$count"}
                }
            },
            {
                "$sort": {"total_cost": -1}
            }
        ]
        
        try:
            results = await self.cost_events_collection.aggregate(pipeline).to_list(None)
            
            comparison = {
                "period_days": period_days,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "providers": {},
                "summary": {
                    "total_cost": 0.0,
                    "total_count": 0,
                    "provider_count": len(results)
                }
            }
            
            for result in results:
                provider = result["_id"]
                total_cost = result["total_cost"]
                comparison["summary"]["total_cost"] += total_cost
                comparison["summary"]["total_count"] += result["total_count"]
                
                comparison["providers"][provider] = {
                    "total_cost": total_cost,
                    "total_count": result["total_count"],
                    "avg_cost_per_event": total_cost / result["total_count"] if result["total_count"] > 0 else 0,
                    "event_types": result["event_types"]
                }
            
            return comparison
            
        except Exception as e:
            logger.error(f"Failed to get provider cost comparison: {e}")
            return {
                "gemini-flash": self.daily_usage["ai_queries"] * 0.05,
                "claude-haiku": 0.0,
                "gpt-4o-mini": 0.0,
                "error": str(e)
            }
    
    async def get_user_cost_history(self, user_id: str, period_days: int = 30) -> List[Dict[str, Any]]:
        """Get detailed cost history for a specific user."""
        # Calculate date range
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=period_days)
        
        # Query cost events for the user
        pipeline = [
            {
                "$match": {
                    "user_id": user_id,
                    "timestamp": {"$gte": start_date, "$lte": end_date}
                }
            },
            {
                "$group": {
                    "_id": {
                        "year": {"$year": "$timestamp"},
                        "month": {"$month": "$timestamp"},
                        "day": {"$dayOfMonth": "$timestamp"}
                    },
                    "events": {
                        "$push": {
                            "event_type": "$event_type",
                            "amount": "$amount",
                            "provider": "$provider",
                            "metadata": "$metadata",
                            "timestamp": "$timestamp"
                        }
                    },
                    "total_cost": {"$sum": "$amount"},
                    "count": {"$sum": 1}
                }
            },
            {
                "$sort": {"_id": 1}
            }
        ]
        
        try:
            results = await self.cost_events_collection.aggregate(pipeline).to_list(None)
            
            history = []
            for result in results:
                date_obj = datetime(
                    result["_id"]["year"],
                    result["_id"]["month"],
                    result["_id"]["day"],
                    tzinfo=timezone.utc
                )
                
                # Group events by type for this date
                type_breakdown = {}
                for event in result["events"]:
                    event_type = event["event_type"]
                    if event_type not in type_breakdown:
                        type_breakdown[event_type] = {
                            "cost": 0.0,
                            "count": 0,
                            "providers": {}
                        }
                    type_breakdown[event_type]["cost"] += event["amount"]
                    type_breakdown[event_type]["count"] += 1
                    
                    # Track provider costs
                    provider = event["provider"] or "unknown"
                    if provider not in type_breakdown[event_type]["providers"]:
                        type_breakdown[event_type]["providers"][provider] = 0.0
                    type_breakdown[event_type]["providers"][provider] += event["amount"]
                
                history.append({
                    "date": date_obj.strftime("%Y-%m-%d"),
                    "total_cost": result["total_cost"],
                    "total_count": result["count"],
                    "by_type": type_breakdown,
                    "events": result["events"]  # Include detailed events for debugging
                })
            
            return history
            
        except Exception as e:
            logger.error(f"Failed to get user cost history: {e}")
            return []
    
    async def get_user_cost_limits_status(self, user_id: str) -> Dict[str, Any]:
        """Get current status of user's cost limits and usage."""
        # Get user limits
        user_limit = await self.get_user_limit(user_id)
        
        # Get current usage
        daily_usage = await self.get_user_usage(user_id, 'daily')
        monthly_usage = await self.get_user_usage(user_id, 'monthly')
        
        # Calculate percentages
        daily_percentage = (daily_usage / user_limit.daily_limit_usd * 100) if user_limit.daily_limit_usd > 0 else 0
        monthly_percentage = (monthly_usage / user_limit.monthly_limit_usd * 100) if user_limit.monthly_limit_usd > 0 else 0
        
        # Get recent cost history for projections
        recent_history = await self.get_user_cost_history(user_id, period_days=7)
        avg_daily_cost = sum(day["total_cost"] for day in recent_history) / len(recent_history) if recent_history else 0
        
        # Calculate projections
        days_remaining_in_month = (datetime.now(timezone.utc).replace(day=1) + timedelta(days=32)).replace(day=1) - datetime.now(timezone.utc)
        days_remaining_in_month = days_remaining_in_month.days
        
        projected_monthly_cost = monthly_usage + (avg_daily_cost * days_remaining_in_month)
        projected_monthly_percentage = (projected_monthly_cost / user_limit.monthly_limit_usd * 100) if user_limit.monthly_limit_usd > 0 else 0
        
        return {
            "user_id": user_id,
            "limits": {
                "daily_limit": user_limit.daily_limit_usd,
                "monthly_limit": user_limit.monthly_limit_usd,
                "is_active": user_limit.is_active
            },
            "current_usage": {
                "daily_usage": daily_usage,
                "monthly_usage": monthly_usage,
                "daily_remaining": max(0, user_limit.daily_limit_usd - daily_usage),
                "monthly_remaining": max(0, user_limit.monthly_limit_usd - monthly_usage)
            },
            "percentages": {
                "daily_percentage": min(100, daily_percentage),
                "monthly_percentage": min(100, monthly_percentage)
            },
            "projections": {
                "avg_daily_cost": avg_daily_cost,
                "projected_monthly_cost": projected_monthly_cost,
                "projected_monthly_percentage": min(100, projected_monthly_percentage),
                "days_remaining_in_month": days_remaining_in_month
            },
            "status": {
                "daily_limit_exceeded": daily_usage > user_limit.daily_limit_usd,
                "monthly_limit_exceeded": monthly_usage > user_limit.monthly_limit_usd,
                "projected_limit_exceeded": projected_monthly_cost > user_limit.monthly_limit_usd,
                "limit_active": user_limit.is_active
            }
        }
    
    async def cleanup_old_records(self) -> Dict[str, Any]:
        """Clean up old cost records (for data retention compliance)."""
        # Define retention periods (in days)
        retention_periods = {
            "cost_events": 90,  # Keep cost events for 90 days
            "user_limits": 365,  # Keep user limits for 1 year
        }
        
        cleanup_stats = {
            "cleaned_records": 0,
            "retention_days": retention_periods,
            "details": {}
        }
        
        try:
            # Clean up old cost events
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=retention_periods["cost_events"])
            result = await self.cost_events_collection.delete_many({
                "timestamp": {"$lt": cutoff_date}
            })
            cleanup_stats["details"]["cost_events"] = {
                "deleted_count": result.deleted_count,
                "cutoff_date": cutoff_date.isoformat()
            }
            cleanup_stats["cleaned_records"] += result.deleted_count
            
            # Clean up old user limits (keep for longer)
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=retention_periods["user_limits"])
            result = await self.user_limits_collection.delete_many({
                "last_updated": {"$lt": cutoff_date}
            })
            cleanup_stats["details"]["user_limits"] = {
                "deleted_count": result.deleted_count,
                "cutoff_date": cutoff_date.isoformat()
            }
            cleanup_stats["cleaned_records"] += result.deleted_count
            
            logger.info(f"Cost records cleanup completed: {cleanup_stats['cleaned_records']} records deleted")
            return cleanup_stats
            
        except Exception as e:
            logger.error(f"Failed to cleanup old records: {e}")
            return {
                "cleaned_records": 0,
                "retention_days": retention_periods,
                "error": str(e)
            }
    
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

    async def get_user_credits_usage(self, user_id: str, period: str) -> int:
        # period: 'daily' or 'monthly'
        now = datetime.now(timezone.utc)
        if period == 'daily':
            key = f"user_credits:{user_id}:{now.strftime('%Y%m%d')}"
        else:
            key = f"user_credits:{user_id}:{now.strftime('%Y%m')}"
        usage = await self.redis.get(key)
        return int(usage) if usage else 0

    async def increment_user_credits_usage(self, user_id: str, credits: int, period: str):
        now = datetime.now(timezone.utc)
        if period == 'daily':
            key = f"user_credits:{user_id}:{now.strftime('%Y%m%d')}"
            expire = 60*60*24*2  # 2 days
        else:
            key = f"user_credits:{user_id}:{now.strftime('%Y%m')}"
            expire = 60*60*24*32  # 32 days
        await self.redis.incr(key, credits)
        await self.redis.expire(key, expire)

    async def can_user_afford_credits(self, user_id: str, credits_needed: int) -> bool:
        # Get user limits
        limit = await self.get_user_limit(user_id)
        if not limit.is_active:
            return True
        # Get usage
        daily_usage = await self.get_user_credits_usage(user_id, 'daily')
        monthly_usage = await self.get_user_credits_usage(user_id, 'monthly')
        # Enforce limits
        if (daily_usage + credits_needed) > limit.daily_credits:
            logger.warning(f"User {user_id} exceeded daily credit limit: {daily_usage + credits_needed} > {limit.daily_credits}")
            return False
        if (monthly_usage + credits_needed) > limit.monthly_credits:
            logger.warning(f"User {user_id} exceeded monthly credit limit: {monthly_usage + credits_needed} > {limit.monthly_credits}")
            return False
        return True

    async def check_user_credit_limits(self, user_id: str, credits_needed: int) -> Dict[str, Any]:
        """Check if user has exceeded credit limits."""
        # Get user limits from database
        user_limit = await self.get_user_limit(user_id)
        
        # Get current usage from Redis
        daily_usage = await self.get_user_credits_usage(user_id, 'daily')
        monthly_usage = await self.get_user_credits_usage(user_id, 'monthly')
        
        # Calculate remaining credits
        daily_remaining = max(0, user_limit.daily_credits - daily_usage)
        monthly_remaining = max(0, user_limit.monthly_credits - monthly_usage)
        
        # Check if within limits
        within_daily = (daily_usage + credits_needed) <= user_limit.daily_credits
        within_monthly = (monthly_usage + credits_needed) <= user_limit.monthly_credits
        within_limits = within_daily and within_monthly and user_limit.is_active
        
        return {
            "within_limits": within_limits,
            "daily_usage": daily_usage,
            "daily_credits": user_limit.daily_credits,
            "daily_remaining": daily_remaining,
            "monthly_usage": monthly_usage,
            "monthly_credits": user_limit.monthly_credits,
            "monthly_remaining": monthly_remaining,
            "credits_needed": credits_needed,
            "limit_active": user_limit.is_active
        }

    async def track_credits(
        self,
        user_id: str,
        credits_used: int,
        cost_type: CostType,
        metadata: Optional[Dict[str, Any]] = None
    ) -> CostEntry:
        """Track credit usage and log to MongoDB."""
        # Calculate USD equivalent for internal tracking
        usd_amount = credits_used * settings.ai_provider.credit_cost_usd
        
        cost_entry = CostEntry(
            user_id=user_id,
            cost_type=cost_type.value,
            amount=usd_amount,
            timestamp=datetime.now(timezone.utc),
            metadata={
                **(metadata or {}),
                "credits_used": credits_used,
                "credit_cost_usd": settings.ai_provider.credit_cost_usd
            }
        )
        
        # Update daily usage
        self.daily_usage["total_cost"] += usd_amount
        
        if cost_type == CostType.AI_QUERY:
            self.daily_usage["ai_queries"] += 1
        elif cost_type in [CostType.SMS_SEND, CostType.SMS_RECEIVE]:
            if cost_type == CostType.SMS_SEND:
                self.daily_usage["sms_sent"] += 1
            else:
                self.daily_usage["sms_received"] += 1
        elif cost_type in [CostType.MEMORY_STORAGE, CostType.MEMORY_RETRIEVAL]:
            self.daily_usage["memory_operations"] += 1
        
        logger.info(f"Tracked credits: {credits_used} credits (${usd_amount:.4f}) for {cost_type.value}")
        
        # Increment credit usage in Redis
        await self.increment_user_credits_usage(user_id, credits_used, 'daily')
        await self.increment_user_credits_usage(user_id, credits_used, 'monthly')
        
        # Increment USD usage in Redis (for backward compatibility)
        await self.increment_user_usage(user_id, usd_amount, 'daily')
        await self.increment_user_usage(user_id, usd_amount, 'monthly')
        
        # Log to MongoDB
        event = CostEvent(
            user_id=user_id,
            event_type=cost_type.value,
            amount=usd_amount,
            provider=metadata.get("provider") if metadata else None,
            metadata={
                **(metadata or {}),
                "credits_used": credits_used,
                "credit_cost_usd": settings.ai_provider.credit_cost_usd
            },
            timestamp=datetime.now(timezone.utc)
        )
        try:
            await self.cost_events_collection.insert_one(event.dict(by_alias=True))
            logger.info(f"Logged credit event to MongoDB: {event.event_type} {credits_used} credits (${event.amount:.4f}) for user {user_id}")
        except Exception as e:
            logger.error(f"Failed to log credit event to MongoDB: {e}")
        
        return cost_entry

    async def add_credits_to_user(self, user_id: str, credits_to_add: int) -> Dict[str, Any]:
        """
        Add credits to a user's account.
        
        Args:
            user_id: User ID
            credits_to_add: Number of credits to add
            
        Returns:
            Dict with result information
        """
        try:
            # Get current user limits
            current_limit = await self.get_user_limit(user_id)
            
            # Add credits to both daily and monthly limits
            new_daily_credits = current_limit.daily_credits + credits_to_add
            new_monthly_credits = current_limit.monthly_credits + credits_to_add
            
            # Update user limits with new credits
            await self.set_user_limit(
                user_id, 
                daily_credits=new_daily_credits, 
                monthly_credits=new_monthly_credits, 
                is_active=True
            )
            
            logger.info(f"Added {credits_to_add} credits to user {user_id}. "
                       f"Daily: {current_limit.daily_credits} -> {new_daily_credits}, "
                       f"Monthly: {current_limit.monthly_credits} -> {new_monthly_credits}")
            
            return {
                "success": True,
                "user_id": user_id,
                "credits_added": credits_to_add,
                "previous_daily_credits": current_limit.daily_credits,
                "previous_monthly_credits": current_limit.monthly_credits,
                "new_daily_credits": new_daily_credits,
                "new_monthly_credits": new_monthly_credits
            }
            
        except Exception as e:
            logger.error(f"Error adding credits to user {user_id}: {e}")
            return {
                "success": False,
                "error": str(e),
                "user_id": user_id
            }


# Global cost tracker instance
cost_tracker = CostTracker()
