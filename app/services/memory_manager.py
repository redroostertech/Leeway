"""
Memory management system for SMS-Based AI Chat Service.
Implements four-layer memory architecture for context-aware SMS conversations.
"""

import json
import asyncio
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, asdict
from redis.asyncio import Redis
from motor.motor_asyncio import AsyncIOMotorClient
import chromadb
from chromadb.config import Settings as ChromaSettings

from ..core.config import settings
from ..core.logging import log_memory_access, log_error, logger
from ..models.base import MemoryType, User, MemoryEntry, SessionData
from app.utils import fix_mongo_ids


@dataclass
class MemoryContext:
    """Memory context for SMS conversations."""
    user_id: str
    phone_number: str
    session_id: str
    current_query: str
    detected_language: str
    location: Optional[str] = None
    occupation: Optional[str] = None
    previous_queries: List[str] = None
    conversation_history: List[Dict[str, Any]] = None
    user_preferences: Dict[str, Any] = None

    def __post_init__(self):
        if self.previous_queries is None:
            self.previous_queries = []
        if self.conversation_history is None:
            self.conversation_history = []
        if self.user_preferences is None:
            self.user_preferences = {}


class WorkingMemoryManager:
    """Manages short-term SMS session state in Redis."""
    
    def __init__(self):
        self.redis_client = None
        self.ttl = settings.memory.working_memory_ttl
    
    async def initialize(self):
        """Initialize Redis connection."""
        try:
            # Try multiple Redis connection methods for compatibility
            connection_methods = [
                # Method 1: Connect to Docker container directly 
                lambda: Redis(
                    host="localhost", port=6379,
                    password="simplepass123", db=0, encoding="utf-8",
                    decode_responses=True, socket_connect_timeout=5
                ),
                # Method 2: URL-based with simple password
                lambda: Redis.from_url(
                    "redis://:simplepass123@localhost:6379/0",
                    encoding="utf-8", decode_responses=True
                ),
                # Method 3: Original URL from settings (fallback)
                lambda: Redis.from_url(
                    settings.database.redis_url,
                    encoding="utf-8", decode_responses=True
                )
            ]
            
            for i, method in enumerate(connection_methods, 1):
                try:
                    self.redis_client = method()
                    await self.redis_client.ping()
                    logger.info(f"Working memory (Redis) initialized with method {i}")
                    break
                except Exception as method_error:
                    logger.debug(f"Redis connection method {i} failed: {method_error}")
                    if i == len(connection_methods):
                        raise method_error
            logger.info("Working memory (Redis) initialized")
        except Exception as e:
            logger.error(f"Failed to initialize Redis: {e}")
            logger.warning("Redis connection failed - continuing without working memory cache")
            self.redis_client = None
    
    async def get_session(self, session_id: str) -> Optional[SessionData]:
        """Retrieve SMS session data."""
        if not self.redis_client:
            await self.initialize()
        
        try:
            data = await self.redis_client.get(f"session:{session_id}")
            if data:
                session_dict = json.loads(data)
                return SessionData(**session_dict)
            return None
        except Exception as e:
            log_error(e, {"operation": "get_session", "session_id": session_id})
            return None
    
    async def save_session(self, session_data: SessionData):
        """Save SMS session data with TTL."""
        if not self.redis_client:
            await self.initialize()
        
        try:
            # Update last activity
            session_data.last_activity = datetime.now(timezone.utc)
            
            # Serialize and save
            data = json.dumps(session_data.dict(), default=str)
            await self.redis_client.setex(
                f"session:{session_data.session_id}",
                self.ttl,
                data
            )
            
            log_memory_access("save", session_data.user_id, "working")
        except Exception as e:
            log_error(e, {"operation": "save_session", "session_id": session_data.session_id})
    
    async def update_session_context(self, session_id: str, 
                                   query: str, response: str, cost: float):
        """Update session with new query/response."""
        session = await self.get_session(session_id)
        if not session:
            return
        
        # Add to conversation context
        session.context.setdefault("conversation", []).append({
            "query": query,
            "response": response,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "cost": cost
        })
        
        # Keep only last 10 exchanges to manage memory
        session.context["conversation"] = session.context["conversation"][-10:]
        
        # Update counters
        session.message_count += 1
        session.query_count += 1
        session.total_cost += cost
        session.last_query = query
        session.last_response = response
        
        await self.save_session(session)
    
    async def create_session(self, user_id: str, phone_number: str) -> SessionData:
        """Create new SMS session."""
        session_id = f"sms_{user_id}_{int(datetime.now().timestamp())}"
        
        session_data = SessionData(
            user_id=user_id,
            phone_number=phone_number,
            session_id=session_id
        )
        
        await self.save_session(session_data)
        return session_data
    
    async def extend_session_ttl(self, session_id: str):
        """Extend session TTL on activity."""
        if not self.redis_client:
            await self.initialize()
        
        try:
            await self.redis_client.expire(f"session:{session_id}", self.ttl)
        except Exception as e:
            log_error(e, {"operation": "extend_ttl", "session_id": session_id})
    
    async def cleanup_expired_sessions(self):
        """Clean up expired sessions (called by scheduler)."""
        if not self.redis_client:
            return
        
        try:
            # Redis handles TTL automatically, but we can track for analytics
            logger.info("Working memory cleanup completed")
        except Exception as e:
            log_error(e, {"operation": "cleanup_sessions"})


class EpisodicMemoryManager:
    """Manages user interaction history in MongoDB."""
    
    def __init__(self):
        self.db_client = None
        self.db = None
        self.collection = None
        self.retention_days = settings.memory.episodic_memory_retention_days
    
    async def initialize(self):
        """Initialize MongoDB connection."""
        try:
            self.db_client = AsyncIOMotorClient(settings.database.mongodb_url)
            self.db = self.db_client.sms_ai_service
            self.collection = self.db.episodic_memory
            
            # Create indexes
            await self.collection.create_index("user_id")
            await self.collection.create_index("created_at")
            await self.collection.create_index([("user_id", 1), ("created_at", -1)])
            
            logger.info("Episodic memory (MongoDB) initialized")
        except Exception as e:
            logger.error(f"Failed to initialize MongoDB: {e}")
            logger.warning("MongoDB connection failed - continuing without episodic memory")
            self.mongo_client = None
            self.collection = None
    
    async def store_interaction(self, user_id: str, query: str, response: str,
                              ai_provider: str, cost: float, 
                              context: Dict[str, Any] = None):
        """Store user interaction in episodic memory."""
        if self.collection is None:
            await self.initialize()
        
        try:
            memory_entry = {
                "user_id": user_id,
                "memory_type": MemoryType.EPISODIC,
                "content": {
                    "query": query,
                    "response": response,
                    "ai_provider": ai_provider,
                    "cost": cost,
                    "context": context or {}
                },
                "created_at": datetime.now(timezone.utc),
                "importance_score": self._calculate_importance(query, response),
                "tags": self._extract_tags(query, response),
                "access_count": 0
            }
            
            await self.collection.insert_one(memory_entry)
            log_memory_access("store", user_id, "episodic")
        except Exception as e:
            log_error(e, {"operation": "store_interaction", "user_id": user_id})
    
    async def get_user_history(self, user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent user interaction history."""
        if self.collection is None:
            await self.initialize()
        
        try:
            cursor = self.collection.find(
                {"user_id": user_id},
                sort=[("created_at", -1)],
                limit=limit
            )
            
            history = await cursor.to_list(length=limit)
            log_memory_access("retrieve", user_id, "episodic")
            return fix_mongo_ids(history)
        except Exception as e:
            log_error(e, {"operation": "get_history", "user_id": user_id})
            return []
    
    async def get_similar_interactions(self, user_id: str, query: str, 
                                     limit: int = 5) -> List[Dict[str, Any]]:
        """Get similar past interactions for context."""
        if self.collection is None:
            await self.initialize()
        
        try:
            # Simple keyword-based similarity for now
            # In production, this could use text embeddings
            query_words = set(query.lower().split())
            
            # Find interactions with overlapping keywords
            pipeline = [
                {"$match": {"user_id": user_id}},
                {"$addFields": {
                    "similarity_score": {
                        "$size": {
                            "$setIntersection": [
                                {"$split": [{"$toLower": "$content.query"}, " "]},
                                list(query_words)
                            ]
                        }
                    }
                }},
                {"$match": {"similarity_score": {"$gt": 0}}},
                {"$sort": {"similarity_score": -1, "created_at": -1}},
                {"$limit": limit}
            ]
            
            similar = await self.collection.aggregate(pipeline).to_list(length=limit)
            return similar
        except Exception as e:
            log_error(e, {"operation": "get_similar", "user_id": user_id})
            return []
    
    async def cleanup_old_memories(self):
        """Clean up old episodic memories."""
        if self.collection is None:
            return
        
        try:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=self.retention_days)
            result = await self.collection.delete_many(
                {"created_at": {"$lt": cutoff_date}}
            )
            
            logger.info(f"Cleaned up {result.deleted_count} old episodic memories")
        except Exception as e:
            log_error(e, {"operation": "cleanup_episodic"})
    
    def _calculate_importance(self, query: str, response: str) -> float:
        """Calculate importance score for memory entry."""
        score = 0.5  # Base score
        
        # Longer interactions might be more important
        if len(query) > 50:
            score += 0.1
        if len(response) > 100:
            score += 0.1
        
        # Agricultural/health queries might be more important
        important_topics = ["farm", "crop", "disease", "health", "medicine", "clinic"]
        if any(topic in query.lower() for topic in important_topics):
            score += 0.2
        
        # Questions with "how" or "why" might be more important
        if any(word in query.lower() for word in ["how", "why", "what", "when"]):
            score += 0.1
        
        return min(score, 1.0)
    
    def _extract_tags(self, query: str, response: str) -> List[str]:
        """Extract tags from query and response."""
        tags = []
        text = (query + " " + response).lower()
        
        # Topic tags
        topic_keywords = {
            "agriculture": ["farm", "crop", "maize", "rice", "farming", "harvest"],
            "health": ["sick", "medicine", "doctor", "clinic", "symptom", "treatment"],
            "education": ["school", "study", "exam", "homework", "learn", "teacher"],
            "business": ["sell", "buy", "market", "price", "money", "profit"],
            "weather": ["rain", "weather", "temperature", "season", "dry", "wet"]
        }
        
        for topic, keywords in topic_keywords.items():
            if any(keyword in text for keyword in keywords):
                tags.append(topic)
        
        # Language tags
        if any(word in text for word in ["sw", "swahili", "kiswahili"]):
            tags.append("swahili")
        if any(word in text for word in ["yo", "yoruba"]):
            tags.append("yoruba")
        
        return tags


class SemanticMemoryManager:
    """Manages African knowledge base using ChromaDB."""
    
    def __init__(self):
        self.chroma_client = None
        self.collection = None
    
    async def initialize(self):
        """Initialize ChromaDB connection."""
        try:
            # Use PersistentClient instead of HttpClient for local development
            # This avoids tenant configuration issues
            self.chroma_client = chromadb.PersistentClient(
                path="/tmp/chroma_db",  # Use local path for development
                settings=ChromaSettings(
                    anonymized_telemetry=False,
                    allow_reset=True,
                    is_persistent=True
                )
            )
            
            # Get or create African knowledge collection
            self.collection = self.chroma_client.get_or_create_collection(
                name="african_knowledge",
                metadata={"description": "African agricultural, health, and educational knowledge"}
            )
            
            logger.info("Semantic memory (ChromaDB) initialized")
        except Exception as e:
            logger.error(f"Failed to initialize ChromaDB: {e}")
            logger.warning("ChromaDB connection failed - continuing without vector storage")
            self.chroma_client = None
            self.collection = None
    
    async def search_knowledge(self, query: str, location: str = None,
                             n_results: int = 3) -> List[Dict[str, Any]]:
        """Search African knowledge base."""
        if self.collection is None:
            await self.initialize()
        
        try:
            # Enhance query with location context
            search_query = query
            if location:
                search_query = f"{query} {location}"
            
            # Search vector database
            results = self.collection.query(
                query_texts=[search_query],
                n_results=n_results,
                include=["documents", "metadatas", "distances"]
            )
            
            knowledge_items = []
            if results["documents"]:
                for i, doc in enumerate(results["documents"][0]):
                    knowledge_items.append({
                        "content": doc,
                        "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                        "relevance_score": 1.0 - results["distances"][0][i] if results["distances"] else 0.0
                    })
            
            log_memory_access("search", "system", "semantic")
            return knowledge_items
        except Exception as e:
            log_error(e, {"operation": "search_knowledge", "query": query})
            return []
    
    async def add_knowledge(self, content: str, metadata: Dict[str, Any],
                          knowledge_id: str = None):
        """Add new knowledge to the base."""
        if self.collection is None:
            await self.initialize()
        
        try:
            if not knowledge_id:
                knowledge_id = f"knowledge_{int(datetime.now().timestamp())}"
            
            self.collection.add(
                documents=[content],
                metadatas=[metadata],
                ids=[knowledge_id]
            )
            
            logger.info(f"Added knowledge item: {knowledge_id}")
        except Exception as e:
            log_error(e, {"operation": "add_knowledge", "id": knowledge_id})


class MetaMemoryManager:
    """Manages learning patterns and AI routing optimization."""
    
    def __init__(self):
        self.db_client = None
        self.db = None
        self.collection = None
    
    async def initialize(self):
        """Initialize MongoDB connection for meta-memory."""
        try:
            self.db_client = AsyncIOMotorClient(settings.database.mongodb_url)
            self.db = self.db_client.sms_ai_service
            self.collection = self.db.meta_memory
            
            # Create indexes
            await self.collection.create_index("pattern_type")
            await self.collection.create_index("created_at")
            
            logger.info("Meta-memory (MongoDB) initialized")
        except Exception as e:
            logger.error(f"Failed to initialize meta-memory: {e}")
            logger.warning("Meta-memory MongoDB connection failed - continuing without learning patterns")
            self.meta_mongo_client = None
            self.meta_collection = None
    
    async def record_ai_performance(self, user_id: str, query: str, 
                                  ai_provider: str, cost: float, 
                                  latency_ms: float, success: bool):
        """Record AI provider performance for learning."""
        if self.collection is None:
            await self.initialize()
        
        try:
            performance_record = {
                "pattern_type": "ai_performance",
                "user_id": user_id,
                "ai_provider": ai_provider,
                "query_type": self._classify_query_type(query),
                "cost": cost,
                "latency_ms": latency_ms,
                "success": success,
                "created_at": datetime.now(timezone.utc)
            }
            
            await self.collection.insert_one(performance_record)
        except Exception as e:
            log_error(e, {"operation": "record_performance", "provider": ai_provider})
    
    async def get_optimal_provider(self, query_type: str) -> Optional[str]:
        """Get optimal AI provider based on historical performance."""
        if self.collection is None:
            await self.initialize()
        
        try:
            # Aggregate performance statistics
            pipeline = [
                {"$match": {
                    "pattern_type": "ai_performance",
                    "query_type": query_type,
                    "created_at": {"$gte": datetime.now(timezone.utc) - timedelta(days=7)}
                }},
                {"$group": {
                    "_id": "$ai_provider",
                    "avg_cost": {"$avg": "$cost"},
                    "avg_latency": {"$avg": "$latency_ms"},
                    "success_rate": {"$avg": {"$cond": ["$success", 1, 0]}},
                    "count": {"$sum": 1}
                }},
                {"$match": {"count": {"$gte": 5}}},  # Minimum sample size
                {"$addFields": {
                    "performance_score": {
                        "$add": [
                            {"$multiply": ["$success_rate", 0.5]},  # 50% weight on success
                            {"$multiply": [{"$divide": [1, "$avg_cost"]}, 0.3]},  # 30% weight on cost
                            {"$multiply": [{"$divide": [1000, "$avg_latency"]}, 0.2]}  # 20% weight on speed
                        ]
                    }
                }},
                {"$sort": {"performance_score": -1}},
                {"$limit": 1}
            ]
            
            result = await self.collection.aggregate(pipeline).to_list(length=1)
            
            if result:
                return result[0]["_id"]
            return None
        except Exception as e:
            log_error(e, {"operation": "get_optimal_provider", "query_type": query_type})
            return None
    
    def _classify_query_type(self, query: str) -> str:
        """Classify query type for performance tracking."""
        query_lower = query.lower()
        
        if any(word in query_lower for word in ["price", "cost", "weather"]):
            return "factual"
        elif any(word in query_lower for word in ["how", "why", "advice"]):
            return "reasoning"
        elif len(query) > 100:
            return "complex"
        else:
            return "general"


class MemoryManager:
    """Main memory management service coordinating all memory layers."""
    
    def __init__(self):
        self.working_memory = WorkingMemoryManager()
        self.episodic_memory = EpisodicMemoryManager()
        self.semantic_memory = SemanticMemoryManager()
        self.meta_memory = MetaMemoryManager()
        
        self.initialized = False
    
    async def initialize(self):
        """Initialize all memory components."""
        if self.initialized:
            return
        
        try:
            await asyncio.gather(
                self.working_memory.initialize(),
                self.episodic_memory.initialize(),
                self.semantic_memory.initialize(),
                self.meta_memory.initialize()
            )
            
            self.initialized = True
            logger.info("Memory management system fully initialized")
        except Exception as e:
            logger.error(f"Failed to initialize memory system: {e}")
            raise
    
    async def build_context(self, user_id: str, phone_number: str, 
                          current_query: str, detected_language: str,
                          user_data: Optional[Dict[str, Any]] = None) -> MemoryContext:
        """Build comprehensive context for SMS conversation."""
        if not self.initialized:
            await self.initialize()
        
        try:
            # Get or create working memory session
            session_id = f"sms_{user_id}_{phone_number.replace('+', '')}"
            session = await self.working_memory.get_session(session_id)
            
            if not session:
                session = await self.working_memory.create_session(user_id, phone_number)
            
            # Get recent conversation history
            history = await self.episodic_memory.get_user_history(user_id, limit=5)
            
            # Get similar past interactions
            similar = await self.episodic_memory.get_similar_interactions(
                user_id, current_query, limit=3
            )
            
            # Build context
            context = MemoryContext(
                user_id=user_id,
                phone_number=phone_number,
                session_id=session.session_id,
                current_query=current_query,
                detected_language=detected_language,
                location=user_data.get("location") if user_data else None,
                occupation=user_data.get("occupation") if user_data else None,
                previous_queries=[h["content"]["query"] for h in history[-3:]],
                conversation_history=session.context.get("conversation", []),
                user_preferences=user_data.get("preferences", {}) if user_data else {}
            )
            
            return context
        except Exception as e:
            log_error(e, {"operation": "build_context", "user_id": user_id})
            # Return minimal context on error
            return MemoryContext(
                user_id=user_id,
                phone_number=phone_number,
                session_id=f"fallback_{user_id}",
                current_query=current_query,
                detected_language=detected_language
            )
    
    async def store_interaction(self, context: MemoryContext, 
                              ai_response: str, ai_provider: str, 
                              cost: float, success: bool, latency_ms: float):
        """Store complete interaction across all memory layers."""
        if not self.initialized:
            await self.initialize()
        
        try:
            # Update working memory (session state)
            await self.working_memory.update_session_context(
                context.session_id, context.current_query, ai_response, cost
            )
            
            # Store in episodic memory
            await self.episodic_memory.store_interaction(
                context.user_id, context.current_query, ai_response,
                ai_provider, cost, asdict(context)
            )
            
            # Record performance in meta-memory
            await self.meta_memory.record_ai_performance(
                context.user_id, context.current_query, ai_provider,
                cost, latency_ms, success
            )
            
            log_memory_access("store_complete", context.user_id, "all_layers")
        except Exception as e:
            log_error(e, {"operation": "store_interaction", "user_id": context.user_id})
    
    async def get_knowledge_context(self, query: str, location: str = None) -> List[Dict[str, Any]]:
        """Get relevant knowledge from semantic memory."""
        if not self.initialized:
            await self.initialize()
        
        return await self.semantic_memory.search_knowledge(query, location)
    
    async def get_optimal_ai_provider(self, query: str) -> Optional[str]:
        """Get optimal AI provider based on meta-memory learning."""
        if not self.initialized:
            await self.initialize()
        
        query_type = self.meta_memory._classify_query_type(query)
        return await self.meta_memory.get_optimal_provider(query_type)
    
    async def cleanup_old_data(self):
        """Clean up old data across all memory layers."""
        if not self.initialized:
            return
        
        try:
            await asyncio.gather(
                self.working_memory.cleanup_expired_sessions(),
                self.episodic_memory.cleanup_old_memories(),
                return_exceptions=True
            )
            logger.info("Memory cleanup completed")
        except Exception as e:
            log_error(e, {"operation": "memory_cleanup"})

    async def get_memory_usage(self) -> Dict[str, Any]:
        """Get memory usage statistics for monitoring."""
        try:
            import psutil
            
            # Get system memory usage
            memory = psutil.virtual_memory()
            cpu_percent = psutil.cpu_percent(interval=1)
            
            # Get process memory usage
            process = psutil.Process()
            process_memory = process.memory_info()
            
            # Get Redis memory usage
            redis_info = {}
            if self.working_memory.redis_client:
                try:
                    info = await self.working_memory.redis_client.info("memory")
                    redis_info = {
                        "used_memory_mb": int(info.get("used_memory", 0)) / 1024 / 1024,
                        "peak_memory_mb": int(info.get("used_memory_peak", 0)) / 1024 / 1024
                    }
                except Exception:
                    redis_info = {"error": "Could not get Redis memory info"}
            
            return {
                "total_mb": memory.total / 1024 / 1024,
                "available_mb": memory.available / 1024 / 1024,
                "used_mb": memory.used / 1024 / 1024,
                "percent": memory.percent,
                "cpu_percent": cpu_percent,
                "process_memory_mb": process_memory.rss / 1024 / 1024,
                "redis": redis_info
            }
            
        except ImportError:
            # psutil not available
            return {
                "total_mb": 0,
                "available_mb": 0,
                "used_mb": 0,
                "percent": 0,
                "cpu_percent": 0,
                "process_memory_mb": 0,
                "redis": {"error": "psutil not available"}
            }
        except Exception as e:
            log_error(e, {"operation": "get_memory_usage"})
            return {
                "total_mb": 0,
                "available_mb": 0,
                "used_mb": 0,
                "percent": 0,
                "cpu_percent": 0,
                "process_memory_mb": 0,
                "redis": {"error": str(e)}
            }


# Global memory manager instance
memory_manager = MemoryManager()