"""
Admin models for super admin portal.
"""

from datetime import datetime, timedelta
from typing import Optional
from pydantic import BaseModel, Field
from enum import Enum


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