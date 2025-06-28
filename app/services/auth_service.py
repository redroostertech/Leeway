"""
JWT Authentication Service for SMS AI Platform.
Provides secure token-based authentication for admin users and API access.
"""

import jwt
import hashlib
import secrets
import bcrypt
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, Union
from enum import Enum
import os

from ..core.config import settings
from ..core.logging import logger, log_error
from ..models.base import BaseModelWithId, Field, PyObjectId
from ..models.admin import AdminUser, AdminRole
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel


class UserRole(str, Enum):
    """User roles for access control."""
    VIEWER = "viewer"
    OPERATOR = "operator"
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"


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


class JWTPayload(BaseModel):
    """JWT token payload model."""
    
    user_id: str = Field(..., description="User ID")
    username: str = Field(..., description="Username")
    role: UserRole = Field(..., description="User role")
    token_version: int = Field(..., description="Token version")
    exp: datetime = Field(..., description="Expiration time")
    iat: datetime = Field(..., description="Issued at time")
    jti: str = Field(..., description="JWT ID")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": "507f1f77bcf86cd799439011",
                "username": "admin",
                "role": "admin",
                "token_version": 1,
                "exp": "2024-01-01T12:00:00Z",
                "iat": "2024-01-01T11:00:00Z",
                "jti": "unique_token_id"
            }
        }
    }


class AuthService:
    """JWT Authentication service for admin users."""
    
    def __init__(self):
        self.secret_key = settings.application.jwt_secret_key
        self.algorithm = "HS256"
        self.access_token_expire_minutes = 30
        self.refresh_token_expire_days = 7
        
        # Token blacklist for logout
        self.blacklisted_tokens = set()
        
        # Database connection
        self.mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
        self.db = self.mongo_client.sms_ai_service
        self.admin_users_collection = self.db.admin_users
    
    def hash_password(self, password: str) -> str:
        """Hash password using bcrypt."""
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
        return hashed.decode('utf-8')
    
    def verify_password(self, password: str, password_hash: str) -> bool:
        """Verify password against bcrypt hash."""
        try:
            return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))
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
            # Get user from database
            user_doc = await self.admin_users_collection.find_one({"username": username})
            if not user_doc:
                logger.warning(f"User not found: {username}")
                return None
            
            # Check if user is active
            if not user_doc.get("is_active", True):
                logger.warning(f"Inactive user login attempt: {username}")
                return None
            
            # Check for account lockout
            locked_until = user_doc.get("locked_until")
            if locked_until and datetime.fromisoformat(locked_until) > datetime.now(timezone.utc):
                logger.warning(f"Account locked: {username}")
                return None
            
            # Verify password
            if not self.verify_password(password, user_doc["password_hash"]):
                # Increment failed attempts
                failed_attempts = user_doc.get("failed_attempts", 0) + 1
                await self.admin_users_collection.update_one(
                    {"username": username},
                    {"$set": {"failed_attempts": failed_attempts}}
                )
                
                # Lock account after 5 failed attempts
                if failed_attempts >= 5:
                    lock_until = datetime.now(timezone.utc) + timedelta(minutes=30)
                    await self.admin_users_collection.update_one(
                        {"username": username},
                        {"$set": {"locked_until": lock_until.isoformat()}}
                    )
                    logger.warning(f"Account locked due to failed attempts: {username}")
                
                return None
            
            # Reset failed attempts on successful login
            await self.admin_users_collection.update_one(
                {"username": username},
                {
                    "$set": {
                        "failed_attempts": 0,
                        "locked_until": None,
                        "last_login": datetime.now(timezone.utc).isoformat()
                    }
                }
            )
            
            # Create AdminUser object
            return AdminUser(
                id=str(user_doc["_id"]),
                username=user_doc["username"],
                email=user_doc["email"],
                password_hash=user_doc["password_hash"],
                role=UserRole(user_doc["role"]),
                is_active=user_doc.get("is_active", True),
                last_login=datetime.fromisoformat(user_doc["last_login"]) if user_doc.get("last_login") else None,
                failed_attempts=user_doc.get("failed_attempts", 0),
                locked_until=datetime.fromisoformat(user_doc["locked_until"]) if user_doc.get("locked_until") else None,
                token_version=user_doc.get("token_version", 1)
            )
            
        except Exception as e:
            logger.error(f"Authentication error: {e}")
            return None
    
    async def get_user_by_id(self, user_id: str) -> Optional[AdminUser]:
        """Get user by ID."""
        try:
            # Get user from database
            user_doc = await self.admin_users_collection.find_one({"_id": PyObjectId(user_id)})
            if not user_doc:
                return None
            
            # Create AdminUser object
            return AdminUser(
                id=str(user_doc["_id"]),
                username=user_doc["username"],
                email=user_doc["email"],
                password_hash=user_doc["password_hash"],
                role=UserRole(user_doc["role"]),
                is_active=user_doc.get("is_active", True),
                last_login=datetime.fromisoformat(user_doc["last_login"]) if user_doc.get("last_login") else None,
                failed_attempts=user_doc.get("failed_attempts", 0),
                locked_until=datetime.fromisoformat(user_doc["locked_until"]) if user_doc.get("locked_until") else None,
                token_version=user_doc.get("token_version", 1)
            )
            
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

    async def initialize_default_users(self):
        """Initialize default admin users in database."""
        try:
            # Get admin credentials from environment variables
            admin_password = os.getenv("ADMIN_PASSWORD", "admin123")
            super_admin_password = os.getenv("SUPER_ADMIN_PASSWORD", "superadmin123")
            
            # Check if users already exist
            existing_users = await self.admin_users_collection.find({}).to_list(length=10)
            if existing_users:
                logger.info("Admin users already exist in database")
                return
            
            # Create default admin users
            default_users = [
                {
                    "username": "admin_west",
                    "email": "admin@leeway.ai",
                    "password_hash": self.hash_password(admin_password),
                    "role": UserRole.ADMIN,
                    "is_active": True,
                    "created_at": datetime.now(timezone.utc),
                    "last_login": None,
                    "token_version": 1
                },
                {
                    "username": "admin_vanpelt",
                    "email": "superadmin@leeway.ai", 
                    "password_hash": self.hash_password(super_admin_password),
                    "role": UserRole.ADMIN,
                    "is_active": True,
                    "created_at": datetime.now(timezone.utc),
                    "last_login": None,
                    "token_version": 1
                }
            ]
            
            await self.admin_users_collection.insert_many(default_users)
            logger.info("Default admin users created")
            
        except Exception as e:
            logger.error(f"Failed to initialize default admin users: {e}")


# Global auth service instance
auth_service = AuthService() 