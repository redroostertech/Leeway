"""
JWT Authentication Service for SMS AI Platform.
Provides secure token-based authentication for admin users and API access.
"""

import jwt
import hashlib
import secrets
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, Union
from enum import Enum

from ..core.config import settings
from ..core.logging import logger
from ..models.base import BaseModelWithId, Field, PyObjectId


class UserRole(str, Enum):
    """User roles for access control."""
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


class AdminUser(BaseModelWithId):
    """Admin user model for authentication."""
    
    id: Optional[str] = Field(None, description="User ID (username for now)")
    username: str = Field(..., description="Unique username")
    email: str = Field(..., description="Email address")
    password_hash: str = Field(..., description="Hashed password")
    role: UserRole = Field(UserRole.VIEWER, description="User role")
    is_active: bool = Field(True, description="Account status")
    last_login: Optional[datetime] = Field(None, description="Last login time")
    failed_attempts: int = Field(0, description="Failed login attempts")
    locked_until: Optional[datetime] = Field(None, description="Account lock expiry")
    
    # JWT settings
    token_version: int = Field(1, description="Token version for invalidation")
    
    model_config = {
        "arbitrary_types_allowed": True,
        "json_encoders": {PyObjectId: str},
        "json_schema_extra": {
            "example": {
                "username": "admin",
                "email": "admin@leeway.ai",
                "role": "admin",
                "is_active": True
            }
        }
    }


class JWTPayload(BaseModelWithId):
    """JWT token payload model."""
    
    user_id: str = Field(..., description="User ID")
    username: str = Field(..., description="Username")
    role: UserRole = Field(..., description="User role")
    token_version: int = Field(..., description="Token version")
    exp: datetime = Field(..., description="Expiration time")
    iat: datetime = Field(..., description="Issued at time")
    jti: str = Field(..., description="JWT ID")


class AuthService:
    """JWT Authentication service for admin users."""
    
    def __init__(self):
        self.secret_key = settings.application.secret_key
        self.algorithm = "HS256"
        self.access_token_expire_minutes = 30
        self.refresh_token_expire_days = 7
        
        # Token blacklist for logout
        self.blacklisted_tokens = set()
    
    def hash_password(self, password: str) -> str:
        """Hash password using bcrypt-like approach."""
        salt = secrets.token_hex(16)
        hash_obj = hashlib.sha256()
        hash_obj.update((password + salt).encode())
        return f"{salt}${hash_obj.hexdigest()}"
    
    def verify_password(self, password: str, password_hash: str) -> bool:
        """Verify password against hash."""
        try:
            salt, hash_value = password_hash.split('$', 1)
            hash_obj = hashlib.sha256()
            hash_obj.update((password + salt).encode())
            return hash_obj.hexdigest() == hash_value
        except Exception:
            return False
    
    def create_access_token(self, user: AdminUser) -> str:
        """Create JWT access token."""
        payload = {
            "user_id": str(user.id),
            "username": user.username,
            "role": user.role.value,
            "token_version": user.token_version,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=self.access_token_expire_minutes),
            "iat": datetime.now(timezone.utc),
            "jti": secrets.token_hex(16)
        }
        
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        logger.info(f"Created access token for user: {user.username}")
        return token
    
    def create_refresh_token(self, user: AdminUser) -> str:
        """Create JWT refresh token."""
        payload = {
            "user_id": str(user.id),
            "username": user.username,
            "token_version": user.token_version,
            "exp": datetime.now(timezone.utc) + timedelta(days=self.refresh_token_expire_days),
            "iat": datetime.now(timezone.utc),
            "jti": secrets.token_hex(16),
            "type": "refresh"
        }
        
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        logger.info(f"Created refresh token for user: {user.username}")
        return token
    
    def verify_token(self, token: str) -> Optional[JWTPayload]:
        """Verify and decode JWT token."""
        try:
            # Check if token is blacklisted
            if token in self.blacklisted_tokens:
                logger.warning("Attempted to use blacklisted token")
                return None
            
            # Decode token
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            
            # Validate required fields
            required_fields = ["user_id", "username", "role", "token_version", "exp", "iat", "jti"]
            for field in required_fields:
                if field not in payload:
                    logger.warning(f"Missing required field in token: {field}")
                    return None
            
            # Convert to JWTPayload model
            jwt_payload = JWTPayload(
                user_id=payload["user_id"],
                username=payload["username"],
                role=UserRole(payload["role"]),
                token_version=payload["token_version"],
                exp=datetime.fromtimestamp(payload["exp"], tz=timezone.utc),
                iat=datetime.fromtimestamp(payload["iat"], tz=timezone.utc),
                jti=payload["jti"]
            )
            
            logger.debug(f"Token verified for user: {jwt_payload.username}")
            return jwt_payload
            
        except jwt.ExpiredSignatureError:
            logger.warning("Token expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid token: {e}")
            return None
        except Exception as e:
            logger.error(f"Token verification error: {e}")
            return None
    
    def blacklist_token(self, token: str):
        """Add token to blacklist (for logout)."""
        self.blacklisted_tokens.add(token)
        logger.info("Token blacklisted")
    
    def is_token_blacklisted(self, token: str) -> bool:
        """Check if token is blacklisted."""
        return token in self.blacklisted_tokens
    
    async def authenticate_user(self, username: str, password: str) -> Optional[AdminUser]:
        """Authenticate user with username and password."""
        try:
            # Check for account lockout
            # TODO: Replace with database lookup
            # For now, use hardcoded admin users
            admin_users = {
                "admin_west": {
                    "email": "michael.westbrooks@redroostertec.com",
                    "password": "RedBoyz2!",
                    "role": UserRole.ADMIN
                },
                "admin_vanpelt": {
                    "email": "ron.vanpelt@redroostertec.com", 
                    "password": "RedBoyz2!",
                    "role": UserRole.ADMIN
                },
                "admin": {
                    "email": "admin@leeway.ai",
                    "password": "admin123",
                    "role": UserRole.ADMIN
                }
            }
            
            if username in admin_users:
                user_data = admin_users[username]
                if password == user_data["password"]:
                    return AdminUser(
                        id=username,  # Use username as ID for consistency
                        username=username,
                        email=user_data["email"],
                        password_hash=self.hash_password(password),
                        role=user_data["role"],
                        is_active=True,
                        last_login=datetime.now(timezone.utc)
                    )
            return None
            
        except Exception as e:
            logger.error(f"Authentication error: {e}")
            return None
    
    async def get_user_by_id(self, user_id: str) -> Optional[AdminUser]:
        """Get user by ID."""
        try:
            # TODO: Replace with database lookup
            # For now, return admin users by ID mapping
            admin_users = {
                "admin_west": {
                    "email": "michael.westbrooks@redroostertec.com",
                    "role": UserRole.ADMIN
                },
                "admin_vanpelt": {
                    "email": "ron.vanpelt@redroostertec.com",
                    "role": UserRole.ADMIN
                },
                "admin": {
                    "email": "admin@leeway.ai",
                    "role": UserRole.ADMIN
                }
            }
            
            # Check if user_id matches any username (since we use username as ID)
            if user_id in admin_users:
                user_data = admin_users[user_id]
                return AdminUser(
                    id=user_id,  # Use the same ID that was stored
                    username=user_id,
                    email=user_data["email"],
                    password_hash=self.hash_password("placeholder"),  # Not used for lookup
                    role=user_data["role"],
                    is_active=True
                )
            return None
            
        except Exception as e:
            logger.error(f"Get user error: {e}")
            return None
    
    def has_permission(self, user: AdminUser, required_role: UserRole) -> bool:
        """Check if user has required role permission."""
        role_hierarchy = {
            UserRole.ADMIN: 3,
            UserRole.OPERATOR: 2,
            UserRole.VIEWER: 1
        }
        
        user_level = role_hierarchy.get(user.role, 0)
        required_level = role_hierarchy.get(required_role, 0)
        
        return user_level >= required_level


# Global auth service instance
auth_service = AuthService() 