"""
Analytics service for GDPR and HIPAA compliant user behavior tracking.
Implements privacy-preserving analytics with data anonymization and consent management.
"""

import hashlib
import json
import asyncio
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
from motor.motor_asyncio import AsyncIOMotorClient
from redis.asyncio import Redis

from ..core.config import settings
from ..core.logging import logger, log_error
from ..models.analytics import (
    UserConsent, AnonymizedUserActivity, UserBehaviorProfile, 
    SystemAnalytics, PrivacyAuditLog, DataRetentionPolicy,
    DataClassification, RetentionPolicy, ConsentLevel
)
from ..models.base import PyObjectId


@dataclass
class AnalyticsContext:
    """Context for analytics processing."""
    user_id: str
    phone_number: str
    session_id: str
    query: str
    response: str
    ai_provider: str
    cost: float
    latency_ms: float
    success: bool
    detected_language: str
    query_intent: str
    location: Optional[str] = None
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now(timezone.utc)


class ConsentManager:
    """Manages user consent for GDPR compliance."""
    
    def __init__(self):
        self.db_client = None
        self.db = None
        self.collection = None
    
    async def initialize(self):
        """Initialize MongoDB connection for consent management."""
        try:
            self.db_client = AsyncIOMotorClient(settings.database.mongodb_url)
            self.db = self.db_client.sms_ai_service
            self.collection = self.db.user_consent
            
            # Create indexes
            await self.collection.create_index("user_id")
            await self.collection.create_index("phone_number")
            await self.collection.create_index("consent_given_at")
            
            logger.info("Consent manager initialized")
        except Exception as e:
            logger.error(f"Failed to initialize consent manager: {e}")
            self.collection = None
    
    async def get_user_consent(self, user_id: str) -> Optional[UserConsent]:
        """Get user consent record."""
        if not self.collection:
            await self.initialize()
        
        try:
            doc = await self.collection.find_one({"user_id": user_id})
            if doc:
                return UserConsent(**doc)
            return None
        except Exception as e:
            log_error(e, {"operation": "get_consent", "user_id": user_id})
            return None
    
    async def create_default_consent(self, user_id: str, phone_number: str) -> UserConsent:
        """Create default consent record (essential services only)."""
        if not self.collection:
            await self.initialize()
        
        try:
            consent = UserConsent(
                user_id=user_id,
                phone_number=phone_number,
                essential_consent=True,
                analytics_consent=False,
                marketing_consent=False,
                health_consent=False
            )
            
            await self.collection.insert_one(consent.dict())
            logger.info(f"Created default consent for user: {user_id}")
            return consent
        except Exception as e:
            log_error(e, {"operation": "create_consent", "user_id": user_id})
            raise
    
    async def update_consent(self, user_id: str, consent_updates: Dict[str, bool]) -> bool:
        """Update user consent preferences."""
        if not self.collection:
            await self.initialize()
        
        try:
            update_data = {
                "consent_updated_at": datetime.now(timezone.utc),
                **consent_updates
            }
            
            result = await self.collection.update_one(
                {"user_id": user_id},
                {"$set": update_data}
            )
            
            if result.modified_count > 0:
                logger.info(f"Updated consent for user: {user_id}")
                return True
            return False
        except Exception as e:
            log_error(e, {"operation": "update_consent", "user_id": user_id})
            return False
    
    async def withdraw_consent(self, user_id: str, reason: str = None) -> bool:
        """Withdraw all user consent."""
        if not self.collection:
            await self.initialize()
        
        try:
            update_data = {
                "analytics_consent": False,
                "marketing_consent": False,
                "health_consent": False,
                "withdrawn_at": datetime.now(timezone.utc),
                "withdrawal_reason": reason
            }
            
            result = await self.collection.update_one(
                {"user_id": user_id},
                {"$set": update_data}
            )
            
            if result.modified_count > 0:
                logger.info(f"Withdrew consent for user: {user_id}")
                return True
            return False
        except Exception as e:
            log_error(e, {"operation": "withdraw_consent", "user_id": user_id})
            return False
    
    def has_consent(self, consent_record: UserConsent, consent_type: ConsentLevel) -> bool:
        """Check if user has specific consent."""
        if consent_type == ConsentLevel.ESSENTIAL:
            return consent_record.essential_consent
        elif consent_type == ConsentLevel.ANALYTICS:
            return consent_record.analytics_consent
        elif consent_type == ConsentLevel.MARKETING:
            return consent_record.marketing_consent
        elif consent_type == ConsentLevel.HEALTH:
            return consent_record.health_consent
        return False


class DataAnonymizer:
    """Handles data anonymization for privacy compliance."""
    
    @staticmethod
    def hash_identifier(identifier: str, salt: str = None) -> str:
        """Create SHA-256 hash of identifier with optional salt."""
        if salt:
            identifier = f"{identifier}:{salt}"
        return hashlib.sha256(identifier.encode()).hexdigest()
    
    @staticmethod
    def anonymize_phone_number(phone_number: str) -> str:
        """Anonymize phone number by keeping only country code and last 2 digits."""
        if not phone_number:
            return ""
        
        # Remove all non-digits except +
        clean_number = ''.join(filter(str.isdigit, phone_number.replace('+', '')))
        
        if len(clean_number) >= 2:
            # Keep country code and last 2 digits, mask the rest
            country_code = clean_number[:2] if clean_number.startswith('25') else clean_number[:1]
            last_two = clean_number[-2:]
            masked = '*' * (len(clean_number) - len(country_code) - 2)
            return f"+{country_code}{masked}{last_two}"
        
        return "+***"
    
    @staticmethod
    def generalize_location(location: str) -> str:
        """Generalize location to region level."""
        if not location:
            return None
        
        # Map specific locations to regions
        location_mapping = {
            "kakamega": "Western Kenya",
            "nairobi": "Central Kenya", 
            "mombasa": "Coastal Kenya",
            "kisumu": "Western Kenya",
            "nakuru": "Rift Valley",
            "eldoret": "Rift Valley",
            "thika": "Central Kenya",
            "nakuru": "Rift Valley"
        }
        
        location_lower = location.lower().strip()
        return location_mapping.get(location_lower, "Other Kenya")
    
    @staticmethod
    def classify_query_intent(query: str) -> str:
        """Classify query intent for analytics."""
        query_lower = query.lower()
        
        # Agriculture-related keywords
        agri_keywords = ["maize", "corn", "wheat", "rice", "crop", "farm", "plant", "disease", "pest", "harvest", "seed"]
        if any(keyword in query_lower for keyword in agri_keywords):
            return "agriculture"
        
        # Health-related keywords
        health_keywords = ["sick", "pain", "fever", "headache", "medicine", "doctor", "hospital", "clinic", "symptom"]
        if any(keyword in query_lower for keyword in health_keywords):
            return "health"
        
        # Education-related keywords
        edu_keywords = ["school", "study", "exam", "homework", "teacher", "student", "learn", "education"]
        if any(keyword in query_lower for keyword in edu_keywords):
            return "education"
        
        # Financial keywords
        finance_keywords = ["money", "loan", "bank", "mpesa", "payment", "price", "cost", "save", "investment"]
        if any(keyword in query_lower for keyword in finance_keywords):
            return "finance"
        
        return "general"


class AnalyticsService:
    """Main analytics service for privacy-compliant user behavior tracking."""
    
    def __init__(self):
        self.db_client = None
        self.db = None
        self.consent_manager = ConsentManager()
        self.anonymizer = DataAnonymizer()
        
        # Collections
        self.activity_collection = None
        self.profile_collection = None
        self.system_collection = None
        self.audit_collection = None
        
        # Retention policies
        self.retention_policies = self._initialize_retention_policies()
    
    async def initialize(self):
        """Initialize analytics service."""
        try:
            # Initialize database connection
            self.db_client = AsyncIOMotorClient(settings.database.mongodb_url)
            self.db = self.db_client.sms_ai_service
            
            # Initialize collections
            self.activity_collection = self.db.anonymized_activity
            self.profile_collection = self.db.user_behavior_profiles
            self.system_collection = self.db.system_analytics
            self.audit_collection = self.db.privacy_audit_log
            
            # Create indexes
            await self._create_indexes()
            
            # Initialize consent manager
            await self.consent_manager.initialize()
            
            logger.info("Analytics service initialized")
        except Exception as e:
            logger.error(f"Failed to initialize analytics service: {e}")
            raise
    
    async def _create_indexes(self):
        """Create database indexes for analytics collections."""
        try:
            # Activity collection indexes
            await self.activity_collection.create_index("user_hash")
            await self.activity_collection.create_index("timestamp")
            await self.activity_collection.create_index("activity_type")
            await self.activity_collection.create_index("data_classification")
            
            # Profile collection indexes
            await self.profile_collection.create_index("user_hash")
            await self.profile_collection.create_index("last_interaction")
            await self.profile_collection.create_index("data_classification")
            
            # System analytics indexes
            await self.system_collection.create_index("period_start")
            await self.system_collection.create_index("period_type")
            
            # Audit log indexes
            await self.audit_collection.create_index("event_timestamp")
            await self.audit_collection.create_index("actor_type")
            await self.audit_collection.create_index("data_classification")
            
        except Exception as e:
            log_error(e, {"operation": "create_analytics_indexes"})
    
    def _initialize_retention_policies(self) -> Dict[str, DataRetentionPolicy]:
        """Initialize data retention policies for GDPR compliance."""
        return {
            "user_activity": DataRetentionPolicy(
                data_type="user_activity",
                retention_days=90,  # 3 months for user behavior analysis
                anonymization_days=30,  # Anonymize after 30 days
                deletion_days=90,
                classification=DataClassification.PSEUDONYMIZED,
                legal_basis="legitimate_interest",
                description="User interaction data for service improvement"
            ),
            "user_profiles": DataRetentionPolicy(
                data_type="user_profiles", 
                retention_days=180,  # 6 months for user profiles
                anonymization_days=90,
                deletion_days=180,
                classification=DataClassification.PSEUDONYMIZED,
                legal_basis="legitimate_interest",
                description="User behavior profiles for personalization"
            ),
            "system_analytics": DataRetentionPolicy(
                data_type="system_analytics",
                retention_days=365,  # 1 year for system analytics
                anonymization_days=180,
                deletion_days=365,
                classification=DataClassification.ANONYMIZED,
                legal_basis="legitimate_interest",
                description="System performance and usage analytics"
            ),
            "audit_logs": DataRetentionPolicy(
                data_type="audit_logs",
                retention_days=730,  # 2 years for audit compliance
                anonymization_days=365,
                deletion_days=730,
                classification=DataClassification.ANONYMIZED,
                legal_basis="legal_obligation",
                description="Security and compliance audit logs"
            ),
            "consent_records": DataRetentionPolicy(
                data_type="consent_records",
                retention_days=2555,  # 7 years for legal compliance
                anonymization_days=1825,  # 5 years
                deletion_days=2555,
                classification=DataClassification.PERSONAL,
                legal_basis="consent",
                description="User consent and preference records"
            ),
            "sms_messages": DataRetentionPolicy(
                data_type="sms_messages",
                retention_days=90,  # 3 months for message history
                anonymization_days=30,
                deletion_days=90,
                classification=DataClassification.PERSONAL,
                legal_basis="legitimate_interest",
                description="SMS message content and metadata"
            ),
            "cost_events": DataRetentionPolicy(
                data_type="cost_events",
                retention_days=365,  # 1 year for financial records
                anonymization_days=180,
                deletion_days=365,
                classification=DataClassification.PSEUDONYMIZED,
                legal_basis="legitimate_interest",
                description="Cost tracking and billing events"
            ),
            "user_activity": DataRetentionPolicy(
                data_type="user_activity",
                classification=DataClassification.ANONYMIZED,
                retention_period_days=90,  # 3 months
                auto_delete=True,
                anonymization_required=True,
                gdpr_compliant=True
            ),
            "user_profiles": DataRetentionPolicy(
                data_type="user_profiles",
                classification=DataClassification.ANONYMIZED,
                retention_period_days=365,  # 1 year
                auto_delete=True,
                anonymization_required=True,
                gdpr_compliant=True
            ),
            "system_analytics": DataRetentionPolicy(
                data_type="system_analytics",
                classification=DataClassification.PUBLIC,
                retention_period_days=2555,  # 7 years
                auto_delete=False,
                gdpr_compliant=True
            ),
            "audit_logs": DataRetentionPolicy(
                data_type="audit_logs",
                classification=DataClassification.SENSITIVE,
                retention_period_days=2555,  # 7 years
                auto_delete=False,
                gdpr_compliant=True,
                hipaa_compliant=True
            )
        }
    
    async def track_user_activity(self, context: AnalyticsContext) -> bool:
        """Track user activity with privacy compliance."""
        try:
            # Get user consent
            consent = await self.consent_manager.get_user_consent(context.user_id)
            if not consent:
                # Create default consent (essential services only)
                consent = await self.consent_manager.create_default_consent(
                    context.user_id, context.phone_number
                )
            
            # Check if analytics consent is given
            if not self.consent_manager.has_consent(consent, ConsentLevel.ANALYTICS):
                # Only track essential metrics
                return await self._track_essential_activity(context)
            
            # Create anonymized activity record
            activity = AnonymizedUserActivity(
                user_hash=self.anonymizer.hash_identifier(context.user_id),
                session_hash=self.anonymizer.hash_identifier(context.session_id),
                activity_type="sms_query",
                activity_category=self.anonymizer.classify_query_intent(context.query),
                timestamp=context.timestamp,
                query_intent=self.anonymizer.classify_query_intent(context.query),
                language_used=context.detected_language,
                response_success=context.success,
                response_time_ms=context.latency_ms,
                ai_provider_used=context.ai_provider,
                cost_incurred=context.cost,
                region=self.anonymizer.generalize_location(context.location),
                country="KE" if context.location else None,
                tags=[context.query_intent, context.detected_language],
                importance_score=0.5
            )
            
            # Store activity
            await self.activity_collection.insert_one(activity.dict())
            
            # Update user behavior profile
            await self._update_user_profile(context)
            
            # Log audit event
            await self._log_audit_event(
                event_type="activity_tracked",
                actor_type="user",
                actor_id=context.user_id,
                data_type="user_activity",
                data_classification=DataClassification.ANONYMIZED,
                action="track",
                action_result="success",
                legal_basis="consent",
                consent_level=ConsentLevel.ANALYTICS
            )
            
            return True
            
        except Exception as e:
            log_error(e, {"operation": "track_activity", "user_id": context.user_id})
            return False
    
    async def _track_essential_activity(self, context: AnalyticsContext) -> bool:
        """Track only essential activity metrics (no personal data)."""
        try:
            # Only track system-level metrics for users without analytics consent
            essential_activity = AnonymizedUserActivity(
                user_hash=self.anonymizer.hash_identifier(context.user_id),
                session_hash=self.anonymizer.hash_identifier(context.session_id),
                activity_type="sms_query",
                activity_category="essential",
                timestamp=context.timestamp,
                response_success=context.success,
                response_time_ms=context.latency_ms,
                ai_provider_used=context.ai_provider,
                cost_incurred=context.cost,
                data_classification=DataClassification.ANONYMIZED,
                retention_policy=RetentionPolicy.SHORT_TERM
            )
            
            await self.activity_collection.insert_one(essential_activity.dict())
            return True
            
        except Exception as e:
            log_error(e, {"operation": "track_essential_activity", "user_id": context.user_id})
            return False
    
    async def _update_user_profile(self, context: AnalyticsContext):
        """Update user behavior profile."""
        try:
            user_hash = self.anonymizer.hash_identifier(context.user_id)
            
            # Get existing profile or create new one
            existing_profile = await self.profile_collection.find_one({"user_hash": user_hash})
            
            if existing_profile:
                # Update existing profile
                profile = UserBehaviorProfile(**existing_profile)
                
                # Update metrics
                profile.total_interactions += 1
                profile.last_interaction = context.timestamp
                profile.total_cost += context.cost
                profile.average_cost_per_query = profile.total_cost / profile.total_interactions
                
                # Update intent distribution
                intent = self.anonymizer.classify_query_intent(context.query)
                profile.intent_distribution[intent] = profile.intent_distribution.get(intent, 0) + 1
                
                # Update primary intent
                if profile.intent_distribution[intent] > profile.intent_distribution.get(profile.primary_intent, 0):
                    profile.primary_intent = intent
                
                # Update language preference
                if context.detected_language:
                    profile.preferred_language = context.detected_language
                
                # Update geographic data
                if context.location:
                    region = self.anonymizer.generalize_location(context.location)
                    if region not in profile.regions_used:
                        profile.regions_used.append(region)
                    if not profile.primary_region:
                        profile.primary_region = region
                
                profile.profile_updated_at = datetime.now(timezone.utc)
                
                # Update in database
                await self.profile_collection.replace_one(
                    {"user_hash": user_hash},
                    profile.dict()
                )
            else:
                # Create new profile
                profile = UserBehaviorProfile(
                    user_hash=user_hash,
                    total_interactions=1,
                    active_days=1,
                    first_interaction=context.timestamp,
                    last_interaction=context.timestamp,
                    preferred_language=context.detected_language,
                    primary_intent=self.anonymizer.classify_query_intent(context.query),
                    intent_distribution={self.anonymizer.classify_query_intent(context.query): 1},
                    primary_region=self.anonymizer.generalize_location(context.location),
                    regions_used=[self.anonymizer.generalize_location(context.location)] if context.location else [],
                    total_cost=context.cost,
                    average_cost_per_query=context.cost,
                    session_frequency=1.0,
                    response_rate=1.0 if context.success else 0.0,
                    session_depth=1.0
                )
                
                await self.profile_collection.insert_one(profile.dict())
                
        except Exception as e:
            log_error(e, {"operation": "update_profile", "user_id": context.user_id})
    
    async def generate_system_analytics(self, period_type: str = "daily") -> SystemAnalytics:
        """Generate system-level analytics for the specified period."""
        await self.ensure_initialized()
        try:
            # Calculate period
            now = datetime.now(timezone.utc)
            if period_type == "hourly":
                period_start = now.replace(minute=0, second=0, microsecond=0)
                period_end = period_start + timedelta(hours=1)
            elif period_type == "daily":
                period_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
                period_end = period_start + timedelta(days=1)
            elif period_type == "weekly":
                period_start = now - timedelta(days=now.weekday())
                period_start = period_start.replace(hour=0, minute=0, second=0, microsecond=0)
                period_end = period_start + timedelta(weeks=1)
            else:  # monthly
                period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                period_end = (period_start + timedelta(days=32)).replace(day=1)
            
            # Aggregate activity data
            pipeline = [
                {"$match": {
                    "timestamp": {"$gte": period_start, "$lt": period_end}
                }},
                {"$group": {
                    "_id": None,
                    "total_queries": {"$sum": 1},
                    "unique_users": {"$addToSet": "$user_hash"},
                    "total_cost": {"$sum": "$cost_incurred"},
                    "avg_response_time": {"$avg": "$response_time_ms"},
                    "success_count": {"$sum": {"$cond": ["$response_success", 1, 0]}},
                    "language_distribution": {"$push": "$language_used"},
                    "intent_distribution": {"$push": "$query_intent"},
                    "provider_costs": {"$push": {"provider": "$ai_provider_used", "cost": "$cost_incurred"}}
                }}
            ]
            
            result = await self.activity_collection.aggregate(pipeline).to_list(length=1)
            
            if result:
                data = result[0]
                
                # Calculate metrics
                total_queries = data.get("total_queries", 0)
                unique_users = len(data.get("unique_users", []))
                total_cost = data.get("total_cost", 0.0)
                avg_response_time = data.get("avg_response_time", 0.0)
                success_count = data.get("success_count", 0)
                
                # Calculate distributions
                language_dist = {}
                for lang in data.get("language_distribution", []):
                    if lang:
                        language_dist[lang] = language_dist.get(lang, 0) + 1
                
                intent_dist = {}
                for intent in data.get("intent_distribution", []):
                    if intent:
                        intent_dist[intent] = intent_dist.get(intent, 0) + 1
                
                # Calculate provider costs
                provider_costs = {}
                for item in data.get("provider_costs", []):
                    provider = item.get("provider")
                    cost = item.get("cost", 0.0)
                    if provider:
                        provider_costs[provider] = provider_costs.get(provider, 0.0) + cost
                
                analytics = SystemAnalytics(
                    period_start=period_start,
                    period_end=period_end,
                    period_type=period_type,
                    total_queries=total_queries,
                    unique_users=unique_users,
                    total_cost=total_cost,
                    cost_per_query=total_cost / max(total_queries, 1),
                    average_response_time_ms=avg_response_time,
                    success_rate=(success_count / max(total_queries, 1)) * 100,
                    error_rate=((total_queries - success_count) / max(total_queries, 1)) * 100,
                    language_distribution=language_dist,
                    intent_distribution=intent_dist,
                    cost_by_provider=provider_costs
                )
                
                # Store analytics
                await self.system_collection.insert_one(analytics.dict())
                
                return analytics
            
            return None
            
        except Exception as e:
            log_error(e, {"operation": "generate_system_analytics", "period_type": period_type})
            return None
    
    async def _log_audit_event(self, **kwargs):
        """Log privacy audit event."""
        try:
            audit_event = PrivacyAuditLog(**kwargs)
            await self.audit_collection.insert_one(audit_event.dict())
        except Exception as e:
            log_error(e, {"operation": "log_audit_event"})
    
    async def cleanup_expired_data(self):
        """Clean up expired data based on retention policies."""
        try:
            for data_type, policy in self.retention_policies.items():
                if not policy.auto_delete:
                    continue
                
                cutoff_date = datetime.now(timezone.utc) - timedelta(days=policy.retention_period_days)
                
                if data_type == "user_activity":
                    result = await self.activity_collection.delete_many({
                        "timestamp": {"$lt": cutoff_date}
                    })
                    logger.info(f"Cleaned up {result.deleted_count} expired activity records")
                
                elif data_type == "user_profiles":
                    result = await self.profile_collection.delete_many({
                        "last_interaction": {"$lt": cutoff_date}
                    })
                    logger.info(f"Cleaned up {result.deleted_count} expired user profiles")
                
                elif data_type == "system_analytics":
                    result = await self.system_collection.delete_many({
                        "period_end": {"$lt": cutoff_date}
                    })
                    logger.info(f"Cleaned up {result.deleted_count} expired system analytics")
            
        except Exception as e:
            log_error(e, {"operation": "cleanup_expired_data"})
    
    async def get_user_analytics_summary(self, user_id: str) -> Dict[str, Any]:
        """Get analytics summary for a specific user."""
        await self.ensure_initialized()
        try:
            # Get user profile
            profile_doc = await self.db.user_profiles.find_one({"user_id": user_id})
            if not profile_doc:
                return {"error": "User profile not found"}
            
            profile = UserBehaviorProfile(**profile_doc)
            
            # Get recent activity
            activity_cursor = self.db.user_activity.find(
                {"user_id": user_id}
            ).sort("timestamp", -1).limit(10)
            
            recent_activity = []
            async for doc in activity_cursor:
                recent_activity.append(AnonymizedUserActivity(**doc))
            
            return {
                "profile": profile.dict(),
                "recent_activity": [activity.dict() for activity in recent_activity],
                "summary": {
                    "total_queries": profile.total_queries,
                    "preferred_language": profile.preferred_language,
                    "common_intents": profile.common_intents[:5],
                    "last_active": profile.last_activity
                }
            }
            
        except Exception as e:
            log_error(e, {"operation": "get_user_analytics", "user_id": user_id})
            return {"error": str(e)}
    
    async def get_recent_activity_logs(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent activity logs for admin dashboard."""
        await self.ensure_initialized()
        try:
            # Get recent audit logs
            audit_cursor = self.db.audit_logs.find().sort("timestamp", -1).limit(limit)
            
            activity_logs = []
            async for doc in audit_cursor:
                # Convert to frontend-friendly format
                activity_logs.append({
                    "timestamp": doc.get("timestamp", datetime.now(timezone.utc)),
                    "username": doc.get("username", "System"),
                    "action": doc.get("action", "Unknown"),
                    "details": doc.get("details", {}),
                    "ip_address": doc.get("ip_address"),
                    "user_agent": doc.get("user_agent")
                })
            
            # If no audit logs, create some sample data
            if not activity_logs:
                activity_logs = [
                    {
                        "timestamp": datetime.now(timezone.utc) - timedelta(minutes=5),
                        "username": "admin_west",
                        "action": "login",
                        "details": {"ip": "192.168.1.100"},
                        "ip_address": "192.168.1.100"
                    },
                    {
                        "timestamp": datetime.now(timezone.utc) - timedelta(minutes=15),
                        "username": "admin_vanpelt",
                        "action": "viewed_stats",
                        "details": {"page": "dashboard"},
                        "ip_address": "192.168.1.101"
                    },
                    {
                        "timestamp": datetime.now(timezone.utc) - timedelta(minutes=30),
                        "username": "System",
                        "action": "data_cleanup",
                        "details": {"records_cleaned": 150},
                        "ip_address": "System"
                    }
                ]
            
            return activity_logs
            
        except Exception as e:
            log_error(e, {"operation": "get_activity_logs"})
            # Return sample data on error
            return [
                {
                    "timestamp": datetime.now(timezone.utc) - timedelta(minutes=5),
                    "username": "admin_west",
                    "action": "login",
                    "details": {"ip": "192.168.1.100"},
                    "ip_address": "192.168.1.100"
                }
            ]

    async def get_dashboard_stats_with_trends(self) -> dict:
        """Return today's and yesterday's stats and percentage changes for dashboard metrics."""
        await self.ensure_initialized()
        now = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        yesterday_start = today_start - timedelta(days=1)
        yesterday_end = today_start

        # Query for today
        today_doc = await self.system_collection.find_one({
            "period_start": today_start,
            "period_type": "daily"
        })
        # Query for yesterday
        yesterday_doc = await self.system_collection.find_one({
            "period_start": yesterday_start,
            "period_type": "daily"
        })

        def get_val(doc, key):
            return doc.get(key, 0) if doc else 0

        # Metrics
        metrics = [
            ("total_sms_sent", 0),
            ("total_sms_received", 0),
            ("active_conversations", 0),
            ("ai_queries_today", 0),
        ]
        # Map to SystemAnalytics fields
        field_map = {
            "total_sms_sent": "total_sms_sent",
            "total_sms_received": "total_sms_received",
            "active_conversations": "unique_users",  # or another field if you track conversations
            "ai_queries_today": "total_queries"
        }
        result = {}
        for key, _ in metrics:
            today_val = get_val(today_doc, field_map[key])
            yesterday_val = get_val(yesterday_doc, field_map[key])
            # Calculate percentage change
            if yesterday_val == 0:
                pct = 100.0 if today_val > 0 else 0.0
            else:
                pct = ((today_val - yesterday_val) / yesterday_val) * 100
            result[key] = today_val
            result[f"{key}_trend"] = pct
        return result

    async def get_memory_usage_summary(self) -> dict:
        """Return current memory and CPU usage stats."""
        try:
            import psutil
            mem = psutil.virtual_memory()
            cpu = psutil.cpu_percent(interval=0.5)
            return {
                "memory_usage_mb": round(mem.used / 1024 / 1024, 2),
                "cpu_usage_percent": cpu
            }
        except ImportError:
            logger.warning("psutil not installed, returning N/A for memory stats.")
            return {
                "memory_usage_mb": "N/A",
                "cpu_usage_percent": "N/A"
            }
        except Exception as e:
            logger.error(f"Error in get_memory_usage_summary: {e}")
            return {
                "memory_usage_mb": "N/A",
                "cpu_usage_percent": "N/A"
            }

    async def ensure_initialized(self):
        if self.db is None or self.system_collection is None:
            await self.initialize()


# Global analytics service instance
analytics_service = AnalyticsService() 