"""
Message Classification Service for SMS-Based AI Chat Service.
Uses AI to classify incoming messages and determine appropriate routing.
"""

import json
import asyncio
from typing import Dict, Any, Optional
from enum import Enum
from dataclasses import dataclass
from datetime import datetime, timezone
import re

from ..core.config import settings
from ..core.logging import logger, log_error


class NextAction(str, Enum):
    """Next action after message classification."""
    PROCESS_AI = "process_ai"
    PRIVACY_COMMAND = "privacy_command"
    CONSENT_COMMAND = "consent_command"
    SPAM = "spam"
    ERROR = "error"
    UNSUPPORTED = "unsupported"
    INTERRUPTION = "interruption"  # New action for message interruptions
    MEMORY_QUERY = "memory_query"  # New action for memory/previous conversation queries
    INTRODUCTION = "introduction"  # New action for onboarding/welcome/intro requests
    CONTEXT_GATHERING = "context_gathering"  # New action for multi-step reasoning and context collection


@dataclass
class ClassificationResult:
    """Result of message classification."""
    success: bool
    message: str
    reasoning: str
    confidence: float
    next_action: NextAction
    summary: str
    detected_language: Optional[str] = None
    query_type: Optional[str] = None
    estimated_cost: Optional[float] = None
    is_interruption: bool = False
    previous_context: Optional[Dict[str, Any]] = None


class MessageClassifier:
    """AI-powered message classification service."""
    
    def __init__(self):
        self.classification_prompt = self._load_classification_prompt()
        self.confidence_threshold = 0.7
        self.active_conversations = {}  # Track active conversations by phone number
    
    def _load_classification_prompt(self) -> str:
        """Load the classification prompt template."""
        return '''You are an AI message classifier for Zara, a friendly SMS-based AI assistant for users across Africa. Your job is to analyze incoming SMS messages and determine the appropriate action to take.

Analyze the following SMS message and respond with a JSON object in this exact format:

{{
  "message": "The main message or decision.",
  "summary": "A one-sentence summary of the action.",
  "confidence": float (between 0.1 and 1.0)
}}

CLASSIFICATION GUIDELINES:

1. PROCESS_AI: Standard questions, requests for information, advice, translations, etc.
2. PRIVACY_COMMAND: Commands related to privacy settings, data deletion, etc.
3. CONSENT_COMMAND: Commands related to consent management, opt-in/opt-out
4. SPAM: Unwanted messages, advertisements, inappropriate content
5. ERROR: Messages that are too short, unclear, or contain errors
6. UNSUPPORTED: Messages that don't fit any category
7. INTERRUPTION: Messages sent while another conversation is active
8. MEMORY_QUERY: Questions about previous conversations, asking what was said before, requesting conversation history, etc.
9. INTRODUCTION: Requests for an introduction, onboarding, or "who are you" type questions, or when a new user first messages the system.
10. CONTEXT_GATHERING: Messages that need additional context to provide better responses (timezone, location, preferences, etc.)

FEW-SHOT EXAMPLES:

INTRODUCTION EXAMPLES:
- "Who are you?" → INTRODUCTION
- "What can you do?" → INTRODUCTION
- "Tell me about yourself" → INTRODUCTION
- "How does this work?" → INTRODUCTION
- "Hi, I'm new here" → INTRODUCTION
- "Who is Zara?" → INTRODUCTION
- "What is this service?" → INTRODUCTION

CONTEXT_GATHERING EXAMPLES:
- "What's the weather?" → CONTEXT_GATHERING (needs location)
- "What time is it?" → CONTEXT_GATHERING (needs timezone)
- "When is the best time to plant maize?" → CONTEXT_GATHERING (needs location/region)
- "What are the current market prices?" → CONTEXT_GATHERING (needs location/market)
- "How's the traffic?" → CONTEXT_GATHERING (needs location)
- "What's happening in the news?" → CONTEXT_GATHERING (needs country/region)
- "What are the business hours?" → CONTEXT_GATHERING (needs location/timezone)

MEMORY QUERY EXAMPLES:
- "What was the last question I asked?" → MEMORY_QUERY
- "What did you tell me before?" → MEMORY_QUERY
- "Can you remind me what we talked about?" → MEMORY_QUERY
- "What was my previous message?" → MEMORY_QUERY
- "Show me our conversation history" → MEMORY_QUERY
- "What did I ask you earlier?" → MEMORY_QUERY
- "Tell me about our last conversation" → MEMORY_QUERY
- "What did we discuss before?" → MEMORY_QUERY

PRIVACY/CONSENT EXAMPLES:
- "help" → PRIVACY_COMMAND
- "privacy" → PRIVACY_COMMAND
- "delete my data" → PRIVACY_COMMAND
- "opt out" → PRIVACY_COMMAND
- "consent" → CONSENT_COMMAND
- "tracking" → CONSENT_COMMAND
- "analytics" → CONSENT_COMMAND

SPAM EXAMPLES:
- "buy now" → SPAM
- "click here" → SPAM
- "limited time offer" → SPAM
- "free money" → SPAM
- "winner" → SPAM

STANDARD AI EXAMPLES:
- "How do I grow tomatoes?" → PROCESS_AI
- "Translate hello to Spanish" → PROCESS_AI
- "What is the capital of Kenya?" → PROCESS_AI
- "Explain photosynthesis" → PROCESS_AI
- "How to make bread" → PROCESS_AI

Guidelines:
- "message": Should describe the action or classification taken (e.g., "AI processing required", "Context gathering needed").
- "summary": A brief summary of the classification (e.g., "Standard AI query", "Needs location context").
- "confidence": A score between 0.1 and 1.0 indicating how confident you are in this classification.

SMS Message to classify: "{message}"

Respond with ONLY the JSON object, no additional text.'''

    async def classify_message(self, message: str, phone_number: str = None) -> ClassificationResult:
        """Classify an incoming SMS message using AI."""
        try:
            # Basic validation
            if not message or len(message.strip()) < 3:
                return ClassificationResult(
                    success=False,
                    message="Message too short or empty",
                    reasoning="Message must be at least 3 characters long",
                    confidence=1.0,
                    next_action=NextAction.ERROR,
                    summary="Message too short for processing"
                )
            
            # Check for conversation interruption
            is_interruption = self._check_for_interruption(phone_number, message)
            
            # LATE IMPORT to avoid circular import
            logger.info(f"🤖 [AI_CLASSIFIER] About to import AI router")
            try:
                from ..services.ai_router import ai_router
                logger.info(f"🤖 [AI_CLASSIFIER] AI router imported successfully")
            except Exception as import_error:
                logger.error(f"❌ [AI_CLASSIFIER] Failed to import AI router: {import_error}")
                logger.error(f"❌ [AI_CLASSIFIER] Import error type: {type(import_error)}")
                import traceback
                logger.error(f"❌ [AI_CLASSIFIER] Import error traceback: {traceback.format_exc()}")
                # Use AI fallback classification instead of static keyword matching
                logger.warning(f"⚠️ [AI_CLASSIFIER] AI classification failed, using AI fallback")
                return await self._ai_fallback_classification(message, is_interruption)
            
            logger.info(f"🤖 [AI_CLASSIFIER] Sending classification prompt to AI router")
            
            # Debug: Check if prompt formatting works
            try:
                formatted_prompt = self.classification_prompt.format(message=message)
                logger.info(f"🤖 [AI_CLASSIFIER] Prompt formatted successfully: {formatted_prompt}")
            except Exception as prompt_error:
                logger.error(f"❌ [AI_CLASSIFIER] Failed to format prompt: {prompt_error}")
                logger.error(f"❌ [AI_CLASSIFIER] Prompt error type: {type(prompt_error)}")
                import traceback
                logger.error(f"❌ [AI_CLASSIFIER] Prompt error traceback: {traceback.format_exc()}")
                # Use AI fallback classification instead of static keyword matching
                logger.warning(f"⚠️ [AI_CLASSIFIER] AI classification failed, using AI fallback")
                return await self._ai_fallback_classification(message, is_interruption)
            
            # Debug: Check if AI router and method exist
            logger.info(f"🤖 [AI_CLASSIFIER] AI router object: {ai_router}")
            logger.info(f"🤖 [AI_CLASSIFIER] AI router type: {type(ai_router)}")
            logger.info(f"🤖 [AI_CLASSIFIER] Has process_with_fallback: {hasattr(ai_router, 'process_with_fallback')}")
            
            # Use the fastest/cheapest AI model for classification
            try:
                classification_response = await ai_router.process_with_fallback(
                    query=formatted_prompt,
                    user_id=f"classifier_{phone_number}" if phone_number else "classifier",
                    phone_number=phone_number,
                    context={
                        "classification": True,
                        "phone_number": phone_number,
                        "message_length": len(message),
                        "is_interruption": is_interruption
                    }
                )
                logger.info(f"🤖 [AI_CLASSIFIER] AI router call completed successfully")
            except Exception as router_error:
                logger.error(f"❌ [AI_CLASSIFIER] AI router call failed: {router_error}")
                logger.error(f"❌ [AI_CLASSIFIER] Router error type: {type(router_error)}")
                import traceback
                logger.error(f"❌ [AI_CLASSIFIER] Router error traceback: {traceback.format_exc()}")
                # Use AI fallback classification instead of static keyword matching
                logger.warning(f"⚠️ [AI_CLASSIFIER] AI classification failed, using AI fallback")
                return await self._ai_fallback_classification(message, is_interruption)
            
            logger.info(f"🤖 [AI_CLASSIFIER] AI Response received:")
            logger.info(f"🤖 [AI_CLASSIFIER] Content: {repr(classification_response.content)}")
            logger.info(f"🤖 [AI_CLASSIFIER] Error: {classification_response.error}")
            logger.info(f"🤖 [AI_CLASSIFIER] Provider: {classification_response.provider}")
            logger.info(f"🤖 [AI_CLASSIFIER] Model: {classification_response.model}")
            logger.info(f"🤖 [AI_CLASSIFIER] Cost: {classification_response.cost}")
            logger.info(f"🤖 [AI_CLASSIFIER] Tokens: {classification_response.tokens_used}")
            logger.info(f"🤖 [AI_CLASSIFIER] Latency: {classification_response.latency_ms}ms")
            
            # Debug: Check if content contains problematic characters
            if classification_response.content:
                contains_newlines = '\n' in classification_response.content
                contains_literal_backslash_n = '\\n' in classification_response.content
                logger.info(f"🤖 [AI_CLASSIFIER] Content length: {len(classification_response.content)}")
                logger.info(f"🤖 [AI_CLASSIFIER] Content contains newlines: {contains_newlines}")
                logger.info(f"🤖 [AI_CLASSIFIER] Content contains literal \\n: {contains_literal_backslash_n}")
                logger.info(f"🤖 [AI_CLASSIFIER] First 100 chars: {repr(classification_response.content[:100])}")
            
            if classification_response.error:
                # Use AI fallback classification instead of static keyword matching
                logger.warning(f"⚠️ [AI_CLASSIFIER] AI classification failed, using AI fallback")
                return await self._ai_fallback_classification(message, is_interruption)
            
            # Parse the JSON response
            try:
                cleaned_content = classification_response.content.strip()
                logger.info(f"🧹 [AI_CLASSIFIER] Cleaning content: {repr(cleaned_content)}")
                
                # Handle literal newline characters in JSON
                if '\\n' in cleaned_content:
                    # Replace literal \n with actual newlines
                    cleaned_content = cleaned_content.replace('\\n', '\n')
                    logger.info(f"🧹 [AI_CLASSIFIER] Fixed newlines: {repr(cleaned_content)}")
                
                # Try to find JSON content if there's extra text
                json_start = cleaned_content.find('{')
                json_end = cleaned_content.rfind('}') + 1
                if json_start != -1 and json_end > json_start:
                    cleaned_content = cleaned_content[json_start:json_end]
                    logger.info(f"🧹 [AI_CLASSIFIER] Extracted JSON: {repr(cleaned_content)}")
                
                # Clean the JSON string to remove problematic whitespace
                # This handles cases where the AI returns JSON with extra formatting
                # Remove extra whitespace around colons and commas
                cleaned_content = re.sub(r'\s*:\s*', ':', cleaned_content)
                cleaned_content = re.sub(r'\s*,\s*', ',', cleaned_content)
                # Ensure proper spacing around braces
                cleaned_content = re.sub(r'{\s*', '{', cleaned_content)
                cleaned_content = re.sub(r'\s*}', '}', cleaned_content)
                cleaned_content = re.sub(r'\s*{\s*', '{', cleaned_content)
                cleaned_content = re.sub(r'\s*}\s*', '}', cleaned_content)
                
                logger.info(f"🧹 [AI_CLASSIFIER] Final cleaned JSON: {repr(cleaned_content)}")
                
                data = json.loads(cleaned_content)
                logger.info(f"✅ [AI_CLASSIFIER] Successfully parsed JSON: {data}")
                
                # Expecting: {"message": ..., "summary": ..., "confidence": ...}
                message = data.get("message", "")
                summary = data.get("summary", "")
                confidence = float(data.get("confidence", 0.0))
                
                logger.info(f"📊 [AI_CLASSIFIER] Parsed fields - message: '{message}', summary: '{summary}', confidence: {confidence}")
                
                if not message or not summary:
                    raise ValueError("Missing required fields in classification response")
                
                # Determine next_action based on the message content and summary
                next_action = NextAction.PROCESS_AI  # Default
                previous_context = None
                
                # Check for memory query indicators in the message
                message_lower = message.lower()
                summary_lower = summary.lower()
                
                if any(indicator in message_lower for indicator in ["memory_query", "conversation history", "previous conversation"]):
                    next_action = NextAction.MEMORY_QUERY
                    logger.info(f"🔍 [AI_CLASSIFIER] Memory query detected from message: '{message}'")
                elif any(indicator in summary_lower for indicator in ["memory", "conversation history", "previous conversation"]):
                    next_action = NextAction.MEMORY_QUERY
                    logger.info(f"🔍 [AI_CLASSIFIER] Memory query detected from summary: '{summary}'")
                elif "privacy" in message_lower or "privacy" in summary_lower:
                    next_action = NextAction.PRIVACY_COMMAND
                elif "consent" in message_lower or "consent" in summary_lower:
                    next_action = NextAction.CONSENT_COMMAND
                elif "spam" in message_lower or "spam" in summary_lower:
                    next_action = NextAction.SPAM
                elif "error" in message_lower or "error" in summary_lower:
                    next_action = NextAction.ERROR
                elif "unsupported" in message_lower or "unsupported" in summary_lower:
                    next_action = NextAction.UNSUPPORTED
                
                if is_interruption and phone_number:
                    previous_context = self._get_previous_context(phone_number)
                
                result = ClassificationResult(
                    success=True,
                    message=message,
                    reasoning="",  # Not provided in new schema
                    confidence=confidence,
                    next_action=next_action,
                    summary=summary,
                    is_interruption=is_interruption,
                    previous_context=previous_context
                )
                
                logger.info(f"✅ [AI_CLASSIFIER] Classification result created successfully")
                logger.info(f"🎯 [AI_CLASSIFIER] Final next_action: {next_action}")
                return result
                
            except Exception as e:
                logger.error(f"❌ [AI_CLASSIFIER] Failed to parse classification response: {e}")
                logger.error(f"❌ [AI_CLASSIFIER] Raw content that failed: {repr(classification_response.content)}")
                logger.error(f"❌ [AI_CLASSIFIER] Error type: {type(e)}")
                logger.error(f"❌ [AI_CLASSIFIER] Error args: {e.args}")
                import traceback
                logger.error(f"❌ [AI_CLASSIFIER] Traceback: {traceback.format_exc()}")
                # Use AI fallback classification instead of static keyword matching
                logger.warning(f"⚠️ [AI_CLASSIFIER] AI classification failed, using AI fallback")
                return await self._ai_fallback_classification(message, is_interruption)
        except Exception as e:
            # Create a safe error context without problematic keys
            safe_context = {
                "operation": "classify_message",
                "message": message[:50] if message else "",
                "error_type": type(e).__name__,
                "error_message": str(e)
            }
            
            # Log the error safely without using the problematic log_error function
            logger.error(f"❌ [AI_CLASSIFIER] Classification failed: {e}")
            logger.error(f"❌ [AI_CLASSIFIER] Error type: {type(e).__name__}")
            logger.error(f"❌ [AI_CLASSIFIER] Error message: {str(e)}")
            
            # Use AI fallback classification instead of static keyword matching
            logger.warning(f"⚠️ [AI_CLASSIFIER] Primary classification failed, using AI fallback")
            return await self._ai_fallback_classification(message, is_interruption)
    
    def _check_for_interruption(self, phone_number: str, message: str) -> bool:
        """Check if this message is interrupting an ongoing conversation."""
        if not phone_number:
            return False
        
        # Check if there's an active conversation for this phone number
        if phone_number in self.active_conversations:
            conversation = self.active_conversations[phone_number]
            
            # Check if the conversation is still active (within last 5 minutes)
            time_diff = datetime.now(timezone.utc) - conversation["last_message_time"]
            if time_diff.total_seconds() < 300:  # 5 minutes
                return True
        
        return False
    
    def _get_previous_context(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """Get previous conversation context for interruption handling."""
        if phone_number in self.active_conversations:
            return self.active_conversations[phone_number]
        return None
    
    def update_conversation_context(self, phone_number: str, message: str, 
                                  classification_result: ClassificationResult):
        """Update conversation context for interruption detection."""
        if not phone_number:
            return
        
        self.active_conversations[phone_number] = {
            "last_message": message,
            "last_message_time": datetime.now(timezone.utc),
            "classification": classification_result.__dict__,
            "conversation_start": self.active_conversations.get(phone_number, {}).get(
                "conversation_start", datetime.now(timezone.utc)
            )
        }
    
    def clear_conversation_context(self, phone_number: str):
        """Clear conversation context when processing is complete."""
        if phone_number in self.active_conversations:
            del self.active_conversations[phone_number]
    
    async def get_classification_stats(self) -> Dict[str, Any]:
        """Get classification statistics."""
        # This would typically query a database for stats
        return {
            "total_classifications": 0,
            "success_rate": 0.95,
            "average_confidence": 0.8,
            "action_distribution": {
                "process_ai": 0.6,
                "interruption": 0.1,
                "privacy_command": 0.1,
                "consent_command": 0.05,
                "spam": 0.1,
                "error": 0.03,
                "unsupported": 0.02
            },
            "active_conversations": len(self.active_conversations)
        }

    async def _ai_fallback_classification(self, message: str, is_interruption: bool = False) -> ClassificationResult:
        """AI-powered fallback classification when main classification fails."""
        try:
            # LATE IMPORT to avoid circular import
            from ..services.ai_router import ai_router
            
            # Create a simplified prompt for fallback classification
            fallback_prompt = f'''You are an AI message classifier for Zara, a friendly SMS-based AI assistant for users across Africa. Classify this SMS message and respond with ONLY a JSON object:

{{
  "message": "The classification decision",
  "summary": "Brief summary",
  "confidence": float (0.1-1.0)
}}

CLASSIFICATION TYPES:
- PROCESS_AI: Standard questions, information requests
- MEMORY_QUERY: Questions about previous conversations, history requests
- INTRODUCTION: Requests for introduction, "who are you", onboarding questions
- PRIVACY_COMMAND: Privacy, data deletion, opt-out requests
- CONSENT_COMMAND: Consent, tracking, analytics requests
- SPAM: Unwanted advertisements, scams
- ERROR: Too short, unclear, or error messages
- UNSUPPORTED: Doesn't fit any category

EXAMPLES:
- "What was the last question I asked?" → MEMORY_QUERY
- "Who is Zara?" → INTRODUCTION
- "What's the weather?" → PROCESS_AI
- "Delete my data" → PRIVACY_COMMAND
- "Buy now!" → SPAM

Message: "{message}"

JSON response:'''

            # Use the fastest/cheapest AI model for fallback classification
            classification_response = await ai_router.process_with_fallback(
                query=fallback_prompt,
                user_id="classifier_fallback",
                phone_number=None,
                context={
                    "classification": True,
                    "fallback": True,
                    "message_length": len(message),
                    "is_interruption": is_interruption
                }
            )
            
            if classification_response.error:
                # If AI fallback also fails, return a basic error classification
                return ClassificationResult(
                    success=False,
                    message="Classification failed",
                    reasoning="Both primary and fallback AI classification failed",
                    confidence=0.1,
                    next_action=NextAction.ERROR,
                    summary="Classification service error",
                    is_interruption=is_interruption
                )
            
            # Parse the JSON response
            try:
                cleaned_content = classification_response.content.strip()
                
                # Extract JSON if wrapped in code blocks
                if '```json' in cleaned_content:
                    json_start = cleaned_content.find('```json') + 7
                    json_end = cleaned_content.find('```', json_start)
                    if json_start != -1 and json_end > json_start:
                        cleaned_content = cleaned_content[json_start:json_end]
                
                # Clean the JSON string
                cleaned_content = re.sub(r'\s*:\s*', ':', cleaned_content)
                cleaned_content = re.sub(r'\s*,\s*', ',', cleaned_content)
                cleaned_content = re.sub(r'{\s*', '{', cleaned_content)
                cleaned_content = re.sub(r'\s*}', '}', cleaned_content)
                
                data = json.loads(cleaned_content)
                
                # Extract fields
                message_text = data.get("message", "")
                summary = data.get("summary", "")
                confidence = float(data.get("confidence", 0.0))
                
                # Determine next_action based on the message content
                next_action = NextAction.PROCESS_AI  # Default
                message_lower = message_text.lower()
                summary_lower = summary.lower()
                
                if any(indicator in message_lower for indicator in ["memory_query", "conversation history", "previous conversation"]):
                    next_action = NextAction.MEMORY_QUERY
                elif any(indicator in summary_lower for indicator in ["memory", "conversation history", "previous conversation"]):
                    next_action = NextAction.MEMORY_QUERY
                elif "privacy" in message_lower or "privacy" in summary_lower:
                    next_action = NextAction.PRIVACY_COMMAND
                elif "consent" in message_lower or "consent" in summary_lower:
                    next_action = NextAction.CONSENT_COMMAND
                elif "spam" in message_lower or "spam" in summary_lower:
                    next_action = NextAction.SPAM
                elif "error" in message_lower or "error" in summary_lower:
                    next_action = NextAction.ERROR
                elif "unsupported" in message_lower or "unsupported" in summary_lower:
                    next_action = NextAction.UNSUPPORTED
                
                return ClassificationResult(
                    success=True,
                    message=message_text,
                    reasoning="AI fallback classification",
                    confidence=confidence,
                    next_action=next_action,
                    summary=summary,
                    is_interruption=is_interruption
                )
                
            except Exception as e:
                logger.error(f"❌ [AI_CLASSIFIER] Failed to parse fallback classification response: {e}")
                # Return basic error classification
                return ClassificationResult(
                    success=False,
                    message="Fallback classification failed",
                    reasoning=f"Error parsing fallback response: {str(e)}",
                    confidence=0.1,
                    next_action=NextAction.ERROR,
                    summary="Fallback classification error",
                    is_interruption=is_interruption
                )
                
        except Exception as e:
            logger.error(f"❌ [AI_CLASSIFIER] Fallback AI classification failed: {e}")
            # Return basic error classification
            return ClassificationResult(
                success=False,
                message="Fallback classification failed",
                reasoning=f"Fallback AI error: {str(e)}",
                confidence=0.1,
                next_action=NextAction.ERROR,
                summary="Fallback classification error",
                is_interruption=is_interruption
            )


# Global message classifier instance
message_classifier = MessageClassifier() 