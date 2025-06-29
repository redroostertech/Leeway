"""
Admin API endpoints for super admin portal.
Provides authentication, statistics, and system management.
"""

import math
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Request, status, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordRequestForm

from ..core.logging import logger
from ..models.admin import AdminStats, AdminActivityLog
from ..models.base import APIResponse, SMSMessage
from ..services.admin_service import admin_service
from ..services.analytics_service import analytics_service
from ..services.cost_tracker import cost_tracker, CostType
from ..services.auth_service import auth_service, AdminUser, UserRole
from .dependencies import get_current_admin_user, require_admin, require_operator, require_viewer, check_service_health
from app.models.analytics import UserCostLimit, CostEvent
from motor.motor_asyncio import AsyncIOMotorClient
from app.core.config import settings
from app.services.daily_reset_service import daily_reset_service

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/", response_class=HTMLResponse)
async def admin_login_page():
    """Serve admin login page."""
    try:
        with open("static/admin/login.html", "r") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        return HTMLResponse(content="<h1>Admin Portal</h1><p>Login page not found</p>")


@router.get("/dashboard", response_class=HTMLResponse)
async def admin_dashboard():
    """Serve admin dashboard page."""
    try:
        with open("static/admin/dashboard.html", "r") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        return HTMLResponse(content="<h1>Admin Dashboard</h1><p>Dashboard not found</p>")


@router.get("/webhook-tester", response_class=HTMLResponse)
async def webhook_tester_page():
    """Serve webhook tester page."""
    try:
        with open("static/admin/webhook-tester.html", "r") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        return HTMLResponse(content="<h1>Webhook Tester</h1><p>Webhook tester page not found</p>")


@router.post("/auth/login")
async def admin_login(form_data: OAuth2PasswordRequestForm = Depends()):
    """Admin login endpoint."""
    try:
        # Authenticate user
        user = await auth_service.authenticate_user(form_data.username, form_data.password)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        # Check if account is locked
        if user.locked_until and user.locked_until > datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail="Account is temporarily locked due to failed attempts"
            )
        
        # Create tokens
        access_token = auth_service.create_access_token(user)
        refresh_token = auth_service.create_refresh_token(user)
        
        # Update last login
        user.last_login = datetime.now(timezone.utc)
        user.failed_attempts = 0
        
        logger.info(f"Admin login successful: {user.username}")
        
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": auth_service.access_token_expire_minutes * 60,
            "user": {
                "username": user.username,
                "email": user.email,
                "role": user.role.value
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {e}")
        raise HTTPException(status_code=500, detail="Login failed")


@router.post("/auth/logout")
async def admin_logout(request: Request, current_user: AdminUser = Depends(get_current_admin_user)):
    """Admin logout endpoint."""
    try:
        # Get token from request
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
            auth_service.blacklist_token(token)
        
        logger.info(f"Admin logout: {current_user.username}")
        return {"message": "Successfully logged out"}
        
    except Exception as e:
        logger.error(f"Logout error: {e}")
        raise HTTPException(status_code=500, detail="Logout failed")


@router.post("/auth/refresh")
async def refresh_token(request: Request):
    """Refresh access token using refresh token."""
    try:
        # Get refresh token from request
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing refresh token"
            )
        
        refresh_token = auth_header.split(" ")[1]
        
        # Verify refresh token
        jwt_payload = auth_service.verify_token(refresh_token)
        if not jwt_payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token"
            )
        
        # Check if it's a refresh token
        if jwt_payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type"
            )
        
        # Get user
        user = await auth_service.get_user_by_id(jwt_payload.user_id)
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive"
            )
        
        # Create new access token
        new_access_token = auth_service.create_access_token(user)
        
        logger.info(f"Token refreshed for user: {user.username}")
        
        return {
            "access_token": new_access_token,
            "token_type": "bearer",
            "expires_in": auth_service.access_token_expire_minutes * 60
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Token refresh error: {e}")
        raise HTTPException(status_code=500, detail="Token refresh failed")


@router.get("/auth/me")
async def get_current_user_info(current_user: AdminUser = Depends(get_current_admin_user)):
    """Get current user information."""
    return {
        "username": current_user.username,
        "email": current_user.email,
        "role": current_user.role.value,
        "is_active": current_user.is_active,
        "last_login": current_user.last_login
    }


@router.get("/api/stats")
async def get_admin_stats(current_user: AdminUser = Depends(require_viewer)):
    """Get system statistics for admin dashboard."""
    try:
        # Get analytics summary with trends
        stats_with_trends = await analytics_service.get_dashboard_stats_with_trends()
        
        # Get cost summary
        usage_metrics = await cost_tracker.get_daily_usage_summary()
        cost_breakdown = await cost_tracker.get_cost_breakdown(period_days=7)
        
        # Format data for frontend
        stats_data = {
            "total_sms_sent": stats_with_trends["total_sms_sent"],
            "total_sms_sent_trend": stats_with_trends["total_sms_sent_trend"],
            "total_sms_received": stats_with_trends["total_sms_received"],
            "total_sms_received_trend": stats_with_trends["total_sms_received_trend"],
            "active_conversations": stats_with_trends["active_conversations"],
            "active_conversations_trend": stats_with_trends["active_conversations_trend"],
            "ai_queries_today": stats_with_trends["ai_queries_today"],
            "ai_queries_today_trend": stats_with_trends["ai_queries_today_trend"],
            "costs": {
                "usage": usage_metrics,
                "breakdown": cost_breakdown
            },
            "user": {
                "username": current_user.username,
                "role": current_user.role.value
            }
        }
        
        return APIResponse(
            success=True,
            message="Admin statistics retrieved",
            data=stats_data
        )
        
    except Exception as e:
        logger.error(f"Admin stats error: {e}")
        return APIResponse(
            success=False,
            message="Failed to retrieve admin statistics",
            error=str(e)
        )


@router.get("/api/analytics")
async def get_analytics_data(
    period_days: int = 7,
    current_user: AdminUser = Depends(require_viewer)
):
    """Get analytics data for the specified period."""
    try:
        analytics_data = await analytics_service.generate_system_analytics(f"{period_days}d")
        
        return APIResponse(
            success=True,
            message="Analytics data retrieved",
            data={
                "period_days": period_days,
                "analytics": analytics_data.dict(),
                "user": {
                    "username": current_user.username,
                    "role": current_user.role.value
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Analytics data error: {e}")
        return APIResponse(
            success=False,
            message="Failed to retrieve analytics data",
            error=str(e)
        )


@router.get("/api/activity")
async def get_activity_logs(
    limit: int = 20,
    current_user: AdminUser = Depends(require_viewer)
):
    """Get recent activity logs for admin dashboard."""
    try:
        # Get activity logs from analytics service
        activity_logs = await analytics_service.get_recent_activity_logs(limit=limit)
        
        return APIResponse(
            success=True,
            message="Activity logs retrieved",
            data=activity_logs,
            user={
                "username": current_user.username,
                "role": current_user.role.value
            }
        )
        
    except Exception as e:
        logger.error(f"Activity logs error: {e}")
        return APIResponse(
            success=False,
            message="Failed to retrieve activity logs",
            error=str(e)
        )


@router.get("/api/costs")
async def get_cost_data(
    period_days: int = 7,
    current_user: AdminUser = Depends(require_viewer)
):
    """Get cost data for the specified period."""
    try:
        cost_breakdown = await cost_tracker.get_cost_breakdown(period_days)
        daily_costs = await cost_tracker.get_daily_cost_trends(period_days)
        provider_costs = await cost_tracker.get_provider_cost_comparison(period_days)
        
        return APIResponse(
            success=True,
            message="Cost data retrieved",
            data={
                "period_days": period_days,
                "breakdown": cost_breakdown,
                "daily_trends": daily_costs,
                "provider_comparison": provider_costs,
                "user": {
                    "username": current_user.username,
                    "role": current_user.role.value
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Cost data error: {e}")
        return APIResponse(
            success=False,
            message="Failed to retrieve cost data",
            error=str(e)
        )


@router.get("/api/health")
async def get_system_health(current_user: AdminUser = Depends(require_viewer)):
    """Get system health information."""
    try:
        # Check service health
        health_status = await check_service_health()
        
        # Get memory usage
        memory_info = await analytics_service.get_memory_usage_summary()
        
        # Get cost status
        daily_cost = await cost_tracker.get_daily_cost()
        budget_status = {
            "daily_cost": daily_cost,
            "daily_budget": cost_tracker.daily_budget_usd,
            "budget_remaining": cost_tracker.daily_budget_usd - daily_cost,
            "budget_percentage": (daily_cost / cost_tracker.daily_budget_usd) * 100 if cost_tracker.daily_budget_usd > 0 else 0
        }
        
        # Format data for frontend
        health_data = {
            "status": health_status.get("status", "healthy"),
            "uptime_seconds": health_status.get("uptime_seconds", 0),
            "memory_usage_mb": memory_info.get("memory_usage_mb", 0),
            "cpu_usage_percent": memory_info.get("cpu_usage_percent", 0),
            "health": health_status,
            "memory": memory_info,
            "budget": budget_status,
            "user": {
                "username": current_user.username,
                "role": current_user.role.value
            }
        }
        
        return APIResponse(
            success=True,
            message="System health retrieved",
            data=health_data
        )
        
    except Exception as e:
        logger.error(f"System health error: {e}")
        return APIResponse(
            success=False,
            message="Failed to retrieve system health",
            error=str(e)
        )


@router.get("/api/users")
async def get_user_analytics(
    period_days: int = 7,
    current_user: AdminUser = Depends(require_viewer)
):
    """Get user analytics data."""
    try:
        user_analytics = await analytics_service.get_user_analytics_summary(period_days)
        
        return APIResponse(
            success=True,
            message="User analytics retrieved",
            data={
                "period_days": period_days,
                "user_analytics": user_analytics,
                "user": {
                    "username": current_user.username,
                    "role": current_user.role.value
                }
            }
        )
        
    except Exception as e:
        logger.error(f"User analytics error: {e}")
        return APIResponse(
            success=False,
            message="Failed to retrieve user analytics",
            error=str(e)
        )


@router.get("/api/privacy")
async def get_privacy_compliance(current_user: AdminUser = Depends(require_viewer)):
    """Get privacy compliance data."""
    try:
        privacy_data = await analytics_service.get_privacy_compliance_summary()
        
        return APIResponse(
            success=True,
            message="Privacy compliance data retrieved",
            data={
                "privacy": privacy_data,
                "user": {
                    "username": current_user.username,
                    "role": current_user.role.value
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Privacy compliance error: {e}")
        return APIResponse(
            success=False,
            message="Failed to retrieve privacy compliance data",
            error=str(e)
        )


@router.post("/api/cleanup")
async def trigger_data_cleanup(current_user: AdminUser = Depends(require_operator)):
    """Trigger data cleanup for GDPR compliance."""
    try:
        # Clean up old analytics data
        analytics_cleanup = await analytics_service.cleanup_expired_data()
        
        # Clean up old cost records
        cost_cleanup = await cost_tracker.cleanup_old_records()
        
        return APIResponse(
            success=True,
            message="Data cleanup completed",
            data={
                "analytics_cleanup": analytics_cleanup,
                "cost_cleanup": cost_cleanup,
                "user": {
                    "username": current_user.username,
                    "role": current_user.role.value
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Data cleanup error: {e}")
        return APIResponse(
            success=False,
            message="Failed to complete data cleanup",
            error=str(e)
        )


@router.get("/api/settings")
async def get_system_settings(current_user: AdminUser = Depends(require_viewer)):
    """Get system configuration settings."""
    try:
        settings_data = {
            "cost_limits": {
                "daily_budget_usd": cost_tracker.daily_budget_usd,
                "user_daily_limit_usd": cost_tracker.user_daily_limit_usd,
                "emergency_threshold_usd": cost_tracker.emergency_threshold_usd
            },
            "providers": {
                "ai_provider_costs": cost_tracker.ai_provider_costs,
                "sms_provider_costs": cost_tracker.sms_provider_costs
            },
            "retention": {
                "message_retention_hours": 24,
                "analytics_retention_days": 30,
                "cost_retention_days": 90
            }
        }
        
        return APIResponse(
            success=True,
            message="System settings retrieved",
            data={
                "settings": settings_data,
                "user": {
                    "username": current_user.username,
                    "role": current_user.role.value
                }
            }
        )
        
    except Exception as e:
        logger.error(f"System settings error: {e}")
        return APIResponse(
            success=False,
            message="Failed to retrieve system settings",
            error=str(e)
        )


@router.put("/api/settings")
async def update_system_settings(
    cost_limits: Dict[str, float],
    current_user: AdminUser = Depends(require_admin)
):
    """Update system configuration settings (admin only)."""
    try:
        # Update cost limits
        cost_tracker.daily_budget_usd = cost_limits["daily_budget_usd"]
        cost_tracker.user_daily_limit_usd = cost_limits["user_daily_limit_usd"]
        cost_tracker.emergency_threshold_usd = cost_limits["emergency_threshold_usd"]
        
        logger.info(f"System settings updated by {current_user.username}")
        
        return APIResponse(
            success=True,
            message="System settings updated",
            data={
                "updated_settings": cost_limits,
                "user": {
                    "username": current_user.username,
                    "role": current_user.role.value
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Update settings error: {e}")
        return APIResponse(
            success=False,
            message="Failed to update system settings",
            error=str(e)
        )


@router.get("/api/user-limits")
async def list_user_limits(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    user_id: str = Query(None),
    current_user: AdminUser = Depends(require_operator)
):
    """List user cost limits (paginated, filterable)."""
    query = {}
    if user_id:
        query["user_id"] = user_id
    cursor = cost_tracker.user_limits_collection.find(query).skip(skip).limit(limit)
    results = [UserCostLimit(**doc).dict() async for doc in cursor]
    total = await cost_tracker.user_limits_collection.count_documents(query)
    return {
        "success": True,
        "data": results,
        "total": total,
        "skip": skip,
        "limit": limit
    }


@router.get("/api/user-limits/{user_id}")
async def get_user_limit(user_id: str, current_user: AdminUser = Depends(require_operator)):
    """Get a specific user's cost limits."""
    doc = await cost_tracker.user_limits_collection.find_one({"user_id": user_id})
    if not doc:
        return {"success": False, "error": "User limit not found"}
    return {"success": True, "data": UserCostLimit(**doc).dict()}


@router.put("/api/user-limits/{user_id}")
async def update_user_limit(
    user_id: str,
    daily_credits: int = Query(..., gt=0),
    monthly_credits: int = Query(..., gt=0),
    is_active: bool = Query(True),
    current_user: AdminUser = Depends(require_admin)
):
    """Update user credit limits."""
    try:
        await cost_tracker.set_user_limit(user_id, daily_credits, monthly_credits, is_active)
        return {"success": True, "message": f"User limits updated for {user_id}"}
    except Exception as e:
        logger.error(f"Error updating user limits: {e}")
        raise HTTPException(status_code=500, detail="Failed to update user limits")


@router.get("/api/cost-events")
async def list_cost_events(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    user_id: str = Query(None),
    event_type: str = Query(None),
    start_date: str = Query(None),  # ISO format
    end_date: str = Query(None),    # ISO format
    current_user: AdminUser = Depends(require_operator)
):
    """List cost events (paginated, filterable by user, type, date)."""
    query = {}
    if user_id:
        query["user_id"] = user_id
    if event_type:
        query["event_type"] = event_type
    if start_date or end_date:
        query["timestamp"] = {}
        from datetime import datetime
        if start_date:
            query["timestamp"]["$gte"] = datetime.fromisoformat(start_date)
        if end_date:
            query["timestamp"]["$lte"] = datetime.fromisoformat(end_date)
    cursor = cost_tracker.cost_events_collection.find(query).sort("timestamp", -1).skip(skip).limit(limit)
    results = [CostEvent(**doc).dict() async for doc in cursor]
    total = await cost_tracker.cost_events_collection.count_documents(query)
    return {
        "success": True,
        "data": results,
        "total": total,
        "skip": skip,
        "limit": limit
    }


@router.get("/api/sms-messages")
async def list_sms_messages(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    phone_number: str = Query(None),
    status: str = Query(None),
    user_id: str = Query(None),
    start_date: str = Query(None),
    end_date: str = Query(None),
    current_user: AdminUser = Depends(require_operator)
):
    """List SMS messages (paginated, filterable by phone, status, user, date)."""
    query = {}
    if phone_number:
        query["phone_number"] = phone_number
    if status:
        query["status"] = status.lower()
    if user_id:
        query["user_id"] = user_id
    if start_date or end_date:
        query["created_at"] = {}
        from datetime import datetime
        if start_date:
            query["created_at"]["$gte"] = datetime.fromisoformat(start_date)
        if end_date:
            query["created_at"]["$lte"] = datetime.fromisoformat(end_date)
    mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
    db = mongo_client.sms_ai_service
    messages = db.sms_messages
    cursor = messages.find(query).sort("created_at", -1).skip(skip).limit(limit)
    results = [SMSMessage(**doc).dict() async for doc in cursor]
    total = await messages.count_documents(query)
    return {
        "success": True,
        "data": results,
        "total": total,
        "skip": skip,
        "limit": limit
    }


@router.get("/api/sms-messages/{provider_message_id}")
async def get_sms_message(provider_message_id: str, current_user: AdminUser = Depends(require_operator)):
    """Get details and delivery status for a specific SMS message."""
    mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
    db = mongo_client.sms_ai_service
    messages = db.sms_messages
    doc = await messages.find_one({"provider_message_id": provider_message_id})
    if not doc:
        return {"success": False, "error": "SMS message not found"}
    return {"success": True, "data": SMSMessage(**doc).dict()}


# Test Mode Management Endpoints
@router.get("/api/test/credits/{phone_number}")
async def get_test_credits(
    phone_number: str, 
    current_user: AdminUser = Depends(require_operator)
):
    """Get test credits for a phone number."""
    try:
        # Normalize phone number
        if not phone_number.startswith('+'):
            phone_number = '+' + phone_number
        
        # Get test credits from cost tracker
        user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
        
        # Get user limit (which represents available credits)
        user_limit = await cost_tracker.get_user_limit(user_id)
        
        # Get current usage (credits)
        daily_usage = await cost_tracker.get_user_credits_usage(user_id, 'daily')
        monthly_usage = await cost_tracker.get_user_credits_usage(user_id, 'monthly')
        
        # Calculate remaining credits
        daily_remaining = max(0, user_limit.daily_credits - daily_usage)
        monthly_remaining = max(0, user_limit.monthly_credits - monthly_usage)
        
        return {
            "phone_number": phone_number,
            "user_id": user_id,
            "daily_credits": user_limit.daily_credits,
            "monthly_credits": user_limit.monthly_credits,
            "daily_usage": daily_usage,
            "monthly_usage": monthly_usage,
            "daily_remaining": daily_remaining,
            "monthly_remaining": monthly_remaining,
            "is_active": user_limit.is_active,
            "is_test_mode": True
        }
        
    except Exception as e:
        logger.error(f"Error getting test credits: {e}")
        raise HTTPException(status_code=500, detail="Failed to get test credits")


@router.put("/api/test/credits/{phone_number}")
async def set_test_credits(
    phone_number: str,
    credits: int = Query(..., ge=0),
    current_user: AdminUser = Depends(require_operator)
):
    """Set test credits for a phone number."""
    try:
        # Normalize phone number
        if not phone_number.startswith('+'):
            phone_number = '+' + phone_number
        
        # Set test credits in cost tracker by updating user limits
        user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
        
        # Set both daily and monthly limits to the specified credits
        await cost_tracker.set_user_limit(user_id, daily_credits=credits, monthly_credits=credits, is_active=True)
        
        logger.info(f"Test credits set for {phone_number}: {credits} by {current_user.username}")
        
        return {
            "phone_number": phone_number,
            "user_id": user_id,
            "daily_credits": credits,
            "monthly_credits": credits,
            "is_test_mode": True,
            "message": f"Test credits set to {credits}"
        }
        
    except Exception as e:
        logger.error(f"Error setting test credits: {e}")
        raise HTTPException(status_code=500, detail="Failed to set test credits")


@router.post("/api/test/credits/{phone_number}/simulate-purchase")
async def simulate_test_purchase(
    phone_number: str,
    purchase_amount: int = Query(..., gt=0),
    current_user: AdminUser = Depends(require_operator)
):
    """Simulate a credit purchase for testing."""
    try:
        # Normalize phone number
        if not phone_number.startswith('+'):
            phone_number = '+' + phone_number
        
        user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
        
        # Get current user limit
        user_limit = await cost_tracker.get_user_limit(user_id)
        
        # Add purchase amount to both daily and monthly limits
        new_daily_credits = user_limit.daily_credits + purchase_amount
        new_monthly_credits = user_limit.monthly_credits + purchase_amount
        
        # Update user limits
        await cost_tracker.set_user_limit(user_id, daily_credits=new_daily_credits, monthly_credits=new_monthly_credits, is_active=True)
        
        logger.info(f"Test purchase simulated for {phone_number}: +{purchase_amount} credits by {current_user.username}")
        
        return {
            "phone_number": phone_number,
            "user_id": user_id,
            "purchase_amount": purchase_amount,
            "previous_daily_credits": user_limit.daily_credits,
            "previous_monthly_credits": user_limit.monthly_credits,
            "new_daily_credits": new_daily_credits,
            "new_monthly_credits": new_monthly_credits,
            "is_test_mode": True,
            "message": f"Test purchase of {purchase_amount} credits successful"
        }
        
    except Exception as e:
        logger.error(f"Error simulating test purchase: {e}")
        raise HTTPException(status_code=500, detail="Failed to simulate purchase")


@router.post("/api/test/credits/{phone_number}/simulate-expiry")
async def simulate_test_expiry(
    phone_number: str,
    current_user: AdminUser = Depends(require_operator)
):
    """Simulate credit expiry for testing."""
    try:
        # Normalize phone number
        if not phone_number.startswith('+'):
            phone_number = '+' + phone_number
        
        user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
        
        # Get current user limit
        user_limit = await cost_tracker.get_user_limit(user_id)
        
        # Set limits to 0 (expired)
        await cost_tracker.set_user_limit(user_id, daily_credits=0, monthly_credits=0, is_active=True)
        
        # Log the expiry event
        await cost_tracker.track_credits(
            user_id=user_id,
            credits_used=user_limit.daily_credits + user_limit.monthly_credits,
            cost_type=CostType.AI_QUERY,  # Using AI_QUERY as a placeholder for expiry events
            metadata={
                "provider": "test",
                "phone_number": phone_number,
                "previous_daily_credits": user_limit.daily_credits,
                "previous_monthly_credits": user_limit.monthly_credits,
                "event_type": "expiry",
                "is_test_mode": True
            }
        )
        
        logger.info(f"Test credit expiry simulated for {phone_number} by {current_user.username}")
        
        return {
            "phone_number": phone_number,
            "user_id": user_id,
            "previous_daily_credits": user_limit.daily_credits,
            "previous_monthly_credits": user_limit.monthly_credits,
            "new_daily_credits": 0,
            "new_monthly_credits": 0,
            "is_test_mode": True,
            "message": f"Test credit expiry simulated - credits reduced from {user_limit.daily_credits + user_limit.monthly_credits} to 0"
        }
        
    except Exception as e:
        logger.error(f"Error simulating test expiry: {e}")
        raise HTTPException(status_code=500, detail="Failed to simulate expiry")


@router.get("/api/test/messages")
async def get_test_messages(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    phone_number: str = Query(None),
    provider: str = Query(None),
    status: str = Query(None),
    search: str = Query(None),
    date_filter: str = Query("today"),
    current_user: AdminUser = Depends(require_operator)
):
    """Get test SMS messages from the test provider with pagination and filtering."""
    try:
        from ..services.sms_gateway import sms_gateway
        from datetime import datetime, timezone, timedelta
        
        test_provider = sms_gateway.get_test_provider()
        if not test_provider:
            raise HTTPException(status_code=404, detail="Test provider not available")
        
        messages = test_provider.get_test_messages()
        
        # Apply date filtering
        if date_filter == "today":
            # Get messages from today only
            today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
            today_end = today_start + timedelta(days=1)
            messages = [
                msg for msg in messages 
                if today_start <= msg.get("timestamp", datetime.now(timezone.utc)) < today_end
            ]
        elif date_filter == "yesterday":
            yesterday_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
            yesterday_end = yesterday_start + timedelta(days=1)
            messages = [
                msg for msg in messages 
                if yesterday_start <= msg.get("timestamp", datetime.now(timezone.utc)) < yesterday_end
            ]
        elif date_filter == "week":
            week_start = datetime.now(timezone.utc) - timedelta(days=7)
            messages = [
                msg for msg in messages 
                if msg.get("timestamp", datetime.now(timezone.utc)) >= week_start
            ]
        
        # Apply filters
        if phone_number:
            if not phone_number.startswith('+'):
                phone_number = '+' + phone_number
            messages = [msg for msg in messages if msg.get("phone_number") == phone_number]
        
        if provider:
            messages = [msg for msg in messages if msg.get("provider") == provider]
        
        if status:
            messages = [msg for msg in messages if msg.get("status") == status]
        
        if search:
            search_lower = search.lower()
            messages = [
                msg for msg in messages 
                if search_lower in msg.get("message", "").lower() or 
                   search_lower in msg.get("phone_number", "").lower()
            ]
        
        # Calculate total count and pagination
        total_count = len(messages)
        total_pages = math.ceil(total_count / limit) if total_count > 0 else 1
        
        # Calculate messages for today (unfiltered except by date)
        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        today_end = today_start + timedelta(days=1)
        all_messages = test_provider.get_test_messages()
        messages_today = len([
            msg for msg in all_messages 
            if today_start <= msg.get("timestamp", datetime.now(timezone.utc)) < today_end
        ])
        
        # Apply pagination
        start_idx = (page - 1) * limit
        end_idx = start_idx + limit
        paginated_messages = messages[start_idx:end_idx]
        
        return {
            "messages": paginated_messages,
            "total_count": total_count,
            "messages_today": messages_today,
            "page": page,
            "total_pages": total_pages,
            "limit": limit,
            "is_test_mode": True
        }
        
    except Exception as e:
        logger.error(f"Error getting test messages: {e}")
        raise HTTPException(status_code=500, detail="Failed to get test messages")


@router.delete("/api/test/messages")
async def clear_test_messages(
    current_user: AdminUser = Depends(require_operator)
):
    """Clear all test SMS messages."""
    try:
        from ..services.sms_gateway import sms_gateway
        
        test_provider = sms_gateway.get_test_provider()
        if not test_provider:
            raise HTTPException(status_code=404, detail="Test provider not available")
        
        test_provider.clear_test_messages()
        
        logger.info(f"Test messages cleared by {current_user.username}")
        
        return {
            "message": "Test messages cleared successfully",
            "is_test_mode": True
        }
        
    except Exception as e:
        logger.error(f"Error clearing test messages: {e}")
        raise HTTPException(status_code=500, detail="Failed to clear test messages")


@router.post("/api/test/webhook")
async def send_test_webhook(
    provider: str = Query(..., regex="^(twilio|africas_talking)$"),
    phone_number: str = Query(...),
    message: str = Query(...),
    current_user: AdminUser = Depends(require_operator)
):
    """Send a test webhook to simulate incoming SMS."""
    try:
        # Normalize phone number
        if not phone_number.startswith('+'):
            phone_number = '+' + phone_number
        
        # Prepare webhook data based on provider
        if provider == "twilio":
            webhook_data = {
                "From": phone_number,
                "Body": message,
                "MessageSid": f"test_sid_{datetime.now(timezone.utc).timestamp()}",
                "AccountSid": "test_account_sid",
                "To": "+1234567890"
            }
            webhook_url = "/api/v1/webhooks/sms/twilio"
        else:  # africas_talking
            webhook_data = {
                "from": phone_number,
                "text": message,
                "id": f"test_id_{datetime.now(timezone.utc).timestamp()}",
                "linkId": "test_link_id",
                "date": datetime.now(timezone.utc).isoformat(),
                "to": "12345"
            }
            webhook_url = "/api/v1/webhooks/sms/at"
        
        # Send test webhook with admin test header
        import httpx
        
        base_url = f"http://localhost:{settings.application.port}"
        headers = {"X-Admin-Test": "true"}
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{base_url}{webhook_url}",
                data=webhook_data,
                headers=headers
            )
        
        if response.status_code == 200:
            logger.info(f"Test webhook sent successfully: {provider} -> {phone_number} by {current_user.username}")
            
            return {
                "success": True,
                "provider": provider,
                "phone_number": phone_number,
                "message": message,
                "webhook_response": response.text,
                "is_test_mode": True
            }
        else:
            logger.error(f"Test webhook failed: {response.status_code} - {response.text}")
            raise HTTPException(
                status_code=500, 
                detail=f"Test webhook failed: {response.status_code}"
            )
        
    except Exception as e:
        logger.error(f"Error sending test webhook: {e}")
        raise HTTPException(status_code=500, detail="Failed to send test webhook")


@router.get("/test/ai-tasks")
async def get_test_ai_tasks(
    phone_number: Optional[str] = Query(None, description="Filter by phone number"),
    limit: int = Query(50, ge=1, le=100, description="Number of tasks to return"),
    current_admin: AdminUser = Depends(get_current_admin_user)
):
    """Get test AI processing tasks."""
    try:
        # Check if user has permission to view test data
        if current_admin.role not in [AdminRole.ADMIN, AdminRole.SUPER_ADMIN]:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        
        tasks = await test_task_service.get_test_tasks(phone_number, limit)
        
        return {
            "success": True,
            "tasks": tasks,
            "count": len(tasks),
            "phone_number_filter": phone_number
        }
        
    except HTTPException:
        raise
    except Exception as e:
        log_error(e, {"operation": "get_test_ai_tasks"})
        raise HTTPException(status_code=500, detail="Failed to get test tasks")


@router.delete("/test/ai-tasks")
async def clear_test_ai_tasks(
    phone_number: Optional[str] = Query(None, description="Clear tasks for specific phone number only"),
    current_admin: AdminUser = Depends(get_current_admin_user)
):
    """Clear test AI processing tasks."""
    try:
        # Check if user has permission to manage test data
        if current_admin.role not in [AdminRole.ADMIN, AdminRole.SUPER_ADMIN]:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        
        deleted_count = await test_task_service.clear_test_tasks(phone_number)
        
        return {
            "success": True,
            "deleted_count": deleted_count,
            "phone_number_filter": phone_number
        }
        
    except HTTPException:
        raise
    except Exception as e:
        log_error(e, {"operation": "clear_test_ai_tasks"})
        raise HTTPException(status_code=500, detail="Failed to clear test tasks")


@router.get("/test/ai-tasks/{task_id}")
async def get_test_ai_task(
    task_id: str,
    current_admin: AdminUser = Depends(get_current_admin_user)
):
    """Get a specific test AI processing task."""
    try:
        # Check if user has permission to view test data
        if current_admin.role not in [AdminRole.ADMIN, AdminRole.SUPER_ADMIN]:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        
        # Get the specific task
        task = await test_task_service.test_tasks_collection.find_one({"task_id": task_id})
        
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        
        # Convert ObjectId to string
        if "_id" in task:
            task["_id"] = str(task["_id"])
        
        return {
            "success": True,
            "task": task
        }
        
    except HTTPException:
        raise
    except Exception as e:
        log_error(e, {"operation": "get_test_ai_task", "task_id": task_id})
        raise HTTPException(status_code=500, detail="Failed to get test task")


@router.get("/providers/health")
async def get_provider_health():
    """Get health status of all AI providers."""
    try:
        from ..services.ai_router import ai_router
        health_status = ai_router.get_provider_health_status()
        return {
            "success": True,
            "data": health_status,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        log_error(e, {"operation": "get_provider_health"})
        return {
            "success": False,
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }


# Daily Reset Management Endpoints
@router.post("/api/daily-reset/trigger")
async def trigger_daily_reset(
    current_user: AdminUser = Depends(require_admin)
):
    """Manually trigger daily reset (for testing)."""
    try:
        await daily_reset_service.trigger_daily_reset()
        logger.info(f"Daily reset triggered manually by {current_user.username}")
        
        return {
            "success": True,
            "message": "Daily reset triggered successfully",
            "triggered_by": current_user.username,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error triggering daily reset: {e}")
        raise HTTPException(status_code=500, detail="Failed to trigger daily reset")


@router.post("/api/daily-reset/cleanup")
async def trigger_cleanup(
    current_user: AdminUser = Depends(require_admin)
):
    """Manually trigger cleanup (for testing)."""
    try:
        await daily_reset_service.trigger_cleanup()
        logger.info(f"Cleanup triggered manually by {current_user.username}")
        
        return {
            "success": True,
            "message": "Cleanup triggered successfully",
            "triggered_by": current_user.username,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error triggering cleanup: {e}")
        raise HTTPException(status_code=500, detail="Failed to trigger cleanup")


@router.get("/api/daily-reset/status")
async def get_daily_reset_status(
    current_user: AdminUser = Depends(require_operator)
):
    """Get daily reset service status."""
    try:
        status = {
            "running": daily_reset_service.running,
            "connection_healthy": daily_reset_service.connection and not daily_reset_service.connection.is_closed,
            "consumer_active": daily_reset_service.consumer_task and not daily_reset_service.consumer_task.done(),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
        return status
        
    except Exception as e:
        logger.error(f"Error getting daily reset status: {e}")
        raise HTTPException(status_code=500, detail="Failed to get daily reset status") 