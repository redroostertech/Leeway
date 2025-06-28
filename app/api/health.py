"""
Health check endpoints for monitoring and observability.
Provides comprehensive system health status and metrics.
"""

import asyncio
import time
from datetime import datetime, timezone
from typing import Dict, Any, List
from fastapi import APIRouter, HTTPException, Depends
from motor.motor_asyncio import AsyncIOMotorClient
import redis.asyncio as redis

from ..core.config import settings
from ..core.logging import logger, log_error
from ..services.memory_manager import memory_manager
from ..services.sms_gateway import sms_gateway
from ..services.ai_router import ai_router
from ..services.language_service import language_service

router = APIRouter()


async def check_database_health() -> Dict[str, Any]:
    """Check database connectivity and health."""
    try:
        # Check MongoDB
        mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
        await mongo_client.admin.command('ping')
        mongo_status = "healthy"
        
        # Check Redis
        redis_client = redis.from_url(settings.database.redis_url)
        await redis_client.ping()
        redis_status = "healthy"
        
        return {
            "mongodb": {"status": mongo_status, "url": settings.database.mongodb_url.split("@")[-1]},
            "redis": {"status": redis_status, "url": settings.database.redis_url.split("@")[-1]}
        }
    except Exception as e:
        log_error(e, {"operation": "database_health_check"})
        return {
            "mongodb": {"status": "unhealthy", "error": str(e)},
            "redis": {"status": "unhealthy", "error": str(e)}
        }


async def check_service_health() -> Dict[str, Any]:
    """Check all service health status."""
    health_status = {}
    
    # Check SMS Gateway
    try:
        providers = sms_gateway.get_available_providers()
        health_status["sms_gateway"] = {
            "status": "healthy" if providers else "unhealthy",
            "available_providers": providers
        }
    except Exception as e:
        health_status["sms_gateway"] = {"status": "unhealthy", "error": str(e)}
    
    # Check AI Router
    try:
        providers = ai_router.get_available_providers()
        health_status["ai_router"] = {
            "status": "healthy" if providers else "unhealthy",
            "available_providers": providers
        }
    except Exception as e:
        health_status["ai_router"] = {"status": "unhealthy", "error": str(e)}
    
    # Check Memory Manager
    try:
        memory_usage = await memory_manager.get_memory_usage()
        health_status["memory_manager"] = {
            "status": "healthy",
            "memory_usage_mb": memory_usage.get("total_mb", 0)
        }
    except Exception as e:
        health_status["memory_manager"] = {"status": "unhealthy", "error": str(e)}
    
    # Check Language Service
    try:
        languages = language_service.get_supported_languages()
        health_status["language_service"] = {
            "status": "healthy",
            "supported_languages": languages
        }
    except Exception as e:
        health_status["language_service"] = {"status": "unhealthy", "error": str(e)}
    
    return health_status


@router.get("/health")
async def health_check():
    """Basic health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": "SMS-Based AI Chat Service",
        "version": "1.0.0"
    }


@router.get("/health/detailed")
async def detailed_health_check():
    """Detailed health check with all system components."""
    start_time = time.time()
    
    try:
        # Check all components
        db_health = await check_database_health()
        service_health = await check_service_health()
        
        # Determine overall health
        all_healthy = all(
            component["status"] == "healthy" 
            for component in db_health.values()
        ) and all(
            component["status"] == "healthy" 
            for component in service_health.values()
        )
        
        response_time = time.time() - start_time
        
        return {
            "status": "healthy" if all_healthy else "degraded",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "response_time_ms": round(response_time * 1000, 2),
            "components": {
                "databases": db_health,
                "services": service_health
            },
            "configuration": {
                "environment": "production" if settings.is_production else "development",
                "debug_mode": settings.application.debug,
                "log_level": settings.application.log_level
            }
        }
        
    except Exception as e:
        log_error(e, {"operation": "detailed_health_check"})
        return {
            "status": "unhealthy",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "error": str(e)
        }


@router.get("/health/ready")
async def readiness_check():
    """Readiness check for Kubernetes/container orchestration."""
    try:
        # Check critical dependencies
        db_health = await check_database_health()
        service_health = await check_service_health()
        
        # Service is ready if databases are healthy
        db_healthy = all(
            component["status"] == "healthy" 
            for component in db_health.values()
        )
        
        if not db_healthy:
            raise HTTPException(status_code=503, detail="Database not ready")
        
        return {
            "status": "ready",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        log_error(e, {"operation": "readiness_check"})
        raise HTTPException(status_code=503, detail="Service not ready")


@router.get("/health/live")
async def liveness_check():
    """Liveness check for Kubernetes/container orchestration."""
    return {
        "status": "alive",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }