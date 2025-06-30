"""
Base models and schemas for SMS-Based AI Chat Service.
Provides common data structures and validation.
"""

from datetime import datetime, timezone
from typing import Optional, Dict, Any, List, Union
from enum import Enum
from pydantic import BaseModel, Field, validator, GetCoreSchemaHandler, GetJsonSchemaHandler, field_serializer, field_validator
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import core_schema
from bson import ObjectId
from dataclasses import dataclass
import re


class PyObjectId(ObjectId):
    """Custom ObjectId type for Pydantic."""
    
    @classmethod
    def __get_pydantic_core_schema__(cls, source_type, handler: GetCoreSchemaHandler):
        return core_schema.no_info_after_validator_function(
            cls.validate,
            core_schema.str_schema()
        )

    @classmethod
    def __get_pydantic_json_schema__(cls, core_schema, handler: GetJsonSchemaHandler) -> JsonSchemaValue:
        return {"type": "string", "format": "objectid"}

    @classmethod
    def validate(cls, v):
        if isinstance(v, ObjectId):
            return str(v)
        if not ObjectId.is_valid(v):
            raise ValueError('Invalid ObjectId')
        return str(ObjectId(v))
    
    def __str__(self) -> str:
        return super().__str__()


class SMSProvider(str, Enum):
    """SMS provider options."""
    AFRICAS_TALKING = "africas_talking"
    TWILIO = "twilio"


class AIProvider(str, Enum):
    """AI provider options."""
    GEMINI_FLASH = "gemini-flash"
    CLAUDE_HAIKU = "claude-haiku"
    GPT4O_MINI = "gpt-4o-mini"


class Language(str, Enum):
    """Supported languages."""
    SWAHILI = "sw"
    ENGLISH = "en"
    YORUBA = "yo"
    HAUSA = "ha"
    LUGANDA = "lg"


class MessageStatus(str, Enum):
    """Message status options."""
    PENDING = "pending"
    RECEIVED = "received"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    QUEUED = "queued"


class MemoryType(str, Enum):
    """Memory system types."""
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    META = "meta"


class PaymentStatus(str, Enum):
    """Payment status options."""
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BaseModelWithId(BaseModel):
    """Base model with MongoDB ObjectId."""
    
    id: str = Field(default_factory=lambda: str(PyObjectId()), alias="_id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None
    
    @field_validator('id', mode='before')
    def ensure_id_is_str(cls, v):
        if isinstance(v, ObjectId):
            return str(v)
        return v

    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {ObjectId: str},
        "json_schema_extra": {
            # your schema here
        }
    }

    @field_serializer('id')
    def serialize_id(self, id: str) -> str:
        return str(id)


class User(BaseModelWithId):
    """User model for SMS service."""
    
    phone_number: str = Field(..., description="User's phone number in international format")
    name: Optional[str] = Field(None, description="User's name if provided")
    language: Language = Field(Language.ENGLISH, description="Preferred language")
    location: Optional[str] = Field(None, description="User's location (city/region)")
    occupation: Optional[str] = Field(None, description="User's occupation (farmer, student, etc.)")
    
    # Account settings
    is_active: bool = Field(True, description="Account status")
    credits_balance: float = Field(0.0, description="Available credits balance")
    total_queries: int = Field(0, description="Total queries made")
    
    # Preferences
    preferences: Dict[str, Any] = Field(default_factory=dict, description="User preferences")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    
    @validator("phone_number")
    def validate_phone_number(cls, v):
        """Validate phone number format."""
        # Remove spaces and special characters
        clean_number = ''.join(filter(str.isdigit, v.replace('+', '')))
        if len(clean_number) < 10:
            raise ValueError("Phone number must be at least 10 digits")
        return f"+{clean_number}"
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "phone_number": "+254712345678",
                "name": "John Farmer",
                "language": "sw",
                "location": "Kakamega",
                "occupation": "farmer",
                "credits_balance": 10.50
            }
        }
    }


class SMSMessage(BaseModelWithId):
    """SMS message model."""
    
    # Message details
    phone_number: str = Field(..., description="Phone number")
    message_content: str = Field(..., description="Message content")
    direction: str = Field(..., description="inbound or outbound")
    
    # Provider details
    provider: SMSProvider = Field(..., description="SMS provider used")
    provider_message_id: Optional[str] = Field(None, description="Provider's message ID")
    
    # Status and timing
    status: MessageStatus = Field(MessageStatus.PENDING, description="Message status")
    sent_at: Optional[datetime] = Field(None, description="When message was sent")
    delivered_at: Optional[datetime] = Field(None, description="When message was delivered")
    
    # Enhanced delivery status
    delivery_status_code: Optional[str] = Field(None, description="Provider-specific status code")
    delivery_error_code: Optional[str] = Field(None, description="Error code if delivery failed")
    delivery_error_message: Optional[str] = Field(None, description="Human-readable error message")
    delivery_attempts: int = Field(0, description="Number of delivery attempts")
    
    # Cost tracking
    cost: Optional[float] = Field(None, description="Cost of sending message")
    
    # Related data
    user_id: Optional[str] = Field(None, description="Associated user ID")
    session_id: Optional[str] = Field(None, description="SMS session ID")
    
    # Enhanced metadata for granular delivery status
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    provider_metadata: Dict[str, Any] = Field(default_factory=dict, description="Provider-specific metadata")
    
    # Delivery history (for tracking status changes)
    status_history: List[Dict[str, Any]] = Field(default_factory=list, description="History of status changes")
    
    @validator("message_content")
    def validate_message_length(cls, v):
        """Validate SMS message length."""
        if len(v) > 1600:  # Allow for concatenated SMS
            raise ValueError("Message too long for SMS")
        return v
    
    def add_status_update(self, new_status: str, timestamp: Optional[datetime] = None, metadata: Optional[Dict[str, Any]] = None):
        """Add a status update to the history."""
        if timestamp is None:
            timestamp = datetime.now(timezone.utc)
        
        self.status_history.append({
            "status": new_status,
            "timestamp": timestamp,
            "metadata": metadata or {}
        })
        self.status = MessageStatus(new_status)
        self.updated_at = timestamp
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "phone_number": "+254712345678",
                "message_content": "Maize price in Nairobi?",
                "direction": "inbound",
                "provider": "africas_talking",
                "status": "delivered",
                "delivery_status_code": "DELIVRD",
                "cost": 0.02
            }
        }
    }


class AIMetaData(BaseModel):
    """AI response metadata for structured output."""
    provider: str = Field(..., description="AI provider used (gemini-flash, claude-haiku, gpt-4o-mini)")
    model: str = Field(..., description="Specific model version used")
    cost: float = Field(..., description="Actual cost charged by provider")
    tokens_used: int = Field(..., description="Total tokens used (input + output)")
    input_tokens: Optional[int] = Field(None, description="Input tokens")
    output_tokens: Optional[int] = Field(None, description="Output tokens")
    latency_ms: float = Field(..., description="Response time in milliseconds")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    request_id: Optional[str] = Field(None, description="Unique request identifier")
    user_id: Optional[str] = Field(None, description="User ID")
    language: Optional[str] = Field(None, description="Detected language")
    query_complexity: Optional[str] = Field(None, description="Query complexity classification")
    confidence_score: Optional[float] = Field(None, description="AI confidence in response")
    fallback_used: bool = Field(False, description="Whether fallback provider was used")
    error_type: Optional[str] = Field(None, description="Error type if any")
    cache_hit: bool = Field(False, description="Whether response came from cache")
    rate_limit_status: Optional[str] = Field(None, description="Rate limit status")
    provider_status: Optional[str] = Field(None, description="Provider health status")
    fact_check_correction: bool = Field(False, description="Whether fact checking corrected the response")
    fact_check_details: Optional[Dict[str, Any]] = Field(None, description="Fact checking details and corrections")


class AIQuery(BaseModelWithId):
    """AI query and response model."""
    
    # Query details
    user_id: str = Field(..., description="User who made the query")
    phone_number: str = Field(..., description="User's phone number")
    original_query: str = Field(..., description="Original user query")
    processed_query: str = Field(..., description="Processed/cleaned query")
    detected_language: Language = Field(..., description="Detected language")
    
    # AI routing
    ai_provider: AIProvider = Field(..., description="AI provider used")
    routing_reason: str = Field(..., description="Why this provider was chosen")
    query_cost: float = Field(..., description="Cost of this query")
    
    # Response
    ai_response: str = Field(..., description="AI generated response")
    formatted_response: str = Field(..., description="SMS-formatted response")
    response_time_ms: float = Field(..., description="Response time in milliseconds")
    
    # Structured response data
    structured_response: Optional[Dict[str, Any]] = Field(None, description="Structured response from AI (message, summary, confidence)")
    
    # Enhanced metadata
    ai_metadata: Optional[AIMetaData] = Field(None, description="Comprehensive AI metadata")
    
    # Quality metrics
    success: bool = Field(True, description="Whether query was successful")
    error_message: Optional[str] = Field(None, description="Error message if failed")
    user_feedback: Optional[int] = Field(None, description="User feedback score 1-5")
    
    # Context
    session_id: str = Field(..., description="Session ID")
    context_used: Dict[str, Any] = Field(default_factory=dict, description="Context data used")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "original_query": "Bei ya mahindi Nairobi?",
                "detected_language": "sw",
                "ai_provider": "gemini-flash",
                "query_cost": 0.00010,
                "ai_response": "Current maize price in Nairobi: KES 45/kg",
                "response_time_ms": 850.5,
                "structured_response": {
                    "message": "Current maize price in Nairobi: KES 45/kg",
                    "summary": "Provided current maize price for Nairobi",
                    "confidence": 0.95
                }
            }
        }
    }


class MemoryEntry(BaseModelWithId):
    """Memory system entry."""
    
    user_id: str = Field(..., description="Associated user")
    memory_type: MemoryType = Field(..., description="Type of memory")
    content: Dict[str, Any] = Field(..., description="Memory content")
    
    # Metadata
    importance_score: float = Field(0.5, description="Importance score 0-1")
    access_count: int = Field(0, description="How many times accessed")
    last_accessed: Optional[datetime] = Field(None, description="Last access time")
    expires_at: Optional[datetime] = Field(None, description="Expiry time")
    
    # Relationships
    related_queries: List[PyObjectId] = Field(default_factory=list, description="Related query IDs")
    tags: List[str] = Field(default_factory=list, description="Memory tags")
    
    @field_serializer('related_queries')
    def serialize_related_queries(self, related_queries: List[PyObjectId]) -> List[str]:
        return [str(q) for q in related_queries]
    
    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {ObjectId: str},
        "json_schema_extra": {
            "example": {
                "user_id": "user123",
                "memory_type": "episodic",
                "content": {"conversation": "User asked about maize prices"},
                "importance_score": 0.7,
                "tags": ["agriculture", "pricing"]
            }
        }
    }


class Payment(BaseModelWithId):
    """Payment transaction model."""
    
    user_id: str = Field(..., description="User making payment")
    phone_number: str = Field(..., description="Payment phone number")
    
    # Transaction details
    amount: float = Field(..., description="Payment amount")
    currency: str = Field("KES", description="Payment currency")
    transaction_type: str = Field(..., description="Type of transaction")
    
    # Provider details
    provider: str = Field("mpesa", description="Payment provider")
    provider_transaction_id: Optional[str] = Field(None, description="Provider transaction ID")
    checkout_request_id: Optional[str] = Field(None, description="M-Pesa checkout request ID")
    
    # Status
    status: PaymentStatus = Field(PaymentStatus.PENDING, description="Payment status")
    completed_at: Optional[datetime] = Field(None, description="Completion time")
    
    # Credits
    credits_purchased: float = Field(..., description="Credits purchased")
    
    # Metadata
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    
    @validator("amount")
    def validate_amount(cls, v):
        """Validate payment amount."""
        if v <= 0:
            raise ValueError("Amount must be positive")
        return round(v, 2)
    
    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {ObjectId: str},
        "json_schema_extra": {
            "example": {
                "user_id": "user123",
                "phone_number": "+254712345678",
                "amount": 100.00,
                "currency": "KES",
                "transaction_type": "credit_purchase",
                "provider": "mpesa",
                "credits_purchased": 50.0
            }
        }
    }


class SessionData(BaseModel):
    """SMS session data for Redis storage."""
    
    user_id: str = Field(..., description="User ID")
    phone_number: str = Field(..., description="Phone number")
    session_id: str = Field(..., description="Session ID")
    
    # Conversation state
    message_count: int = Field(0, description="Messages in this session")
    last_query: Optional[str] = Field(None, description="Last user query")
    last_response: Optional[str] = Field(None, description="Last AI response")
    context: Dict[str, Any] = Field(default_factory=dict, description="Session context")
    
    # Cost tracking
    total_cost: float = Field(0.0, description="Total cost this session")
    query_count: int = Field(0, description="Queries this session")
    
    # Timing
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_activity: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": "507f1f77bcf86cd799439011",
                "phone_number": "+254712345678",
                "session_id": "sess_123456789",
                "message_count": 3,
                "total_cost": 0.00030,
                "query_count": 2
            }
        }
    }


# API Response models
class APIResponse(BaseModel):
    """Standard API response format."""
    
    success: bool = Field(..., description="Operation success status")
    message: str = Field(..., description="Response message")
    data: Optional[Any] = Field(None, description="Response data")
    error: Optional[str] = Field(None, description="Error message if failed")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class HealthCheck(BaseModel):
    """Health check response."""
    
    status: str = Field(..., description="Service status")
    version: str = Field(..., description="Service version")
    uptime: float = Field(..., description="Uptime in seconds")
    dependencies: Dict[str, str] = Field(..., description="Dependency status")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SMSWebhookPayload(BaseModel):
    """Webhook payload from SMS providers."""
    
    # Common fields
    phone_number: str = Field(..., description="Phone number")
    message: str = Field(..., description="Message content")
    timestamp: Optional[str] = Field(None, description="Message timestamp")
    
    # Provider-specific fields
    provider_data: Dict[str, Any] = Field(default_factory=dict, description="Provider-specific data")
    
    @validator("phone_number")
    def normalize_phone_number(cls, v):
        """Normalize phone number format."""
        # Remove spaces and special characters except +
        clean_number = ''.join(filter(str.isdigit, v.replace('+', '')))
        return f"+{clean_number}"


@dataclass
class AIProcessingRequest:
    """AI processing request data."""
    user_id: str
    phone_number: str
    original_message: str
    normalized_message: str
    detected_language: str
    provider: str
    provider_data: Dict[str, Any]
    classification_result: Dict[str, Any]
    timestamp: datetime
    is_interruption: bool = False
    previous_context: Optional[Dict[str, Any]] = None
    user_context: Optional[Dict[str, Any]] = None  # User context from context gathering
    task_id: Optional[str] = None  # Added for test mode tracking


class MongoModel(BaseModel):
    id: PyObjectId = Field(default_factory=PyObjectId, alias="_id")

    model_config = {
        "validate_by_name": True,
        "arbitrary_types_allowed": True,
        "json_encoders": {ObjectId: str},
        "json_schema_extra": {
            # your schema here
        }
    }
    
    @field_serializer('id')
    def serialize_id(self, id: PyObjectId) -> str:
        return str(id)