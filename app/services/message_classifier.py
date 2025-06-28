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

from ..core.config import settings
from ..core.logging import logger, log_error
from ..services.ai_router import ai_router


class NextAction(str, Enum):
    """Next action after message classification."""
    PROCESS_AI = "process_ai"
    PRIVACY_COMMAND = "privacy_command"
    CONSENT_COMMAND = "consent_command"
    SPAM = "spam"
    ERROR = "error"
    UNSUPPORTED = "unsupported"
    INTERRUPTION = "interruption"  # New action for message interruptions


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
        return """You are an AI message classifier for an SMS-based AI service. Your job is to analyze incoming SMS messages and determine the appropriate action to take.

Analyze the following SMS message and respond with a JSON object in this exact format:

{
  "success": boolean,
  "message": "Brief description of the decision",
  "reasoning": "Detailed explanation of why this decision was made",
  "confidence": float (between 0.1 and 1.0),
  "next_action": "process_ai|privacy_command|consent_command|spam|error|unsupported|interruption",
  "summary": "One sentence summary of the classification"
}

Next Action Definitions:
- "process_ai": User is asking a question or requesting information that requires AI processing
- "privacy_command": User is managing privacy settings (HELP, PRIVACY, STATUS, etc.)
- "consent_command": User is managing consent settings (ANALYTICS ON/OFF, HEALTH ON/OFF, etc.)
- "spam": Message appears to be spam, marketing, or inappropriate content
- "error": Message is malformed, too short, or cannot be processed
- "unsupported": Message is in an unsupported language or format
- "interruption": User is interrupting a previous conversation or adding to it

Guidelines:
- If the message contains questions, requests for information, or seems like a genuine query → process_ai
- If the message contains privacy-related keywords (HELP, PRIVACY, STATUS, WITHDRAW) → privacy_command
- If the message contains consent-related keywords (ANALYTICS, HEALTH, MARKETING, ON/OFF) → consent_command
- If the message is clearly spam, marketing, or inappropriate → spam
- If the message is too short (< 3 characters) or malformed → error
- If the message is in an unsupported language or format → unsupported
- If the message appears to be interrupting or continuing a previous conversation → interruption

SMS Message to classify: "{message}"

Respond with ONLY the JSON object, no additional text."""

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
            
            # Use the fastest/cheapest AI model for classification
            classification_response = await ai_router.process_with_fallback(
                query=self.classification_prompt.format(message=message),
                user_id=f"classifier_{phone_number}" if phone_number else "classifier",
                detected_language="en",  # Classification prompt is in English
                context={
                    "classification": True,
                    "phone_number": phone_number,
                    "message_length": len(message),
                    "is_interruption": is_interruption
                }
            )
            
            if not classification_response.success:
                # Fallback to basic classification
                return self._fallback_classification(message, is_interruption)
            
            # Parse the JSON response
            try:
                classification_data = json.loads(classification_response.content.strip())
                
                # Validate required fields
                required_fields = ["success", "message", "reasoning", "confidence", "next_action", "summary"]
                for field in required_fields:
                    if field not in classification_data:
                        raise ValueError(f"Missing required field: {field}")
                
                # Validate confidence
                confidence = float(classification_data["confidence"])
                if not (0.1 <= confidence <= 1.0):
                    confidence = max(0.1, min(1.0, confidence))
                
                # Validate next_action
                try:
                    next_action = NextAction(classification_data["next_action"])
                except ValueError:
                    next_action = NextAction.UNSUPPORTED
                
                # Override with interruption if detected
                if is_interruption and next_action == NextAction.PROCESS_AI:
                    next_action = NextAction.INTERRUPTION
                
                # Get previous context if this is an interruption
                previous_context = None
                if is_interruption and phone_number:
                    previous_context = self._get_previous_context(phone_number)
                
                return ClassificationResult(
                    success=bool(classification_data["success"]),
                    message=str(classification_data["message"]),
                    reasoning=str(classification_data["reasoning"]),
                    confidence=confidence,
                    next_action=next_action,
                    summary=str(classification_data["summary"]),
                    is_interruption=is_interruption,
                    previous_context=previous_context
                )
                
            except (json.JSONDecodeError, ValueError, KeyError) as e:
                logger.warning(f"Failed to parse classification response: {e}")
                return self._fallback_classification(message, is_interruption)
                
        except Exception as e:
            log_error(e, {"operation": "classify_message", "message": message[:50]})
            return ClassificationResult(
                success=False,
                message="Classification failed",
                reasoning=f"Error during classification: {str(e)}",
                confidence=0.1,
                next_action=NextAction.ERROR,
                summary="Classification service error"
            )
    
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
    
    def _fallback_classification(self, message: str, is_interruption: bool = False) -> ClassificationResult:
        """Fallback classification using simple keyword matching."""
        message_lower = message.lower().strip()
        
        # Privacy/consent commands
        privacy_keywords = ["help", "privacy", "status", "withdraw", "delete", "remove", "opt out"]
        consent_keywords = ["analytics", "health", "marketing", "tracking", "consent"]
        
        if any(keyword in message_lower for keyword in privacy_keywords):
            return ClassificationResult(
                success=True,
                message="Privacy command detected",
                reasoning="Message contains privacy-related keywords",
                confidence=0.8,
                next_action=NextAction.PRIVACY_COMMAND,
                summary="Privacy management command",
                is_interruption=is_interruption
            )
        
        if any(keyword in message_lower for keyword in consent_keywords):
            return ClassificationResult(
                success=True,
                message="Consent command detected",
                reasoning="Message contains consent-related keywords",
                confidence=0.8,
                next_action=NextAction.CONSENT_COMMAND,
                summary="Consent management command",
                is_interruption=is_interruption
            )
        
        # Spam detection
        spam_indicators = ["buy now", "click here", "limited time", "act now", "free money", "winner"]
        if any(indicator in message_lower for indicator in spam_indicators):
            return ClassificationResult(
                success=True,
                message="Spam detected",
                reasoning="Message contains spam indicators",
                confidence=0.7,
                next_action=NextAction.SPAM,
                summary="Spam message",
                is_interruption=is_interruption
            )
        
        # Default to AI processing (or interruption if detected)
        next_action = NextAction.INTERRUPTION if is_interruption else NextAction.PROCESS_AI
        return ClassificationResult(
            success=True,
            message="AI processing required",
            reasoning="Message appears to be a legitimate query",
            confidence=0.6,
            next_action=next_action,
            summary="Standard AI query" if not is_interruption else "Conversation interruption",
            is_interruption=is_interruption
        )
    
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


# Global message classifier instance
message_classifier = MessageClassifier() 