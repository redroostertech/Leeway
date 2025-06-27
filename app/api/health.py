"""
Health check and monitoring endpoints.
"""

import time
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from ..models.base import HealthCheck, APIResponse
from .dependencies import check_service_health

router = APIRouter(prefix="/health", tags=["health"])

# Track service start time for uptime calculation
service_start_time = time.time()


@router.get("/", response_model=HealthCheck)
async def health_check():
    """Basic health check endpoint."""
    uptime = time.time() - service_start_time
    
    return HealthCheck(
        status="healthy",
        version="1.0.0",
        uptime=uptime,
        dependencies={
            "status": "checking...",
            "details": "Use /health/detailed for full status"
        }
    )


@router.get("/detailed")
async def detailed_health_check(health_status: dict = Depends(check_service_health)):
    """Detailed health check with service dependencies."""
    uptime = time.time() - service_start_time
    
    return HealthCheck(
        status=health_status["status"],
        version="1.0.0", 
        uptime=uptime,
        dependencies=health_status["services"]
    )


@router.get("/readiness")
async def readiness_check():
    """Kubernetes readiness probe."""
    # Check if service is ready to receive traffic
    health_status = await check_service_health()
    
    if health_status["status"] in ["healthy", "degraded"]:
        return APIResponse(
            success=True,
            message="Service is ready"
        )
    else:
        return APIResponse(
            success=False,
            message="Service is not ready"
        )


@router.get("/liveness")
async def liveness_check():
    """Kubernetes liveness probe."""
    # Basic liveness check - service is running
    return APIResponse(
        success=True,
        message="Service is alive"
    )