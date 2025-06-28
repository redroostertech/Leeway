"""
Admin API endpoints for super admin portal.
Provides authentication, statistics, and system management.
"""

from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from ..core.logging import logger
from ..models.admin import AdminStats, AdminActivityLog
from ..models.base import APIResponse
from ..services.admin_service import admin_service
from ..services.analytics_service import analytics_service
from ..services.cost_tracker import cost_tracker
from .dependencies import get_current_admin_user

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


@router.post("/api/login")
async def admin_login(request: Request):
    """Admin login endpoint."""
    try:
        form_data = await request.form()
        username = form_data.get("username", "")
        password = form_data.get("password", "")
        
        if not username or not password:
            raise HTTPException(status_code=400, detail="Username and password required")
        
        result = await admin_service.login(username, password, request)
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Admin login error: {e}")
        raise HTTPException(status_code=500, detail="Login failed")


@router.post("/api/logout")
async def admin_logout(request: Request, current_user = Depends(get_current_admin_user)):
    """Admin logout endpoint."""
    try:
        # Get token from Authorization header
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
        else:
            token = ""
        
        result = await admin_service.logout(token, request)
        return result
        
    except Exception as e:
        logger.error(f"Admin logout error: {e}")
        raise HTTPException(status_code=500, detail="Logout failed")


@router.get("/api/stats")
async def get_admin_stats(current_user = Depends(get_current_admin_user)):
    """Get system statistics for admin dashboard."""
    try:
        # Get basic stats
        basic_stats = await admin_service.get_stats()
        
        # Get cost and usage metrics
        usage_metrics = await cost_tracker.get_daily_usage_summary()
        cost_breakdown = await cost_tracker.get_cost_breakdown(period_days=7)
        
        # Enhanced stats with analytics
        enhanced_stats = AdminStats(
            total_sms_sent=basic_stats.total_sms_sent + usage_metrics.total_sms_sent,
            total_sms_received=basic_stats.total_sms_received,
            active_conversations=basic_stats.active_conversations,
            ai_queries_today=usage_metrics.total_ai_queries,
            system_health=basic_stats.system_health,
            uptime_seconds=basic_stats.uptime_seconds,
            memory_usage_mb=basic_stats.memory_usage_mb,
            cpu_usage_percent=basic_stats.cpu_usage_percent
        )
        
        return APIResponse(
            success=True,
            message="Statistics retrieved successfully",
            data={
                "stats": enhanced_stats.dict(),
                "cost_metrics": {
                    "daily_cost": usage_metrics.total_cost_usd,
                    "ai_cost": usage_metrics.ai_cost_usd,
                    "sms_cost": usage_metrics.sms_cost_usd,
                    "memory_cost": usage_metrics.memory_cost_usd,
                    "active_users": usage_metrics.active_users
                },
                "cost_breakdown": cost_breakdown
            }
        )
        
    except Exception as e:
        logger.error(f"Error getting admin stats: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve statistics")


@router.get("/api/activity")
async def get_activity_logs(
    limit: int = 100,
    current_user = Depends(get_current_admin_user)
):
    """Get recent activity logs."""
    try:
        # Get admin activity logs
        admin_logs = await admin_service.get_activity_logs(limit)
        
        # Get privacy audit logs
        audit_logs = await analytics_service.get_privacy_audit_logs(limit)
        
        return APIResponse(
            success=True,
            message="Activity logs retrieved successfully",
            data={
                "admin_activity": [log.dict() for log in admin_logs],
                "privacy_audit": audit_logs
        }
        )
        
    except Exception as e:
        logger.error(f"Error getting activity logs: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve activity logs")


@router.get("/api/health")
async def get_system_health(current_user = Depends(get_current_admin_user)):
    """Get system health information."""
    try:
        # Get basic health stats
        basic_stats = await admin_service.get_stats()
        
        # Get cost alerts
        daily_cost = await cost_tracker.get_daily_cost()
        budget_status = {
            "daily_cost": daily_cost,
            "daily_budget": cost_tracker.daily_budget_usd,
            "budget_remaining": cost_tracker.daily_budget_usd - daily_cost,
            "budget_percentage": (daily_cost / cost_tracker.daily_budget_usd) * 100 if cost_tracker.daily_budget_usd > 0 else 0
        }
        
        # Determine system status
        system_status = "healthy"
        if budget_status["budget_percentage"] > 90:
            system_status = "warning"
        if budget_status["budget_percentage"] > 100:
            system_status = "error"
        
        return APIResponse(
            success=True,
            message="System health retrieved successfully",
            data={
                "status": system_status,
                "uptime_seconds": basic_stats.uptime_seconds,
                "memory_usage_mb": basic_stats.memory_usage_mb,
                "cpu_usage_percent": basic_stats.cpu_usage_percent,
                "budget_status": budget_status
            }
        )
        
    except Exception as e:
        logger.error(f"Error getting system health: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve system health")


@router.get("/api/analytics/summary")
async def get_analytics_summary(
    period_days: int = 7,
    current_user = Depends(get_current_admin_user)
):
    """Get analytics summary for the specified period."""
    try:
        # Get system analytics
        system_analytics = await analytics_service.generate_system_analytics("daily")
        
        # Get cost breakdown
        cost_breakdown = await cost_tracker.get_cost_breakdown(period_days)
        
        # Get user behavior insights
        user_insights = await analytics_service.get_user_behavior_insights(period_days)
        
        return APIResponse(
            success=True,
            message="Analytics summary retrieved successfully",
            data={
                "system_analytics": system_analytics.dict() if system_analytics else {},
                "cost_breakdown": cost_breakdown,
                "user_insights": user_insights,
                "period_days": period_days
            }
        )
        
    except Exception as e:
        logger.error(f"Error getting analytics summary: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve analytics summary")


@router.get("/api/analytics/costs")
async def get_cost_analytics(
    period_days: int = 30,
    current_user = Depends(get_current_admin_user)
):
    """Get detailed cost analytics."""
    try:
        cost_breakdown = await cost_tracker.get_cost_breakdown(period_days)
        
        # Get daily cost trends
        daily_costs = await cost_tracker.get_daily_cost_trends(period_days)
        
        # Get provider cost comparison
        provider_costs = await cost_tracker.get_provider_cost_comparison(period_days)
        
        return APIResponse(
            success=True,
            message="Cost analytics retrieved successfully",
            data={
                "cost_breakdown": cost_breakdown,
                "daily_trends": daily_costs,
                "provider_comparison": provider_costs,
                "period_days": period_days
            }
        )
        
    except Exception as e:
        logger.error(f"Error getting cost analytics: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve cost analytics")


@router.get("/api/analytics/users")
async def get_user_analytics(
    limit: int = 100,
    current_user = Depends(get_current_admin_user)
):
    """Get user analytics and behavior patterns."""
    try:
        # Get top users by activity
        top_users = await analytics_service.get_top_active_users(limit)
        
        # Get user engagement metrics
        engagement_metrics = await analytics_service.get_engagement_metrics()
        
        # Get geographic distribution
        geographic_distribution = await analytics_service.get_geographic_distribution()
        
        return APIResponse(
            success=True,
            message="User analytics retrieved successfully",
            data={
                "top_users": top_users,
                "engagement_metrics": engagement_metrics,
                "geographic_distribution": geographic_distribution
            }
        )
        
    except Exception as e:
        logger.error(f"Error getting user analytics: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve user analytics")


@router.get("/api/privacy/compliance")
async def get_privacy_compliance(current_user = Depends(get_current_admin_user)):
    """Get privacy compliance status."""
    try:
        # Get consent statistics
        consent_stats = await analytics_service.get_consent_statistics()
        
        # Get data retention status
        retention_status = await analytics_service.get_data_retention_status()
        
        # Get GDPR compliance metrics
        gdpr_metrics = await analytics_service.get_gdpr_compliance_metrics()
        
        return APIResponse(
            success=True,
            message="Privacy compliance data retrieved successfully",
            data={
                "consent_statistics": consent_stats,
                "retention_status": retention_status,
                "gdpr_metrics": gdpr_metrics
            }
        )
        
    except Exception as e:
        logger.error(f"Error getting privacy compliance: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve privacy compliance data")


@router.post("/api/privacy/cleanup")
async def trigger_data_cleanup(current_user = Depends(get_current_admin_user)):
    """Trigger data cleanup for expired records."""
    try:
        # Clean up expired analytics data
        analytics_cleanup = await analytics_service.cleanup_expired_data()
        
        # Clean up expired cost records
        cost_cleanup = await cost_tracker.cleanup_old_records()
        
        # Clean up expired memory data
        memory_cleanup = await admin_service.cleanup_expired_sessions()
        
        return APIResponse(
            success=True,
            message="Data cleanup completed successfully",
            data={
                "analytics_cleanup": analytics_cleanup,
                "cost_cleanup": cost_cleanup,
                "memory_cleanup": memory_cleanup
            }
        )
        
    except Exception as e:
        logger.error(f"Error during data cleanup: {e}")
        raise HTTPException(status_code=500, detail="Data cleanup failed")


@router.get("/api/settings")
async def get_system_settings(current_user = Depends(get_current_admin_user)):
    """Get system configuration settings."""
    try:
        return APIResponse(
            success=True,
            message="System settings retrieved successfully",
            data={
                "cost_limits": {
                    "daily_budget_usd": cost_tracker.daily_budget_usd,
                    "user_daily_limit_usd": cost_tracker.user_daily_limit_usd,
                    "emergency_threshold_usd": cost_tracker.emergency_threshold_usd
                },
                "retention_policies": analytics_service.retention_policies,
                "ai_provider_costs": cost_tracker.ai_provider_costs,
                "sms_provider_costs": cost_tracker.sms_provider_costs
            }
        )
        
    except Exception as e:
        logger.error(f"Error getting system settings: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve system settings")


@router.post("/api/settings/update")
async def update_system_settings(
    settings_update: dict,
    current_user = Depends(get_current_admin_user)
):
    """Update system configuration settings."""
    try:
        # Update cost limits
        if "cost_limits" in settings_update:
            cost_limits = settings_update["cost_limits"]
            if "daily_budget_usd" in cost_limits:
                cost_tracker.daily_budget_usd = cost_limits["daily_budget_usd"]
            if "user_daily_limit_usd" in cost_limits:
                cost_tracker.user_daily_limit_usd = cost_limits["user_daily_limit_usd"]
            if "emergency_threshold_usd" in cost_limits:
                cost_tracker.emergency_threshold_usd = cost_limits["emergency_threshold_usd"]
        
        # Log the settings update
        await admin_service.log_activity(
            username=current_user.username,
            action="updated_system_settings",
            details=settings_update
        )
        
        return APIResponse(
            success=True,
            message="System settings updated successfully"
        )
        
    except Exception as e:
        logger.error(f"Error updating system settings: {e}")
        raise HTTPException(status_code=500, detail="Failed to update system settings") 