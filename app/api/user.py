"""
User API endpoints for SMS and cost history.
Allows users to view their own SMS messages and cost events.
"""

from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException, Header
from motor.motor_asyncio import AsyncIOMotorClient

from ..core.config import settings
from ..core.logging import logger
from ..models.base import SMSMessage
from ..models.analytics import CostEvent
from ..services.auth_service import auth_service, AdminUser
from ..services.cost_tracker import cost_tracker

router = APIRouter(prefix="/user", tags=["user"])

async def get_current_user(
    authorization: Optional[str] = Header(None),
    x_user_id: Optional[str] = Header(None),
    x_phone_number: Optional[str] = Header(None)
) -> str:
    """Get current user ID from authentication token or headers."""
    # Try JWT token first (for admin users accessing user data)
    if authorization and authorization.startswith("Bearer "):
        token = authorization.replace("Bearer ", "")
        jwt_payload = auth_service.verify_token(token)
        if jwt_payload:
            # For admin users, they can specify which user's data to access
            if x_user_id:
                return x_user_id
            elif x_phone_number:
                # Convert phone number to user ID (assuming phone number is user ID)
                return x_phone_number
            else:
                # Admin accessing their own data (not typical for user endpoints)
                return jwt_payload.user_id
    
    # Try user ID header (for API key authentication)
    if x_user_id:
        return x_user_id
    
    # Try phone number header (for SMS-based authentication)
    if x_phone_number:
        return x_phone_number
    
    # For development/testing, allow a default user
    if settings.application.debug:
        logger.warning("Using default user ID for development")
        return "user_placeholder"
    
    raise HTTPException(
        status_code=401, 
        detail="Authentication required. Provide Authorization header, X-User-ID, or X-Phone-Number"
    )

async def validate_user_access(user_id: str) -> bool:
    """Validate that the user has access to the requested data."""
    # For now, we'll allow access to any user ID
    # In a real implementation, you might want to:
    # 1. Check if the user exists in your user database
    # 2. Validate phone number format
    # 3. Check user permissions/status
    
    if not user_id or user_id == "user_placeholder":
        return False
    
    # Basic validation - user ID should not be empty
    return len(user_id.strip()) > 0

@router.get("/api/sms-messages")
async def list_user_sms_messages(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: str = Query(None),
    direction: str = Query(None),
    start_date: str = Query(None),
    end_date: str = Query(None),
    current_user_id: str = Depends(get_current_user)
):
    """List SMS messages for the authenticated user (paginated, filterable)."""
    # Validate user access
    if not await validate_user_access(current_user_id):
        raise HTTPException(status_code=403, detail="Invalid user access")
    
    query = {"user_id": current_user_id}
    
    if status:
        query["status"] = status.lower()
    if direction:
        query["direction"] = direction.lower()
    if start_date or end_date:
        query["created_at"] = {}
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
async def get_user_sms_message(
    provider_message_id: str, 
    current_user_id: str = Depends(get_current_user)
):
    """Get details and delivery status for a specific SMS message (user's own)."""
    # Validate user access
    if not await validate_user_access(current_user_id):
        raise HTTPException(status_code=403, detail="Invalid user access")
    
    mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
    db = mongo_client.sms_ai_service
    messages = db.sms_messages
    
    # Ensure user can only access their own messages
    doc = await messages.find_one({
        "provider_message_id": provider_message_id,
        "user_id": current_user_id
    })
    
    if not doc:
        raise HTTPException(status_code=404, detail="SMS message not found")
    
    return {"success": True, "data": SMSMessage(**doc).dict()}

@router.get("/api/cost-events")
async def list_user_cost_events(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    event_type: str = Query(None),
    start_date: str = Query(None),
    end_date: str = Query(None),
    current_user_id: str = Depends(get_current_user)
):
    """List cost events for the authenticated user (paginated, filterable)."""
    # Validate user access
    if not await validate_user_access(current_user_id):
        raise HTTPException(status_code=403, detail="Invalid user access")
    
    query = {"user_id": current_user_id}
    
    if event_type:
        query["event_type"] = event_type.lower()
    if start_date or end_date:
        query["timestamp"] = {}
        if start_date:
            query["timestamp"]["$gte"] = datetime.fromisoformat(start_date)
        if end_date:
            query["timestamp"]["$lte"] = datetime.fromisoformat(end_date)
    
    mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
    db = mongo_client.sms_ai_service
    cost_events = db.cost_events
    
    cursor = cost_events.find(query).sort("timestamp", -1).skip(skip).limit(limit)
    results = [CostEvent(**doc).dict() async for doc in cursor]
    total = await cost_events.count_documents(query)
    
    return {
        "success": True,
        "data": results,
        "total": total,
        "skip": skip,
        "limit": limit
    }

@router.get("/api/cost-summary")
async def get_user_cost_summary(
    period: str = Query("daily", regex="^(daily|weekly|monthly)$"),
    current_user_id: str = Depends(get_current_user)
):
    """Get cost summary for the authenticated user."""
    # Validate user access
    if not await validate_user_access(current_user_id):
        raise HTTPException(status_code=403, detail="Invalid user access")
    
    try:
        # Get user's cost limit
        user_limit = await cost_tracker.get_user_limit(current_user_id)
        
        # Get user's usage for the period
        usage = await cost_tracker.get_user_usage(current_user_id, period)
        
        # Get recent cost events for breakdown
        mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
        db = mongo_client.sms_ai_service
        cost_events = db.cost_events
        
        # Get cost breakdown by type
        pipeline = [
            {"$match": {"user_id": current_user_id}},
            {"$group": {
                "_id": "$event_type",
                "total_cost": {"$sum": "$amount"},
                "count": {"$sum": 1}
            }}
        ]
        
        breakdown = []
        async for doc in cost_events.aggregate(pipeline):
            breakdown.append({
                "event_type": doc["_id"],
                "total_cost": doc["total_cost"],
                "count": doc["count"]
            })
        
        return {
            "success": True,
            "data": {
                "period": period,
                "total_usage": usage,
                "daily_limit": user_limit.daily_limit,
                "monthly_limit": user_limit.monthly_limit,
                "is_active": user_limit.is_active,
                "breakdown": breakdown
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting user cost summary: {e}")
        raise HTTPException(status_code=500, detail="Failed to get cost summary") 