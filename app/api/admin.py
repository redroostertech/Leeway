"""
Admin API endpoints for super admin portal.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, Header
from fastapi.responses import HTMLResponse, FileResponse
from typing import Optional
import os

from ..models.admin import AdminLoginRequest, AdminLoginResponse
from ..services.admin_service import admin_service
from ..core.logging import logger


router = APIRouter(prefix="/admin", tags=["admin"])


async def get_current_admin(
    authorization: Optional[str] = Header(None)
) -> dict:
    """Dependency to get current authenticated admin user."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid authorization header")
    
    token = authorization.replace("Bearer ", "")
    user = await admin_service.verify_session(token)
    
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    
    return {
        "username": user.username,
        "email": user.email,
        "role": user.role.value
    }


@router.get("/", response_class=HTMLResponse)
async def admin_login_page():
    """Serve admin login page."""
    return FileResponse("static/admin/login.html")


@router.get("/dashboard", response_class=HTMLResponse)
async def admin_dashboard_page():
    """Serve admin dashboard page."""
    return FileResponse("static/admin/dashboard.html")


@router.post("/api/login", response_model=AdminLoginResponse)
async def admin_login(request: AdminLoginRequest, req: Request):
    """Admin login endpoint."""
    try:
        result = await admin_service.login(request.username, request.password, req)
        return AdminLoginResponse(**result)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Admin login error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/api/logout")
async def admin_logout(req: Request, current_admin: dict = Depends(get_current_admin)):
    """Admin logout endpoint."""
    try:
        # Get token from header
        authorization = req.headers.get("authorization", "")
        token = authorization.replace("Bearer ", "")
        
        result = await admin_service.logout(token, req)
        return result
    except Exception as e:
        logger.error(f"Admin logout error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/api/stats")
async def get_admin_stats(current_admin: dict = Depends(get_current_admin)):
    """Get system statistics for admin dashboard."""
    try:
        stats = await admin_service.get_stats()
        return {
            "success": True,
            "data": stats.dict()
        }
    except Exception as e:
        logger.error(f"Error getting admin stats: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/api/activity")
async def get_activity_logs(
    limit: int = 100,
    current_admin: dict = Depends(get_current_admin)
):
    """Get recent activity logs."""
    try:
        logs = await admin_service.get_activity_logs(limit)
        return {
            "success": True,
            "data": [log.dict() for log in logs]
        }
    except Exception as e:
        logger.error(f"Error getting activity logs: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/api/health")
async def get_system_health(current_admin: dict = Depends(get_current_admin)):
    """Get system health information."""
    try:
        # This would typically check actual system health
        # For now, returning basic health info
        return {
            "success": True,
            "data": {
                "status": "healthy",
                "services": {
                    "sms_gateway": "operational",
                    "ai_router": "operational",
                    "memory_manager": "operational",
                    "database": "operational"
                },
                "timestamp": "2024-01-01T00:00:00Z"
            }
        }
    except Exception as e:
        logger.error(f"Error getting system health: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/api/profile")
async def get_admin_profile(current_admin: dict = Depends(get_current_admin)):
    """Get current admin profile."""
    return {
        "success": True,
        "data": current_admin
    } 