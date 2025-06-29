"""
Admin models for super admin portal.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field
from enum import Enum
from bson import ObjectId
from .base import PyObjectId


class AdminRole(str, Enum):
    """Admin role enumeration."""
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"
    VIEWER = "viewer"


class AdminUser(BaseModel):
    """Admin user model."""
    username: str = Field(..., description="Unique username")
    email: str = Field(..., description="Admin email address")
    password_hash: str = Field(..., description="Hashed password")
    role: AdminRole = Field(AdminRole.ADMIN, description="Admin role")
    is_active: bool = Field(True, description="Whether account is active")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_login: Optional[datetime] = Field(None, description="Last login timestamp")
    session_expires: Optional[datetime] = Field(None, description="Session expiration")
    model_config = {
        "validate_by_name": True,
        "json_schema_extra": {
            # your schema here
        }
    }


class AdminLoginRequest(BaseModel):
    """Admin login request model."""
    username: str = Field(..., description="Admin username")
    password: str = Field(..., description="Admin password")


class AdminLoginResponse(BaseModel):
    """Admin login response model."""
    success: bool
    message: str
    token: Optional[str] = None
    user: Optional[dict] = None


class AdminSession(BaseModel):
    """Admin session model."""
    token: str = Field(..., description="Session token")
    username: str = Field(..., description="Admin username")
    role: AdminRole = Field(..., description="Admin role")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: datetime = Field(..., description="Session expiration time")


class AdminStats(BaseModel):
    """Admin dashboard statistics."""
    total_sms_sent: int = 0
    total_sms_received: int = 0
    active_conversations: int = 0
    ai_queries_today: int = 0
    system_health: str = "healthy"
    uptime_seconds: int = 0
    memory_usage_mb: float = 0.0
    cpu_usage_percent: float = 0.0
    last_updated: datetime = Field(default_factory=datetime.utcnow)


class AdminActivityLog(BaseModel):
    """Admin activity log entry."""
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    username: str = Field(..., description="Admin username")
    action: str = Field(..., description="Action performed")
    details: Optional[dict] = Field(None, description="Action details")
    ip_address: Optional[str] = Field(None, description="IP address")
    user_agent: Optional[str] = Field(None, description="User agent")


class TestAITask(BaseModel):
    """Model for tracking AI processing tasks in test mode."""
    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    task_id: str = Field(..., description="Unique task identifier")
    phone_number: str = Field(..., description="Phone number")
    original_message: str = Field(..., description="Original user message")
    normalized_message: str = Field(..., description="Normalized message for AI processing")
    detected_language: str = Field(..., description="Detected language")
    provider: str = Field(..., description="SMS provider (twilio/africas_talking)")
    classification_result: Dict[str, Any] = Field(..., description="Message classification result")
    status: str = Field("queued", description="Task status: queued, processing, completed, error")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: Optional[datetime] = Field(None, description="When processing started")
    completed_at: Optional[datetime] = Field(None, description="When processing completed")
    ai_response: Optional[str] = Field(None, description="AI-generated response")
    ai_provider: Optional[str] = Field(None, description="AI provider used")
    cost_credits: Optional[float] = Field(None, description="Cost in credits")
    error_message: Optional[str] = Field(None, description="Error message if failed")
    processing_duration: Optional[float] = Field(None, description="Processing duration in seconds")
    user_id: str = Field(..., description="User ID")
    is_interruption: bool = Field(False, description="Whether this was an interruption")
    previous_context: Optional[Dict[str, Any]] = Field(None, description="Previous conversation context")
    
    class Config:
        allow_population_by_field_name = True
        json_encoders = {ObjectId: str}
        json_schema_extra = {
            "example": {
                "task_id": "task_123456",
                "phone_number": "+14045555672",
                "original_message": "What's the weather like?",
                "normalized_message": "What's the weather like?",
                "detected_language": "en",
                "provider": "twilio",
                "classification_result": {
                    "next_action": "process_ai",
                    "confidence": 0.95,
                    "reasoning": "User is asking a question"
                },
                "status": "completed",
                "ai_response": "The weather is sunny today!",
                "ai_provider": "gemini-flash",
                "cost_credits": 0.5,
                "processing_duration": 2.3
            }
        } 