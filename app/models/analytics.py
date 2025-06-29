"""
Analytics models for GDPR and HIPAA compliant user behavior tracking.
Implements data classification, retention policies, and privacy-preserving analytics.
"""

from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Union
from enum import Enum
from pydantic import BaseModel, Field, validator, field_serializer
from ..models.base import PyObjectId
from ..core.config import settings

from .base import BaseModelWithId


class DataClassification(str, Enum):
    """Data classification levels for privacy compliance."""
    PUBLIC = "public"  # No PII, aggregated statistics
    ANONYMIZED = "anonymized"  # PII removed, pseudonymized
    PSEUDONYMIZED = "pseudonymized"  # PII replaced with tokens
    SENSITIVE = "sensitive"  # Contains PII, requires consent
    HEALTH = "health"  # Medical/health data, HIPAA protected


class RetentionPolicy(str, Enum):
    """Data retention policies."""
    IMMEDIATE = "immediate"  # Delete immediately after processing
    SESSION = "session"  # Delete after session ends (24h)
    SHORT_TERM = "short_term"  # 30 days
    MEDIUM_TERM = "medium_term"  # 90 days
    LONG_TERM = "long_term"  # 1 year
    COMPLIANCE = "compliance"  # 7 years (regulatory requirement)


class ConsentLevel(str, Enum):
    """User consent levels for data processing."""
    NONE = "none"  # No consent given
    ESSENTIAL = "essential"  # Essential service only
    ANALYTICS = "analytics"  # Analytics consent
    MARKETING = "marketing"  # Marketing consent
    HEALTH = "health"  # Health data consent


class UserConsent(BaseModelWithId):
    """User consent management for GDPR compliance."""
    
    user_id: str = Field(..., description="User ID")
    phone_number: str = Field(..., description="Phone number")
    
    # Consent levels
    essential_consent: bool = Field(True, description="Essential service consent")
    analytics_consent: bool = Field(False, description="Analytics consent")
    marketing_consent: bool = Field(False, description="Marketing consent")
    health_consent: bool = Field(False, description="Health data consent")
    
    # Consent metadata
    consent_given_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    consent_updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    consent_version: str = Field("1.0", description="Consent policy version")
    
    # Consent withdrawal
    withdrawn_at: Optional[datetime] = Field(None, description="When consent was withdrawn")
    withdrawal_reason: Optional[str] = Field(None, description="Reason for withdrawal")
    
    # Legal basis
    legal_basis: str = Field("legitimate_interest", description="Legal basis for processing")
    
    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {PyObjectId: str},
        "json_schema_extra": {
            "example": {
                "user_id": "user123",
                "phone_number": "+254712345678",
                "essential_consent": True,
                "analytics_consent": False,
                "marketing_consent": False,
                "health_consent": False,
                "consent_version": "1.0",
                "legal_basis": "legitimate_interest"
            }
        }
    }


class AnonymizedUserActivity(BaseModelWithId):
    """Anonymized user activity tracking for analytics."""
    
    # Anonymized identifiers
    user_hash: str = Field(..., description="SHA-256 hash of user ID")
    session_hash: str = Field(..., description="SHA-256 hash of session ID")
    
    # Activity metadata (no PII)
    activity_type: str = Field(..., description="Type of activity")
    activity_category: str = Field(..., description="Activity category")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    
    # Behavioral data (anonymized)
    query_intent: Optional[str] = Field(None, description="Query intent classification")
    language_used: Optional[str] = Field(None, description="Language detected")
    response_success: bool = Field(True, description="Whether response was successful")
    response_time_ms: Optional[float] = Field(None, description="Response time in milliseconds")
    
    # Cost and performance metrics
    ai_provider_used: Optional[str] = Field(None, description="AI provider used")
    cost_incurred: Optional[float] = Field(None, description="Cost of this interaction")
    
    # Geographic data (generalized)
    region: Optional[str] = Field(None, description="General region (e.g., 'Western Kenya')")
    country: Optional[str] = Field(None, description="Country code")
    
    # Data classification
    data_classification: DataClassification = Field(DataClassification.ANONYMIZED)
    retention_policy: RetentionPolicy = Field(RetentionPolicy.MEDIUM_TERM)
    
    # Analytics metadata
    tags: List[str] = Field(default_factory=list, description="Activity tags")
    importance_score: float = Field(0.5, description="Importance score 0-1")
    
    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {PyObjectId: str},
        "json_schema_extra": {
            "example": {
                "activity_type": "sms_query",
                "activity_category": "agriculture",
                "query_intent": "crop_disease",
                "language_used": "sw",
                "region": "Western Kenya",
                "country": "KE"
            }
        }
    }


class UserBehaviorProfile(BaseModelWithId):
    """Aggregated user behavior profile for analytics."""
    
    # Anonymized user identifier
    user_hash: str = Field(..., description="SHA-256 hash of user ID")
    
    # Behavioral patterns
    total_interactions: int = Field(0, description="Total interactions")
    active_days: int = Field(0, description="Days with activity")
    first_interaction: datetime = Field(..., description="First interaction date")
    last_interaction: datetime = Field(..., description="Last interaction date")
    
    # Usage patterns
    preferred_language: Optional[str] = Field(None, description="Most used language")
    preferred_time: Optional[str] = Field(None, description="Most active time period")
    session_frequency: float = Field(0.0, description="Average sessions per day")
    
    # Intent analysis
    primary_intent: Optional[str] = Field(None, description="Primary user intent")
    intent_distribution: Dict[str, int] = Field(default_factory=dict, description="Intent frequency")
    
    # Geographic patterns
    primary_region: Optional[str] = Field(None, description="Primary region")
    regions_used: List[str] = Field(default_factory=list, description="All regions used")
    
    # Cost patterns
    total_cost: float = Field(0.0, description="Total cost incurred")
    average_cost_per_query: float = Field(0.0, description="Average cost per query")
    
    # Engagement metrics
    response_rate: float = Field(0.0, description="Response rate to AI messages")
    session_depth: float = Field(0.0, description="Average messages per session")
    
    # Data classification
    data_classification: DataClassification = Field(DataClassification.ANONYMIZED)
    retention_policy: RetentionPolicy = Field(RetentionPolicy.LONG_TERM)
    
    # Profile metadata
    profile_updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    confidence_score: float = Field(0.5, description="Profile confidence 0-1")
    
    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {PyObjectId: str},
        "json_schema_extra": {
            "example": {
                "total_interactions": 45,
                "active_days": 12,
                "preferred_language": "sw",
                "primary_intent": "agriculture",
                "total_cost": 0.045
            }
        }
    }


class SystemAnalytics(BaseModelWithId):
    """System-level analytics and performance metrics."""
    
    # Time period
    period_start: datetime = Field(..., description="Analytics period start")
    period_end: datetime = Field(..., description="Analytics period end")
    period_type: str = Field(..., description="Period type (hourly, daily, weekly, monthly)")
    
    # Usage metrics
    total_sms_sent: int = Field(0, description="Total SMS sent")
    total_sms_received: int = Field(0, description="Total SMS received")
    unique_users: int = Field(0, description="Unique active users")
    total_queries: int = Field(0, description="Total AI queries")
    
    # Performance metrics
    average_response_time_ms: float = Field(0.0, description="Average response time")
    success_rate: float = Field(0.0, description="Success rate percentage")
    error_rate: float = Field(0.0, description="Error rate percentage")
    
    # Cost metrics
    total_cost: float = Field(0.0, description="Total cost incurred")
    cost_per_query: float = Field(0.0, description="Average cost per query")
    cost_by_provider: Dict[str, float] = Field(default_factory=dict, description="Cost by AI provider")
    
    # Language distribution
    language_distribution: Dict[str, int] = Field(default_factory=dict, description="Queries by language")
    
    # Intent distribution
    intent_distribution: Dict[str, int] = Field(default_factory=dict, description="Queries by intent")
    
    # Geographic distribution
    region_distribution: Dict[str, int] = Field(default_factory=dict, description="Users by region")
    
    # System health
    uptime_percentage: float = Field(0.0, description="System uptime percentage")
    memory_usage_mb: float = Field(0.0, description="Memory usage in MB")
    cpu_usage_percent: float = Field(0.0, description="CPU usage percentage")
    
    # Data classification
    data_classification: DataClassification = Field(DataClassification.PUBLIC)
    retention_policy: RetentionPolicy = Field(RetentionPolicy.LONG_TERM)
    
    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {PyObjectId: str},
        "json_schema_extra": {
            "example": {
                "period_type": "daily",
                "total_sms_sent": 1250,
                "total_sms_received": 1180,
                "unique_users": 89,
                "success_rate": 98.5
            }
        }
    }


class PrivacyAuditLog(BaseModelWithId):
    """Audit log for privacy compliance and data access tracking."""
    
    # Audit event details
    event_type: str = Field(..., description="Type of audit event")
    event_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    
    # Actor information
    actor_type: str = Field(..., description="Type of actor (user, admin, system)")
    actor_id: Optional[str] = Field(None, description="Actor identifier")
    actor_ip: Optional[str] = Field(None, description="Actor IP address")
    
    # Data access details
    data_type: str = Field(..., description="Type of data accessed")
    data_classification: DataClassification = Field(..., description="Data classification")
    user_id_affected: Optional[str] = Field(None, description="Affected user ID")
    
    # Action details
    action: str = Field(..., description="Action performed")
    action_result: str = Field(..., description="Result of action")
    justification: Optional[str] = Field(None, description="Justification for action")
    
    # Compliance metadata
    legal_basis: Optional[str] = Field(None, description="Legal basis for action")
    consent_level: Optional[ConsentLevel] = Field(None, description="Required consent level")
    
    # Technical details
    endpoint: Optional[str] = Field(None, description="API endpoint accessed")
    user_agent: Optional[str] = Field(None, description="User agent string")
    session_id: Optional[str] = Field(None, description="Session identifier")
    
    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {PyObjectId: str},
        "json_schema_extra": {
            "example": {
                "event_type": "data_access",
                "actor_type": "admin",
                "actor_id": "admin123",
                "data_type": "user_profile",
                "data_classification": "sensitive",
                "user_id_affected": "user123",
                "action": "view",
                "action_result": "success",
                "legal_basis": "legitimate_interest"
            }
        }
    }


class DataRetentionPolicy(BaseModel):
    """Data retention policy configuration."""
    
    data_type: str = Field(..., description="Type of data")
    classification: DataClassification = Field(..., description="Data classification")
    retention_period_days: int = Field(..., description="Retention period in days")
    auto_delete: bool = Field(True, description="Auto-delete after retention period")
    archive_before_delete: bool = Field(False, description="Archive before deletion")
    
    # Compliance requirements
    gdpr_compliant: bool = Field(True, description="GDPR compliance")
    hipaa_compliant: bool = Field(False, description="HIPAA compliance")
    encryption_required: bool = Field(True, description="Encryption required")
    
    # Processing rules
    anonymization_required: bool = Field(False, description="Anonymization required")
    pseudonymization_required: bool = Field(False, description="Pseudonymization required")
    consent_required: bool = Field(False, description="Explicit consent required")
    
    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {PyObjectId: str},
        "json_schema_extra": {
            "example": {
                "data_type": "sms_messages",
                "classification": "sensitive",
                "retention_period_days": 1,
                "auto_delete": True,
                "gdpr_compliant": True
            }
        }
    }


class CostEntry(BaseModel):
    """Cost tracking entry for a user action or system event."""
    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    user_id: Optional[str] = Field(None, description="User ID (anonymized or real)")
    cost_type: str = Field(..., description="Type of cost (ai_query, sms_send, etc.)")
    amount: float = Field(..., description="Cost amount in USD")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional context for cost entry")

    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {PyObjectId: str},
        "json_schema_extra": {
            "example": {
                "user_id": "user_123",
                "cost_type": "ai_query",
                "amount": 0.05,
                "timestamp": "2025-06-28T12:00:00Z",
                "metadata": {"provider": "gemini-flash", "tokens": 100}
            }
        }
    }


class UsageMetrics(BaseModel):
    """Aggregated usage and cost metrics for reporting and analytics."""
    total_queries: int = Field(0, description="Total AI queries processed")
    total_sms_sent: int = Field(0, description="Total SMS messages sent")
    total_sms_received: int = Field(0, description="Total SMS messages received")
    total_memory_operations: int = Field(0, description="Total memory operations performed")
    total_cost: float = Field(0.0, description="Total cost in USD")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    breakdown: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Detailed breakdown by type/provider")

    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {PyObjectId: str},
        "json_schema_extra": {
            "example": {
                "total_queries": 100,
                "total_sms_sent": 200,
                "total_sms_received": 180,
                "total_memory_operations": 50,
                "total_cost": 12.34,
                "timestamp": "2025-06-28T12:00:00Z",
                "breakdown": {"ai_query": 8.00, "sms_send": 4.00, "memory_storage": 0.34}
            }
        }
    }


class CostEvent(BaseModelWithId):
    """A single cost/usage event for a user."""
    user_id: str = Field(..., description="User ID")
    event_type: str = Field(..., description="Type of event (ai_query, sms_send, memory, etc.)")
    amount: float = Field(..., description="Cost in USD")
    provider: Optional[str] = Field(None, description="Provider (AI, SMS, etc.)")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional event metadata")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class UserCostLimit(BaseModelWithId):
    """User-specific cost/usage limits in credits."""
    user_id: str = Field(..., description="User ID")
    
    # Credit limits (user-facing)
    daily_credits: int = Field(default_factory=lambda: settings.ai_provider.free_credits_per_day, description="Daily credit limit")
    monthly_credits: int = Field(default_factory=lambda: settings.ai_provider.free_credits_per_day * 30, description="Monthly credit limit")
    
    # USD limits (internal tracking - for cost analysis)
    daily_limit_usd: float = Field(default_factory=lambda: settings.ai_provider.free_credits_per_day * settings.ai_provider.credit_cost_usd, description="Daily cost limit in USD")
    monthly_limit_usd: float = Field(default_factory=lambda: settings.ai_provider.free_credits_per_day * 30 * settings.ai_provider.credit_cost_usd, description="Monthly cost limit in USD")
    
    is_active: bool = Field(True, description="Is limit enforcement active?")
    last_updated: datetime = Field(default_factory=lambda: datetime.now(timezone.utc)) 