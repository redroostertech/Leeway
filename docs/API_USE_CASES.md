# SMS-Based AI Chat Service API - Use Cases & Documentation

## Table of Contents
1. [Overview](#overview)
2. [Architecture & Components](#architecture--components)
3. [Authentication & Authorization](#authentication--authorization)
4. [SMS Webhook Integration](#sms-webhook-integration)
5. [Admin Portal API](#admin-portal-api)
6. [User API](#user-api)
7. [Health & Monitoring](#health--monitoring)
8. [Cost Management](#cost-management)
9. [Analytics & Reporting](#analytics--reporting)
10. [Error Handling](#error-handling)
11. [Rate Limiting](#rate-limiting)
12. [Production Deployment](#production-deployment)

---

## Overview

The SMS-Based AI Chat Service is a production-ready AI-powered SMS gateway designed for Africa, providing cost-optimized AI routing with memory management, multi-language support, and comprehensive analytics.

**Key Features:**
- Multi-provider SMS integration (Africa's Talking, Twilio)
- AI provider routing (Gemini Flash, Claude Haiku, GPT-4o-mini)
- Memory management for contextual conversations
- Multi-language support (Swahili, English, Yoruba, Hausa, Luganda)
- Cost tracking and user limits
- GDPR/HIPAA compliant analytics
- Admin portal for system management

---

## Architecture & Components

### Core Services (Reference: `app/services/`)

| Service | File | Purpose |
|---------|------|---------|
| **SMS Gateway** | `sms_gateway.py` | Handles SMS sending/receiving via multiple providers |
| **AI Router** | `ai_router.py` | Routes queries to optimal AI providers with fallback |
| **Memory Manager** | `memory_manager.py` | Manages user context and conversation history |
| **Language Service** | `language_service.py` | Detects language and processes text |
| **Analytics Service** | `analytics_service.py` | Tracks user behavior and system metrics |
| **Cost Tracker** | `cost_tracker.py` | Manages costs and user limits |
| **Auth Service** | `auth_service.py` | Handles admin authentication and authorization |

### API Layers (Reference: `app/api/`)

| Layer | File | Endpoints |
|-------|------|-----------|
| **Webhooks** | `webhooks.py` | SMS incoming/outgoing webhooks |
| **Admin** | `admin.py` | Admin portal and system management |
| **User** | `user.py` | User data access (SMS history, costs) |
| **Health** | `health.py` | System health and monitoring |

---

## Authentication & Authorization

### Admin Authentication

**Reference:** `app/services/auth_service.py`, `app/api/dependencies.py`

#### Login Flow
```python
# POST /admin/auth/login
{
    "username": "admin",
    "password": "secure_password"
}

# Response
{
    "access_token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
    "refresh_token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
    "token_type": "bearer",
    "expires_in": 3600,
    "user": {
        "username": "admin",
        "email": "admin@leeway.ai",
        "role": "admin"
    }
}
```

#### Role-Based Access Control
```python
# UserRole enum (Reference: app/services/auth_service.py:21-26)
class UserRole(str, Enum):
    VIEWER = "viewer"        # Read-only access
    OPERATOR = "operator"    # Limited management
    ADMIN = "admin"          # Full management
    SUPER_ADMIN = "super_admin"  # System administration
```

#### Protected Endpoints
```python
# Reference: app/api/dependencies.py:123-138
def require_role(required_role: UserRole):
    """Role-based access control decorator"""
    pass

require_admin = require_role(UserRole.ADMIN)
require_operator = require_role(UserRole.OPERATOR)
require_viewer = require_role(UserRole.VIEWER)
```

### User Authentication

**Reference:** `app/api/user.py:18-53`

Users can authenticate via:
1. **JWT Token** (for admin users accessing user data)
2. **X-User-ID Header** (API key authentication)
3. **X-Phone-Number Header** (SMS-based authentication)

```python
# Example user API call
curl -H "X-User-ID: sms_user_254712345678" \
     -H "X-Phone-Number: +254712345678" \
     http://localhost:8000/user/api/sms-messages
```

---

## SMS Webhook Integration

### Africa's Talking Webhook

**Reference:** `app/api/webhooks.py:326-377`

#### Endpoint
```
POST /api/v1/webhooks/sms/at
```

#### Expected Payload
```python
# Reference: app/api/webhooks.py:284-301
{
    "from": "+254712345678",
    "to": "12345",
    "text": "Maize price in Nairobi?",
    "date": "2024-01-01 12:00:00",
    "id": "ATXid_123456789",
    "linkId": "link_123456789"
}
```

#### Processing Flow
```python
# Reference: app/api/webhooks.py:34-229
class SMSProcessor:
    @staticmethod
    async def process_sms_message(phone_number: str, message_content: str, 
                                provider: str, provider_data: Dict[str, Any] = None):
        # 1. Log incoming SMS
        # 2. Check consent commands
        # 3. Process language detection
        # 4. Build memory context
        # 5. Route through AI with fallback
        # 6. Format response for SMS
        # 7. Send SMS response
        # 8. Track costs and analytics
        # 9. Store in memory
```

### Twilio Webhook

**Reference:** `app/api/webhooks.py:378-427`

#### Endpoint
```
POST /api/v1/webhooks/sms/twilio
```

#### Expected Payload
```python
{
    "From": "+254712345678",
    "To": "+1234567890",
    "Body": "Maize price in Nairobi?",
    "MessageSid": "SM1234567890",
    "AccountSid": "AC1234567890"
}
```

### Delivery Reports

**Reference:** `app/api/webhooks.py:428-565`

Both providers support delivery status webhooks:
- `POST /api/v1/webhooks/sms/delivery/at` (Africa's Talking)
- `POST /api/v1/webhooks/sms/delivery/twilio` (Twilio)

---

## Admin Portal API

### Authentication Endpoints

**Reference:** `app/api/admin.py:37-179`

#### Login
```python
# POST /admin/auth/login
# Form data: username, password
```

#### Logout
```python
# POST /admin/auth/logout
# Requires: Authorization: Bearer <token>
```

#### Token Refresh
```python
# POST /admin/auth/refresh
# Requires: Authorization: Bearer <refresh_token>
```

#### Current User Info
```python
# GET /admin/auth/me
# Returns: username, email, role, is_active, last_login
```

### System Statistics

**Reference:** `app/api/admin.py:181-224`

#### Dashboard Stats
```python
# GET /admin/api/stats
# Returns: SMS counts, AI queries, system health, uptime, memory/CPU usage
```

#### Analytics Data
```python
# GET /admin/api/analytics?period_days=7
# Returns: User activity, language distribution, intent analysis
```

#### Cost Data
```python
# GET /admin/api/costs?period_days=7
# Returns: Cost breakdown, daily trends, provider comparison
```

### User Management

**Reference:** `app/api/admin.py:536-669`

#### List User Limits
```python
# GET /admin/api/user-limits?skip=0&limit=20&user_id=optional
# Returns: Paginated list of user cost limits
```

#### Update User Limits
```python
# PUT /admin/api/user-limits/{user_id}?daily_limit=10.0&monthly_limit=100.0&is_active=true
# Updates user's cost limits and activation status
```

#### List SMS Messages
```python
# GET /admin/api/sms-messages?skip=0&limit=20&phone_number=optional&status=optional
# Returns: Paginated list of SMS messages with filtering
```

#### Get SMS Message Details
```python
# GET /admin/api/sms-messages/{provider_message_id}
# Returns: Detailed SMS message with delivery status
```

### System Management

**Reference:** `app/api/admin.py:323-430`

#### System Health
```python
# GET /admin/api/health
# Returns: Database status, service health, memory usage
```

#### Data Cleanup
```python
# POST /admin/api/cleanup
# Triggers data retention policy cleanup (requires operator role)
```

#### Privacy Compliance
```python
# GET /admin/api/privacy
# Returns: GDPR compliance status, data retention policies
```

---

## User API

### SMS Message History

**Reference:** `app/api/user.py:67-111`

#### List User SMS Messages
```python
# GET /user/api/sms-messages?skip=0&limit=20&status=optional&direction=optional
# Authentication: X-User-ID, X-Phone-Number, or Authorization header
# Returns: Paginated list of user's SMS messages
```

### Cost Tracking

**Reference:** `app/api/user.py:136-233`

#### List Cost Events
```python
# GET /user/api/cost-events?skip=0&limit=20&event_type=optional
# Returns: Paginated list of user's cost events
```

#### Cost Summary
```python
# GET /user/api/cost-summary?period=daily
# Returns: Usage summary, limits, breakdown by event type
```

---

## Health & Monitoring

### Health Check Endpoints

**Reference:** `app/api/health.py:93-104`

#### Basic Health Check
```python
# GET /api/v1/health
# Returns: Service status, timestamp, version
```

#### Detailed Health Check
```python
# GET /api/v1/health/detailed
# Returns: Database connectivity, service dependencies, system metrics
```

### System Metrics

**Reference:** `app/api/health.py:48-92`

#### Memory Usage
```python
# GET /api/v1/health/memory
# Returns: Memory usage summary, Redis stats, cleanup status
```

#### Service Status
```python
# GET /api/v1/health/services
# Returns: SMS gateway, AI router, language service status
```

---

## Cost Management

### Cost Tracking Models

**Reference:** `app/models/analytics.py:313-379`

```python
class CostEvent(BaseModelWithId):
    user_id: str
    event_type: str  # ai_query, sms_send, memory, etc.
    amount: float
    provider: Optional[str]
    metadata: Dict[str, Any]
    timestamp: datetime

class UserCostLimit(BaseModelWithId):
    user_id: str
    daily_limit: float = 10.0
    monthly_limit: float = 100.0
    is_active: bool = True
```

### Cost Estimation

**Reference:** `app/services/cost_tracker.py`

```python
# Estimate AI cost before processing
estimated_tokens = len(query.split()) * 2
estimated_cost = await cost_tracker.estimate_ai_cost("gemini-flash", estimated_tokens)

# Check if user can afford
can_afford = await cost_tracker.can_user_afford_query(user_id, estimated_cost)
```

### Cost Recording

```python
# Record AI query cost
await cost_tracker.record_ai_cost(
    user_id, provider, tokens, cost, query_type
)

# Record SMS cost
await cost_tracker.record_sms_cost(
    user_id, provider, message_count, cost, phone_number
)
```

---

## Analytics & Reporting

### Analytics Models

**Reference:** `app/models/analytics.py`

```python
class AnonymizedUserActivity(BaseModelWithId):
    user_hash: str  # SHA-256 hash of user ID
    activity_type: str
    activity_category: str
    query_intent: Optional[str]
    language_used: Optional[str]
    ai_provider_used: Optional[str]
    cost_incurred: Optional[float]

class UserBehaviorProfile(BaseModelWithId):
    user_hash: str
    total_interactions: int
    preferred_language: Optional[str]
    primary_intent: Optional[str]
    total_cost: float

class SystemAnalytics(BaseModelWithId):
    period_start: datetime
    period_end: datetime
    total_sms_sent: int
    total_queries: int
    success_rate: float
    average_response_time_ms: float
```

### Analytics Tracking

**Reference:** `app/services/analytics_service.py:387-446`

```python
# Track user activity
analytics_context = AnalyticsContext(
    user_id=user_id,
    phone_number=phone_number,
    session_id=session_id,
    query=query,
    response=response,
    ai_provider=provider,
    cost=cost,
    latency_ms=latency,
    success=success,
    detected_language=language,
    query_intent=intent,
    location=location
)

await analytics_service.track_user_activity(analytics_context)
```

### Data Retention Policies

**Reference:** `app/models/analytics.py:281-312`

```python
class DataRetentionPolicy(BaseModel):
    data_type: str
    classification: DataClassification
    retention_period_days: int
    auto_delete: bool
    archive_before_delete: bool
    gdpr_compliant: bool
    hipaa_compliant: bool
    encryption_required: bool
```

---

## Error Handling

### Standard Error Response

**Reference:** `app/models/base.py:369-378`

```python
class APIResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Any]
    error: Optional[str]
    timestamp: datetime
```

### HTTP Status Codes

| Code | Meaning | Usage |
|------|---------|-------|
| 200 | Success | Successful operations |
| 201 | Created | Resource created |
| 400 | Bad Request | Invalid input data |
| 401 | Unauthorized | Missing or invalid authentication |
| 403 | Forbidden | Insufficient permissions |
| 404 | Not Found | Resource not found |
| 429 | Too Many Requests | Rate limit exceeded |
| 500 | Internal Server Error | Server error |

### Exception Handling

**Reference:** `app/main.py:95-124`

```python
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": exc.detail,
            "status_code": exc.status_code
        }
    )
```

---

## Rate Limiting

### Rate Limiter Implementation

**Reference:** `app/api/dependencies.py:47-185`

```python
class RateLimiter:
    def __init__(self, requests_per_minute: int):
        self.requests_per_minute = requests_per_minute

    async def check_rate_limit(self, identifier: str, redis_client: redis.Redis) -> bool:
        # Check if user has exceeded rate limit
        pass
```

### Rate Limits

| Endpoint Type | Limit | Window |
|---------------|-------|--------|
| SMS Webhooks | 60 requests/minute | Per phone number |
| API Endpoints | 100 requests/minute | Per IP address |
| Admin API | 200 requests/minute | Per user |

### Rate Limit Headers

```python
# Response headers include:
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 45
X-RateLimit-Reset: 1640995200
```

---

## Production Deployment

### Environment Configuration

**Reference:** `app/core/config.py`

```bash
# Required environment variables
DATABASE_MONGODB_URL=mongodb://localhost:27017/sms_ai_service
DATABASE_REDIS_URL=redis://localhost:6379/0
SECRET_KEY=your-secret-key-here
SMS_AFRICAS_TALKING_API_KEY=your-api-key
SMS_TWILIO_ACCOUNT_SID=your-account-sid
SMS_TWILIO_AUTH_TOKEN=your-auth-token
AI_GEMINI_API_KEY=your-gemini-key
AI_CLAUDE_API_KEY=your-claude-key
AI_OPENAI_API_KEY=your-openai-key
```

### Docker Deployment

**Reference:** `docker-compose.yml`, `Dockerfile`

```bash
# Build and run with Docker Compose
docker-compose up -d

# Or build manually
docker build -t sms-ai-service .
docker run -p 8000:8000 sms-ai-service
```

### Health Monitoring

**Reference:** `scripts/health_check.sh`

```bash
# Health check script
#!/bin/bash
curl -f http://localhost:8000/api/v1/health || exit 1
```

### Logging

**Reference:** `app/core/logging.py`

```python
# Structured logging with context
logger.info("SMS received", extra={
    "phone_number": phone_number,
    "provider": provider,
    "message_length": len(message)
})

log_error(exception, {
    "operation": "process_sms",
    "user_id": user_id,
    "provider": provider
})
```

---

## Integration Examples

### 1. SMS Provider Integration

```python
# Africa's Talking webhook handler
async def handle_at_webhook(request: Request):
    form_data = await request.form()
    phone_number = form_data.get("from")
    message = form_data.get("text")
    
    # Process through AI pipeline
    result = await SMSProcessor.process_sms_message(
        phone_number, message, "africas_talking"
    )
    
    return "Success"
```

### 2. Admin Dashboard Integration

```javascript
// Frontend API calls
const response = await fetch('/admin/api/stats', {
    headers: {
        'Authorization': `Bearer ${token}`
    }
});

const data = await response.json();
if (data.success) {
    updateDashboard(data.data);
}
```

### 3. Cost Monitoring

```python
# Monitor user costs
async def check_user_limits(user_id: str):
    user_limit = await cost_tracker.get_user_limit(user_id)
    daily_usage = await cost_tracker.get_user_usage(user_id, "daily")
    
    if daily_usage >= user_limit.daily_limit:
        # Send warning or block further requests
        pass
```

---

## Security Considerations

### 1. Webhook Signature Verification

**Reference:** `app/api/webhooks.py:284-325`

```python
# Verify Africa's Talking signature
def verify_africas_talking_signature(request_body: bytes, signature: str) -> bool:
    expected_signature = hmac.new(
        settings.sms.africas_talking_api_key.encode(),
        request_body,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(signature, expected_signature)
```

### 2. Input Validation

```python
# Phone number validation
@validator("phone_number")
def validate_phone_number(cls, v):
    clean_number = ''.join(filter(str.isdigit, v.replace('+', '')))
    if len(clean_number) < 10:
        raise ValueError("Phone number must be at least 10 digits")
    return f"+{clean_number}"
```

### 3. Data Anonymization

**Reference:** `app/services/analytics_service.py:175-220`

```python
@staticmethod
def anonymize_phone_number(phone_number: str) -> str:
    # Keep country code and last 2 digits, mask the rest
    clean_number = ''.join(filter(str.isdigit, phone_number.replace('+', '')))
    country_code = clean_number[:2] if clean_number.startswith('25') else clean_number[:1]
    last_two = clean_number[-2:]
    masked = '*' * (len(clean_number) - len(country_code) - 2)
    return f"+{country_code}{masked}{last_two}"
```

---

## Testing

### API Testing

```python
# Test SMS webhook
def test_africas_talking_webhook():
    response = client.post("/api/v1/webhooks/sms/at", data={
        "from": "+254712345678",
        "text": "Hello",
        "to": "12345"
    })
    assert response.status_code == 200
    assert response.text == "Success"
```

### Load Testing

```bash
# Test rate limiting
ab -n 1000 -c 10 http://localhost:8000/api/v1/health
```

---

## Troubleshooting

### Common Issues

1. **SMS Not Delivered**
   - Check provider credentials
   - Verify webhook signature
   - Check rate limits

2. **AI Response Failures**
   - Verify AI provider API keys
   - Check cost limits
   - Review fallback configuration

3. **Database Connection Issues**
   - Verify MongoDB/Redis URLs
   - Check network connectivity
   - Review connection pool settings

### Debug Mode

**Reference:** `app/core/config.py`

```python
# Enable debug mode for detailed logging
DEBUG = True
LOG_LEVEL = "DEBUG"
```

---

## Conclusion

This SMS-Based AI Chat Service provides a comprehensive, production-ready solution for AI-powered SMS interactions. The API is designed with security, scalability, and cost management in mind, making it suitable for deployment in African markets with varying connectivity and cost constraints.

For additional support or feature requests, refer to the project documentation and issue tracker. 