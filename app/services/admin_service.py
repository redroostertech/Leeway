"""
Admin service for super admin portal authentication and management.
"""

import hashlib
import secrets
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, List
from fastapi import HTTPException, Request
import jwt

from ..core.config import settings
from ..core.logging import logger
from ..models.admin import (
    AdminUser, AdminSession, AdminRole, AdminStats, AdminActivityLog
)


class AdminService:
    """Admin authentication and management service."""
    
    def __init__(self):
        self.sessions: Dict[str, AdminSession] = {}
        self.users: Dict[str, AdminUser] = {}
        self._initialize_default_users()
    
    def _initialize_default_users(self):
        """Initialize default admin users."""
        # Hash passwords using SHA-256
        password_hash = hashlib.sha256("RedBoyz2!".encode()).hexdigest()
        
        # Create default admin users
        self.users = {
            "admin_west": AdminUser(
                username="admin_west",
                email="michael.westbrooks@redroostertec.com",
                password_hash=password_hash,
                role=AdminRole.ADMIN
            ),
            "admin_vanpelt": AdminUser(
                username="admin_vanpelt",
                email="ron.vanpelt@redroostertec.com",
                password_hash=password_hash,
                role=AdminRole.ADMIN
            )
        }
        logger.info("Admin users initialized")
    
    def _hash_password(self, password: str) -> str:
        """Hash password using SHA-256."""
        return hashlib.sha256(password.encode()).hexdigest()
    
    def _verify_password(self, password: str, password_hash: str) -> bool:
        """Verify password against hash."""
        return self._hash_password(password) == password_hash
    
    def _generate_token(self) -> str:
        """Generate secure session token."""
        return secrets.token_urlsafe(32)
    
    def _create_jwt_token(self, username: str, role: AdminRole) -> str:
        """Create JWT token for admin session."""
        payload = {
            "username": username,
            "role": role.value,
            "exp": datetime.utcnow() + timedelta(days=30),
            "iat": datetime.utcnow()
        }
        return jwt.encode(payload, settings.application.jwt_secret_key, algorithm="HS256")
    
    def _verify_jwt_token(self, token: str) -> Optional[Dict]:
        """Verify JWT token and return payload."""
        try:
            payload = jwt.decode(token, settings.application.jwt_secret_key, algorithms=["HS256"])
            return payload
        except jwt.ExpiredSignatureError:
            return None
        except jwt.InvalidTokenError:
            return None
    
    async def authenticate_user(self, username: str, password: str) -> Optional[AdminUser]:
        """Authenticate admin user."""
        user = self.users.get(username)
        if not user or not user.is_active:
            return None
        
        if not self._verify_password(password, user.password_hash):
            return None
        
        return user
    
    async def login(self, username: str, password: str, request: Request) -> Dict:
        """Login admin user and create session."""
        user = await self.authenticate_user(username, password)
        if not user:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        # Generate session token
        token = self._generate_token()
        jwt_token = self._create_jwt_token(username, user.role)
        
        # Create session
        session = AdminSession(
            token=token,
            username=username,
            role=user.role,
            expires_at=datetime.utcnow() + timedelta(days=30)
        )
        
        self.sessions[token] = session
        
        # Update user last login
        user.last_login = datetime.utcnow()
        user.session_expires = session.expires_at
        
        # Log activity
        await self.log_activity(
            username=username,
            action="login",
            details={"ip": request.client.host if request.client else None},
            request=request
        )
        
        return {
            "success": True,
            "message": "Login successful",
            "token": jwt_token,
            "user": {
                "username": user.username,
                "email": user.email,
                "role": user.role.value
            }
        }
    
    async def verify_session(self, token: str) -> Optional[AdminUser]:
        """Verify admin session token."""
        # First try JWT token
        jwt_payload = self._verify_jwt_token(token)
        if jwt_payload:
            username = jwt_payload.get("username")
            user = self.users.get(username)
            if user and user.is_active:
                return user
        
        # Fallback to session token
        session = self.sessions.get(token)
        if not session or session.expires_at < datetime.utcnow():
            return None
        
        user = self.users.get(session.username)
        if not user or not user.is_active:
            return None
        
        return user
    
    async def logout(self, token: str, request: Request) -> Dict:
        """Logout admin user and invalidate session."""
        # Try to get user from token
        user = await self.verify_session(token)
        if user:
            # Log activity
            await self.log_activity(
                username=user.username,
                action="logout",
                request=request
            )
        
        # Remove session
        if token in self.sessions:
            del self.sessions[token]
        
        return {"success": True, "message": "Logout successful"}
    
    async def get_stats(self) -> AdminStats:
        """Get system statistics for admin dashboard."""
        # This would typically fetch real data from your services
        # For now, returning mock data
        return AdminStats(
            total_sms_sent=1250,
            total_sms_received=1180,
            active_conversations=45,
            ai_queries_today=89,
            system_health="healthy",
            uptime_seconds=int(time.time()) % 86400,  # Mock uptime
            memory_usage_mb=256.5,
            cpu_usage_percent=12.3
        )
    
    async def get_activity_logs(self, limit: int = 100) -> List[AdminActivityLog]:
        """Get recent activity logs."""
        # This would typically fetch from database
        # For now, returning mock data
        return [
            AdminActivityLog(
                username="admin_west",
                action="login",
                timestamp=datetime.utcnow() - timedelta(minutes=5),
                ip_address="192.168.1.100"
            ),
            AdminActivityLog(
                username="admin_vanpelt",
                action="viewed_stats",
                timestamp=datetime.utcnow() - timedelta(minutes=15),
                ip_address="192.168.1.101"
            )
        ]
    
    async def log_activity(
        self, 
        username: str, 
        action: str, 
        details: Optional[Dict] = None,
        request: Optional[Request] = None
    ):
        """Log admin activity."""
        log_entry = AdminActivityLog(
            username=username,
            action=action,
            details=details,
            ip_address=request.client.host if request and request.client else None,
            user_agent=request.headers.get("user-agent") if request else None
        )
        
        # In a real implementation, this would be stored in database
        logger.info(f"Admin activity: {username} - {action}")
    
    async def cleanup_expired_sessions(self):
        """Clean up expired sessions."""
        current_time = datetime.utcnow()
        expired_tokens = [
            token for token, session in self.sessions.items()
            if session.expires_at < current_time
        ]
        
        for token in expired_tokens:
            del self.sessions[token]
        
        if expired_tokens:
            logger.info(f"Cleaned up {len(expired_tokens)} expired admin sessions")


# Global admin service instance
admin_service = AdminService() 