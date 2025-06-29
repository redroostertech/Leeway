"""
FastAPI dependencies for SMS-Based AI Chat Service.
Provides common dependencies for authentication, rate limiting, and validation.
"""

import asyncio
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, Callable
from fastapi import HTTPException, Depends, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials, OAuth2PasswordBearer
import redis.asyncio as redis
import jwt

from ..core.config import settings
from ..core.logging import logger, log_error
from ..services.auth_service import auth_service, AdminUser, UserRole, JWTPayload


# Security scheme
security = HTTPBearer(auto_error=False)

# Redis client for rate limiting
rate_limit_redis: Optional[redis.Redis] = None

# OAuth2 scheme for admin authentication
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/admin/login")


async def get_redis_client() -> redis.Redis:
    """Get Redis client for rate limiting."""
    global rate_limit_redis
    
    if rate_limit_redis is None:
        try:
            rate_limit_redis = redis.from_url(
                settings.database.redis_url,
                encoding="utf-8",
                decode_responses=True
            )
            await rate_limit_redis.ping()
        except Exception as e:
            log_error(e, {"operation": "get_redis_client"})
            raise HTTPException(status_code=503, detail="Rate limiting service unavailable")
    
    return rate_limit_redis


async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Optional[str]:
    """Get current user from JWT token (optional for development)."""
    if settings.application.debug and not credentials:
        return "debug_user"
    
    if not credentials:
        return None
    
    try:
        # Validate JWT token
        jwt_payload = auth_service.verify_token(credentials.credentials)
        if not jwt_payload:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
        
        # Get user from database
        user = await auth_service.get_user_by_id(jwt_payload.user_id)
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="User not found or inactive")
        
        # Check token version (for logout/invalidation)
        if user.token_version != jwt_payload.token_version:
            raise HTTPException(status_code=401, detail="Token has been invalidated")
        
        return user.username
    except HTTPException:
        raise
    except Exception as e:
        log_error(e, {"operation": "get_current_user"})
        raise HTTPException(status_code=401, detail="Invalid authentication credentials")


async def get_current_admin_user(token: str = Depends(oauth2_scheme)) -> AdminUser:
    """Get current admin user from JWT token."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Verify token
    jwt_payload = auth_service.verify_token(token)
    if not jwt_payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Get user from database
    user = await auth_service.get_user_by_id(jwt_payload.user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Check if user is active
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is disabled",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Check token version (for logout/invalidation)
    if user.token_version != jwt_payload.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been invalidated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return user


def require_role(required_role: UserRole):
    """Dependency to require specific user role."""
    def role_checker(current_user: AdminUser = Depends(get_current_admin_user)) -> AdminUser:
        if not auth_service.has_permission(current_user, required_role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {required_role.value}"
            )
        return current_user
    return role_checker


# Role-based dependencies
require_admin = require_role(UserRole.ADMIN)
require_operator = require_role(UserRole.OPERATOR)
require_viewer = require_role(UserRole.VIEWER)


class RateLimiter:
    """Rate limiting for SMS webhooks and API endpoints."""
    
    def __init__(self, requests_per_minute: int = 60, window_minutes: int = 1):
        self.requests_per_minute = requests_per_minute
        self.window_minutes = window_minutes
    
    async def check_rate_limit(self, identifier: str, redis_client: redis.Redis) -> bool:
        """Check if request is within rate limits."""
        try:
            current_time = datetime.now(timezone.utc)
            window_start = current_time - timedelta(minutes=self.window_minutes)
            
            # Use sliding window rate limiting
            key = f"rate_limit:{identifier}"
            
            # Remove old entries
            await redis_client.zremrangebyscore(
                key, 
                0, 
                window_start.timestamp()
            )
            
            # Count current requests
            current_count = await redis_client.zcard(key)
            
            if current_count >= self.requests_per_minute:
                return False
            
            # Add current request
            await redis_client.zadd(
                key, 
                {str(current_time.timestamp()): current_time.timestamp()}
            )
            
            # Set expiry
            await redis_client.expire(key, self.window_minutes * 60 + 10)
            
            return True
            
        except Exception as e:
            log_error(e, {"operation": "check_rate_limit", "identifier": identifier})
            # Allow request if rate limiting fails
            return True


# Rate limiters for different endpoints
sms_rate_limiter = RateLimiter(requests_per_minute=60)  # 60 SMS per minute per phone
api_rate_limiter = RateLimiter(requests_per_minute=100)  # 100 API calls per minute


async def rate_limit_sms(request: Request, redis_client: redis.Redis = Depends(get_redis_client)):
    """Rate limit SMS webhook requests by phone number."""
    try:
        # Extract phone number from request
        if request.method == "POST":
            body = await request.body()
            
            # Try to parse phone number from different webhook formats
            phone_number = None
            
            if "africa" in str(request.url):
                # Africa's Talking webhook
                form_data = await request.form()
                phone_number = form_data.get("from")
            elif "twilio" in str(request.url):
                # Twilio webhook
                form_data = await request.form()
                phone_number = form_data.get("From")
            
            if phone_number:
                # Normalize phone number
                clean_phone = ''.join(filter(str.isdigit, phone_number.replace('+', '')))
                identifier = f"sms:{clean_phone}"
                
                if not await sms_rate_limiter.check_rate_limit(identifier, redis_client):
                    raise HTTPException(
                        status_code=429, 
                        detail="Too many SMS requests. Please try again later."
                    )
    
    except HTTPException:
        raise
    except Exception as e:
        log_error(e, {"operation": "rate_limit_sms"})
        # Allow request if rate limiting fails
        pass


async def rate_limit_api(request: Request, redis_client: redis.Redis = Depends(get_redis_client)):
    """Rate limit API requests by IP address."""
    try:
        # Get client IP
        client_ip = request.client.host
        if not client_ip:
            client_ip = "unknown"
        
        identifier = f"api:{client_ip}"
        
        if not await api_rate_limiter.check_rate_limit(identifier, redis_client):
            raise HTTPException(
                status_code=429,
                detail="Too many API requests. Please try again later."
            )
    
    except HTTPException:
        raise
    except Exception as e:
        log_error(e, {"operation": "rate_limit_api"})
        # Allow request if rate limiting fails
        pass


async def validate_webhook_source(request: Request):
    """Validate that webhook requests come from expected sources."""
    if settings.application.debug:
        return  # Skip validation in debug mode
    
    try:
        client_ip = request.client.host
        user_agent = request.headers.get("User-Agent", "")
        
        # Africa's Talking IP ranges (example - update with actual IPs)
        at_ips = ["52.209.62.207", "34.242.62.86"]  # Example IPs
        
        # Twilio IP ranges (example - update with actual IPs)
        twilio_ips = ["54.172.60.0", "54.244.51.0"]  # Example IPs
        
        # Check if request is from expected webhook source
        if "africa" in str(request.url) and client_ip not in at_ips:
            logger.warning(f"Unexpected Africa's Talking webhook from IP: {client_ip}")
        elif "twilio" in str(request.url) and client_ip not in twilio_ips:
            logger.warning(f"Unexpected Twilio webhook from IP: {client_ip}")
        
    except Exception as e:
        log_error(e, {"operation": "validate_webhook_source"})


async def log_request_details(request: Request):
    """Log detailed request information for debugging."""
    if not settings.application.debug:
        return
    
    try:
        logger.debug(f"Request: {request.method} {request.url}")
        logger.debug(f"Headers: {dict(request.headers)}")
        
        if request.method == "POST":
            # Log body for POST requests (be careful with sensitive data)
            body = await request.body()
            if body:
                logger.debug(f"Body: {body.decode()[:500]}...")  # First 500 chars
    
    except Exception as e:
        log_error(e, {"operation": "log_request_details"})


class WebhookValidator:
    """Validate webhook payloads."""
    
    @staticmethod
    def validate_africas_talking_payload(form_data: Dict[str, str]) -> bool:
        """Validate Africa's Talking webhook payload."""
        required_fields = ["from", "text"]
        
        for field in required_fields:
            if not form_data.get(field):
                return False
        
        # Validate phone number format
        phone = form_data.get("from", "")
        if not phone or len(phone) < 10:
            return False
        
        # Validate message content
        message = form_data.get("text", "")
        if not message or len(message) > 1600:  # SMS length limit
            return False
        
        return True
    
    @staticmethod
    def validate_twilio_payload(form_data: Dict[str, str]) -> bool:
        """Validate Twilio webhook payload."""
        required_fields = ["From", "Body", "MessageSid"]
        
        for field in required_fields:
            if not form_data.get(field):
                return False
        
        # Validate phone number format
        phone = form_data.get("From", "")
        if not phone or len(phone) < 10:
            return False
        
        # Validate message content
        message = form_data.get("Body", "")
        if not message or len(message) > 1600:
            return False
        
        return True


# Dependency for webhook validation
async def validate_africas_talking_webhook(request: Request):
    """Validate Africa's Talking webhook request."""
    try:
        form_data = await request.form()
        
        if not WebhookValidator.validate_africas_talking_payload(dict(form_data)):
            raise HTTPException(status_code=400, detail="Invalid webhook payload")
        
    except HTTPException:
        raise
    except Exception as e:
        log_error(e, {"operation": "validate_at_webhook"})
        raise HTTPException(status_code=400, detail="Invalid webhook request")


async def validate_twilio_webhook(request: Request):
    """Validate Twilio webhook request."""
    try:
        form_data = await request.form()
        
        if not WebhookValidator.validate_twilio_payload(dict(form_data)):
            raise HTTPException(status_code=400, detail="Invalid webhook payload")
        
    except HTTPException:
        raise
    except Exception as e:
        log_error(e, {"operation": "validate_twilio_webhook"})
        raise HTTPException(status_code=400, detail="Invalid webhook request")


# Health check dependency
async def check_service_health() -> Dict[str, Any]:
    """Check health of dependent services."""
    health_status = {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "services": {}
    }
    
    # Check Redis
    try:
        redis_client = await get_redis_client()
        await redis_client.ping()
        health_status["services"]["redis"] = "healthy"
    except Exception as e:
        health_status["services"]["redis"] = f"unhealthy: {str(e)}"
        health_status["status"] = "degraded"
    
    # Check SMS gateway
    try:
        from ..services.sms_gateway import sms_gateway
        available_providers = sms_gateway.get_available_providers()
        if available_providers:
            health_status["services"]["sms_gateway"] = f"healthy ({len(available_providers)} providers)"
        else:
            health_status["services"]["sms_gateway"] = "unhealthy: no providers"
            health_status["status"] = "degraded"
    except Exception as e:
        health_status["services"]["sms_gateway"] = f"unhealthy: {str(e)}"
        health_status["status"] = "degraded"
    
    # Check AI router
    try:
        from ..services.ai_router import ai_router
        available_ai_providers = ai_router.get_available_providers()
        if available_ai_providers:
            health_status["services"]["ai_router"] = f"healthy ({len(available_ai_providers)} providers)"
        else:
            health_status["services"]["ai_router"] = "unhealthy: no providers"
            health_status["status"] = "degraded"
    except Exception as e:
        health_status["services"]["ai_router"] = f"unhealthy: {str(e)}"
        health_status["status"] = "degraded"
    
    return health_status


async def get_current_admin_user_websocket(websocket) -> Optional[AdminUser]:
    """Get current admin user for WebSocket connections (simplified auth)."""
    # For now, allow all WebSocket connections for webhook tester
    # In production, you might want to implement token-based authentication
    # via query parameters or headers
    try:
        # You could extract token from query parameters like:
        # token = websocket.query_params.get("token")
        # if token:
        #     # Validate token and return user
        #     pass
        
        # For development, allow all connections
        return None
        
    except Exception as e:
        logger.error(f"Error authenticating WebSocket: {e}")
        return None