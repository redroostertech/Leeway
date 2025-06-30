"""
Context Gathering Service for Multi-Step Reasoning

This service manages conversation state and asks follow-up questions to gather
user context like timezone, country, preferences, etc. for better personalized responses.
"""

import asyncio
import json
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List, Tuple
from dataclasses import dataclass, field
from enum import Enum
from loguru import logger

from ..core.logging import log_error
from ..services.memory_manager import memory_manager


class ContextType(str, Enum):
    """Types of context that can be gathered."""
    TIMEZONE = "timezone"
    COUNTRY = "country"
    LANGUAGE_PREFERENCE = "language_preference"
    WEATHER_LOCATION = "weather_location"
    AGRICULTURE_REGION = "agriculture_region"
    HEALTH_CONTEXT = "health_context"
    EDUCATION_LEVEL = "education_level"
    BUSINESS_TYPE = "business_type"


@dataclass
class ContextQuestion:
    """A context gathering question."""
    context_type: ContextType
    question: str
    follow_up_question: Optional[str] = None
    expected_format: Optional[str] = None
    examples: List[str] = field(default_factory=list)
    is_required: bool = False
    priority: int = 1  # Lower number = higher priority


@dataclass
class ConversationState:
    """State of a conversation for context gathering."""
    phone_number: str
    user_id: str
    current_context: Dict[str, Any] = field(default_factory=dict)
    pending_questions: List[ContextQuestion] = field(default_factory=list)
    asked_questions: List[ContextQuestion] = field(default_factory=list)
    conversation_start: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_activity: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    is_active: bool = True
    context_complete: bool = False


class ContextGatheringService:
    """Service for managing multi-step context gathering conversations."""
    
    def __init__(self):
        self.active_conversations: Dict[str, ConversationState] = {}
        self.context_questions = self._initialize_context_questions()
        self.timeout_minutes = 30  # Conversation timeout
    
    def _initialize_context_questions(self) -> Dict[ContextType, ContextQuestion]:
        """Initialize the context questions for different types of information."""
        return {
            ContextType.TIMEZONE: ContextQuestion(
                context_type=ContextType.TIMEZONE,
                question="What timezone are you in? (e.g., UTC+3, East Africa Time, or your city like 'Nairobi')",
                follow_up_question="This helps me give you accurate time-based information. What's your timezone?",
                expected_format="timezone or city name",
                examples=["UTC+3", "East Africa Time", "Nairobi", "Lagos", "Cairo"],
                is_required=False,
                priority=1
            ),
            ContextType.COUNTRY: ContextQuestion(
                context_type=ContextType.COUNTRY,
                question="Which country are you in? This helps me provide more relevant local information.",
                follow_up_question="I can give you better local advice if I know your country. Where are you located?",
                expected_format="country name",
                examples=["Kenya", "Nigeria", "Ghana", "South Africa", "Uganda"],
                is_required=False,
                priority=2
            ),
            ContextType.WEATHER_LOCATION: ContextQuestion(
                context_type=ContextType.WEATHER_LOCATION,
                question="For weather information, which city or region should I check?",
                follow_up_question="I can give you local weather if you tell me your city or region.",
                expected_format="city or region name",
                examples=["Nairobi", "Lagos", "Cape Town", "Kampala"],
                is_required=False,
                priority=3
            ),
            ContextType.AGRICULTURE_REGION: ContextQuestion(
                context_type=ContextType.AGRICULTURE_REGION,
                question="For farming advice, what type of farming do you do? (e.g., maize, coffee, vegetables)",
                follow_up_question="I can give you specific farming tips. What crops do you grow?",
                expected_format="crop type or farming type",
                examples=["maize", "coffee", "vegetables", "dairy", "poultry"],
                is_required=False,
                priority=4
            ),
            ContextType.LANGUAGE_PREFERENCE: ContextQuestion(
                context_type=ContextType.LANGUAGE_PREFERENCE,
                question="Do you prefer responses in English, Swahili, or another language?",
                follow_up_question="I can respond in your preferred language. What would you like?",
                expected_format="language name",
                examples=["English", "Swahili", "Yoruba", "Hausa"],
                is_required=False,
                priority=5
            )
        }
    
    async def initialize(self):
        """Initialize the context gathering service."""
        try:
            # Initialize memory manager if needed
            if not memory_manager.initialized:
                await memory_manager.initialize()
            logger.info("✅ Context gathering service initialized")
        except Exception as e:
            logger.error(f"❌ Failed to initialize context gathering service: {e}")
            raise
    
    def start_conversation(self, phone_number: str, user_id: str, 
                          initial_context: Dict[str, Any] = None) -> ConversationState:
        """Start a new context gathering conversation."""
        conversation = ConversationState(
            phone_number=phone_number,
            user_id=user_id,
            current_context=initial_context or {},
            pending_questions=self._get_priority_questions(),
            conversation_start=datetime.now(timezone.utc),
            last_activity=datetime.now(timezone.utc)
        )
        
        self.active_conversations[phone_number] = conversation
        logger.info(f"🔄 Started context gathering conversation for {phone_number}")
        return conversation
    
    def _get_priority_questions(self) -> List[ContextQuestion]:
        """Get context questions ordered by priority."""
        questions = list(self.context_questions.values())
        questions.sort(key=lambda q: q.priority)
        return questions
    
    def get_next_question(self, phone_number: str) -> Optional[ContextQuestion]:
        """Get the next question to ask the user."""
        conversation = self.active_conversations.get(phone_number)
        if not conversation or not conversation.is_active:
            return None
        
        # Check for timeout
        if self._is_conversation_timed_out(conversation):
            self.end_conversation(phone_number)
            return None
        
        # Get next pending question
        if conversation.pending_questions:
            return conversation.pending_questions[0]
        
        return None
    
    def process_user_response(self, phone_number: str, user_message: str) -> Tuple[bool, Optional[str], Dict[str, Any]]:
        """
        Process a user's response to a context question.
        
        Returns:
            Tuple of (is_complete, next_question, updated_context)
        """
        conversation = self.active_conversations.get(phone_number)
        if not conversation or not conversation.is_active:
            return False, None, {}
        
        # Update last activity
        conversation.last_activity = datetime.now(timezone.utc)
        
        # Get current question
        current_question = self.get_next_question(phone_number)
        if not current_question:
            return True, None, conversation.current_context
        
        # Parse the user's response
        parsed_value = self._parse_context_response(user_message, current_question)
        
        if parsed_value:
            # Store the context
            conversation.current_context[current_question.context_type.value] = parsed_value
            conversation.asked_questions.append(current_question)
            conversation.pending_questions.pop(0)  # Remove the asked question
            
            logger.info(f"✅ Context gathered for {phone_number}: {current_question.context_type.value} = {parsed_value}")
            
            # Store in memory for future use
            asyncio.create_task(self._store_context_in_memory(conversation))
            
            # Check if we have more questions
            if conversation.pending_questions:
                next_question = conversation.pending_questions[0]
                return False, next_question.question, conversation.current_context
            else:
                # All questions answered
                conversation.context_complete = True
                self.end_conversation(phone_number)
                return True, None, conversation.current_context
        else:
            # Invalid response, ask follow-up
            follow_up = current_question.follow_up_question or current_question.question
            return False, follow_up, conversation.current_context
    
    def _parse_context_response(self, user_message: str, question: ContextQuestion) -> Optional[str]:
        """Parse user response for a specific context question."""
        message_lower = user_message.lower().strip()
        
        if question.context_type == ContextType.TIMEZONE:
            return self._parse_timezone_response(message_lower)
        elif question.context_type == ContextType.COUNTRY:
            return self._parse_country_response(message_lower)
        elif question.context_type == ContextType.WEATHER_LOCATION:
            return self._parse_location_response(message_lower)
        elif question.context_type == ContextType.AGRICULTURE_REGION:
            return self._parse_agriculture_response(message_lower)
        elif question.context_type == ContextType.LANGUAGE_PREFERENCE:
            return self._parse_language_response(message_lower)
        
        # Default: return the message as-is if it's not empty
        return user_message.strip() if user_message.strip() else None
    
    def _parse_timezone_response(self, message: str) -> Optional[str]:
        """Parse timezone response."""
        # Common timezone patterns
        timezone_patterns = {
            'utc+3': 'UTC+3', 'east africa time': 'EAT', 'eat': 'EAT',
            'nairobi': 'Nairobi (UTC+3)', 'kenya': 'Kenya (UTC+3)',
            'lagos': 'Lagos (UTC+1)', 'nigeria': 'Nigeria (UTC+1)',
            'cairo': 'Cairo (UTC+2)', 'egypt': 'Egypt (UTC+2)',
            'johannesburg': 'Johannesburg (UTC+2)', 'south africa': 'South Africa (UTC+2)'
        }
        
        for pattern, timezone in timezone_patterns.items():
            if pattern in message:
                return timezone
        
        # If it looks like a timezone, return as-is
        if any(word in message for word in ['utc', 'time', 'zone', 'gmt']):
            return message.title()
        
        return None
    
    def _parse_country_response(self, message: str) -> Optional[str]:
        """Parse country response."""
        country_mappings = {
            'kenya': 'Kenya', 'nigeria': 'Nigeria', 'ghana': 'Ghana',
            'south africa': 'South Africa', 'uganda': 'Uganda', 'tanzania': 'Tanzania',
            'ethiopia': 'Ethiopia', 'egypt': 'Egypt', 'morocco': 'Morocco',
            'algeria': 'Algeria', 'tunisia': 'Tunisia', 'libya': 'Libya'
        }
        
        for country_key, country_name in country_mappings.items():
            if country_key in message:
                return country_name
        
        # If it looks like a country name, return as-is
        if len(message) > 2 and not any(char.isdigit() for char in message):
            return message.title()
        
        return None
    
    def _parse_location_response(self, message: str) -> Optional[str]:
        """Parse location response."""
        # Common African cities
        city_mappings = {
            'nairobi': 'Nairobi', 'lagos': 'Lagos', 'accra': 'Accra',
            'johannesburg': 'Johannesburg', 'cape town': 'Cape Town',
            'kampala': 'Kampala', 'dar es salaam': 'Dar es Salaam',
            'addis ababa': 'Addis Ababa', 'cairo': 'Cairo', 'casablanca': 'Casablanca'
        }
        
        for city_key, city_name in city_mappings.items():
            if city_key in message:
                return city_name
        
        # If it looks like a location name, return as-is
        if len(message) > 2 and not any(char.isdigit() for char in message):
            return message.title()
        
        return None
    
    def _parse_agriculture_response(self, message: str) -> Optional[str]:
        """Parse agriculture response."""
        agriculture_mappings = {
            'maize': 'Maize', 'corn': 'Maize', 'coffee': 'Coffee',
            'tea': 'Tea', 'vegetables': 'Vegetables', 'tomatoes': 'Tomatoes',
            'dairy': 'Dairy farming', 'cattle': 'Cattle farming',
            'poultry': 'Poultry farming', 'chicken': 'Poultry farming',
            'fishing': 'Fishing', 'aquaculture': 'Aquaculture'
        }
        
        for agri_key, agri_name in agriculture_mappings.items():
            if agri_key in message:
                return agri_name
        
        # If it looks like an agriculture term, return as-is
        if len(message) > 2:
            return message.title()
        
        return None
    
    def _parse_language_response(self, message: str) -> Optional[str]:
        """Parse language preference response."""
        language_mappings = {
            'english': 'English', 'swahili': 'Swahili', 'yoruba': 'Yoruba',
            'hausa': 'Hausa', 'luganda': 'Luganda', 'amharic': 'Amharic',
            'arabic': 'Arabic', 'french': 'French', 'portuguese': 'Portuguese'
        }
        
        for lang_key, lang_name in language_mappings.items():
            if lang_key in message:
                return lang_name
        
        # If it looks like a language name, return as-is
        if len(message) > 2 and not any(char.isdigit() for char in message):
            return message.title()
        
        return None
    
    async def _store_context_in_memory(self, conversation: ConversationState):
        """Store user context in memory for future use."""
        try:
            if conversation.current_context:
                # Store in episodic memory
                context_summary = f"User context: {json.dumps(conversation.current_context, indent=2)}"
                await memory_manager.episodic_memory.store_interaction(
                    user_id=conversation.user_id,
                    phone_number=conversation.phone_number,
                    session_id=f"context_{conversation.user_id}_{datetime.now().strftime('%Y%m%d')}",
                    user_message="Context gathering completed",
                    ai_response=context_summary,
                    provider="context_gathering",
                    cost=0.0,
                    success=True,
                    latency=0.0
                )
                
                # Store in semantic memory for future retrieval
                await memory_manager.semantic_memory.store_context(
                    user_id=conversation.user_id,
                    context_data=conversation.current_context,
                    metadata={
                        "context_type": "user_preferences",
                        "gathered_at": datetime.now(timezone.utc).isoformat(),
                        "phone_number": conversation.phone_number
                    }
                )
                
                logger.info(f"💾 Stored context in memory for {conversation.phone_number}")
        except Exception as e:
            log_error(e, {"operation": "store_context_in_memory", "phone_number": conversation.phone_number})
    
    def _is_conversation_timed_out(self, conversation: ConversationState) -> bool:
        """Check if a conversation has timed out."""
        timeout_delta = datetime.now(timezone.utc) - conversation.last_activity
        return timeout_delta.total_seconds() > (self.timeout_minutes * 60)
    
    def end_conversation(self, phone_number: str):
        """End a context gathering conversation."""
        if phone_number in self.active_conversations:
            conversation = self.active_conversations[phone_number]
            conversation.is_active = False
            conversation.context_complete = True
            logger.info(f"🏁 Ended context gathering conversation for {phone_number}")
    
    def get_user_context(self, phone_number: str) -> Dict[str, Any]:
        """Get the current context for a user."""
        conversation = self.active_conversations.get(phone_number)
        if conversation:
            return conversation.current_context.copy()
        return {}
    
    def is_in_context_gathering(self, phone_number: str) -> bool:
        """Check if a user is currently in a context gathering conversation."""
        conversation = self.active_conversations.get(phone_number)
        return conversation is not None and conversation.is_active
    
    def cleanup_expired_conversations(self):
        """Clean up expired conversations."""
        expired_phones = []
        for phone_number, conversation in self.active_conversations.items():
            if self._is_conversation_timed_out(conversation):
                expired_phones.append(phone_number)
        
        for phone_number in expired_phones:
            self.end_conversation(phone_number)
            logger.info(f"🧹 Cleaned up expired conversation for {phone_number}")


# Global instance
context_gathering_service = ContextGatheringService() 