"""
Admin service for super admin portal authentication and management.
"""

import hashlib
import secrets
import bcrypt
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List
from fastapi import HTTPException, Request
import jwt
from motor.motor_asyncio import AsyncIOMotorClient

from ..core.config import settings
from ..core.logging import logger
from ..models.admin import (
    AdminUser, AdminSession, AdminRole, AdminStats, AdminActivityLog, TestAITask
)
from ..services.memory_manager import memory_manager
from app.utils import fix_mongo_ids


class AdminService:
    """Admin authentication and management service."""
    
    def __init__(self):
        self.sessions: Dict[str, AdminSession] = {}
        self.users: Dict[str, AdminUser] = {}

    def _hash_password(self, password: str) -> str:
        """Hash password using bcrypt."""
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
        return hashed.decode('utf-8')
    
    def _verify_password(self, password: str, password_hash: str) -> bool:
        """Verify password against bcrypt hash."""
        try:
            return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))
        except Exception:
            return False
    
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
        try:
            # Get real statistics from database
            mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
            db = mongo_client.sms_ai_service
            
            # Count SMS messages
            total_sms_sent = await db.sms_messages.count_documents({"direction": "outbound"})
            total_sms_received = await db.sms_messages.count_documents({"direction": "inbound"})
            
            # Count active conversations (users with activity in last 24 hours)
            yesterday = datetime.utcnow() - timedelta(days=1)
            active_conversations = await db.sms_messages.distinct(
                "user_id", 
                {"created_at": {"$gte": yesterday}}
            )
            
            # Count AI queries today
            today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
            ai_queries_today = await db.cost_events.count_documents({
                "event_type": "ai_query",
                "timestamp": {"$gte": today_start}
            })
            
            # Get system health from memory manager
            memory_usage = await memory_manager.get_memory_usage()
            
            # Calculate uptime (simplified - in production you'd track actual uptime)
            uptime_seconds = int((datetime.utcnow() - datetime(2024, 1, 1)).total_seconds())
            
            return AdminStats(
                total_sms_sent=total_sms_sent,
                total_sms_received=total_sms_received,
                active_conversations=len(active_conversations),
                ai_queries_today=ai_queries_today,
                system_health="healthy",
                uptime_seconds=uptime_seconds,
                memory_usage_mb=memory_usage.get("total_mb", 0),
                cpu_usage_percent=memory_usage.get("cpu_percent", 0)
            )
            
        except Exception as e:
            logger.error(f"Error getting admin stats: {e}")
            # Return minimal stats on error
            return AdminStats(
                total_sms_sent=0,
                total_sms_received=0,
                active_conversations=0,
                ai_queries_today=0,
                system_health="error",
                uptime_seconds=0,
                memory_usage_mb=0,
                cpu_usage_percent=0
            )
    
    async def get_activity_logs(self, limit: int = 100) -> List[AdminActivityLog]:
        """Get recent activity logs from database."""
        try:
            mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
            db = mongo_client.sms_ai_service
            
            # Get recent admin activity logs
            cursor = db.admin_activity_logs.find({}).sort("timestamp", -1).limit(limit)
            logs = []
            
            async for doc in cursor:
                logs.append(AdminActivityLog(
                    username=doc.get("username", "unknown"),
                    action=doc.get("action", "unknown"),
                    timestamp=doc.get("timestamp", datetime.utcnow()),
                    ip_address=doc.get("ip_address"),
                    details=doc.get("details")
                ))
            
            return logs
            
        except Exception as e:
            logger.error(f"Error getting activity logs: {e}")
            return []
    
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


class TestTaskService:
    """Service for managing test AI processing tasks."""
    
    def __init__(self):
        self.mongo_client = None
        self.db = None
        self.test_tasks_collection = None
    
    async def initialize(self):
        """Initialize MongoDB connection for test tasks."""
        try:
            self.mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
            self.db = self.mongo_client.sms_ai_service
            self.test_tasks_collection = self.db.test_ai_tasks
            logger.info("Test task service initialized")
        except Exception as e:
            logger.error(f"Error initializing test task service: {e}")
            raise
    
    async def log_task_queued(self, ai_request) -> str:
        """Log a new AI processing task as queued."""
        try:
            task_id = f"task_{int(datetime.now(timezone.utc).timestamp() * 1000)}"
            
            test_task = TestAITask(
                task_id=task_id,
                phone_number=ai_request.phone_number,
                original_message=ai_request.original_message,
                normalized_message=ai_request.normalized_message,
                detected_language=ai_request.detected_language,
                provider=ai_request.provider,
                classification_result=ai_request.classification_result,
                status="queued",
                user_id=ai_request.user_id,
                is_interruption=ai_request.is_interruption,
                previous_context=ai_request.previous_context
            )
            
            await self.test_tasks_collection.insert_one(test_task.dict(by_alias=True))
            logger.info(f"Test task logged as queued: {task_id}")
            return task_id
            
        except Exception as e:
            logger.error(f"Error logging task queued: {e}")
            return None
    
    async def update_task_processing(self, task_id: str):
        """Update task status to processing."""
        try:
            started_at = datetime.now(timezone.utc)
            await self.test_tasks_collection.update_one(
                {"task_id": task_id},
                {
                    "$set": {
                        "status": "processing",
                        "started_at": started_at
                    }
                }
            )
            logger.info(f"Test task updated to processing: {task_id}")
        except Exception as e:
            logger.error(f"Error updating task processing: {e}")
    
    async def update_task_completed(self, task_id: str, ai_response: str, ai_provider: str, 
                                  cost_credits: float, processing_duration: float):
        """Update task status to completed with results."""
        try:
            completed_at = datetime.now(timezone.utc)
            await self.test_tasks_collection.update_one(
                {"task_id": task_id},
                {
                    "$set": {
                        "status": "completed",
                        "completed_at": completed_at,
                        "ai_response": ai_response,
                        "ai_provider": ai_provider,
                        "cost_credits": cost_credits,
                        "processing_duration": processing_duration
                    }
                }
            )
            logger.info(f"Test task completed: {task_id}")
        except Exception as e:
            logger.error(f"Error updating task completed: {e}")
    
    async def update_task_error(self, task_id: str, error_message: str):
        """Update task status to error."""
        try:
            completed_at = datetime.now(timezone.utc)
            await self.test_tasks_collection.update_one(
                {"task_id": task_id},
                {
                    "$set": {
                        "status": "error",
                        "completed_at": completed_at,
                        "error_message": error_message
                    }
                }
            )
            logger.info(f"Test task error: {task_id}")
        except Exception as e:
            logger.error(f"Error updating task error: {e}")
    
    async def get_test_tasks(self, phone_number: str = None, limit: int = 50) -> List[Dict]:
        """Get test tasks, optionally filtered by phone number."""
        try:
            filter_query = {}
            if phone_number:
                filter_query["phone_number"] = phone_number
            
            cursor = self.test_tasks_collection.find(filter_query).sort("created_at", -1).limit(limit)
            tasks = await cursor.to_list(length=limit)
            
            # Convert ObjectId to string for JSON serialization
            for task in tasks:
                if "_id" in task:
                    task["_id"] = str(task["_id"])
            
            return tasks
            
        except Exception as e:
            logger.error(f"Error getting test tasks: {e}")
            return []
    
    async def clear_test_tasks(self, phone_number: str = None):
        """Clear test tasks, optionally filtered by phone number."""
        try:
            filter_query = {}
            if phone_number:
                filter_query["phone_number"] = phone_number
            
            result = await self.test_tasks_collection.delete_many(filter_query)
            logger.info(f"Cleared {result.deleted_count} test tasks")
            return result.deleted_count
            
        except Exception as e:
            logger.error(f"Error clearing test tasks: {e}")
            return 0


# Global admin service instance
admin_service = AdminService()

# Create global instance
test_task_service = TestTaskService() 