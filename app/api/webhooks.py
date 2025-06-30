"""
SMS webhook endpoints for Africa's Talking and Twilio.
Handles incoming SMS messages and routes them through the AI system.
"""

import asyncio
import hashlib
import hmac
import json
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from urllib.parse import unquote_plus

from fastapi import APIRouter, Request, HTTPException, Depends, BackgroundTasks
from fastapi.responses import PlainTextResponse
from loguru import logger
from motor.motor_asyncio import AsyncIOMotorClient

from ..core.config import settings
from ..core.logging import log_sms_received, log_error
from ..models.base import SMSWebhookPayload, APIResponse, MessageStatus
from ..services.sms_gateway import sms_gateway
from ..services.ai_router import ai_router
from ..services.memory_manager import memory_manager
from ..services.language_service import language_service
from ..services.analytics_service import analytics_service, AnalyticsContext
from ..services.cost_tracker import cost_tracker
from ..services.consent_service import sms_consent_service
from ..services.message_classifier import message_classifier, NextAction
from ..services.queue_processor import queue_processor, AIProcessingRequest
from ..services.websocket_manager import websocket_manager
from ..services.context_gathering_service import context_gathering_service
from .dependencies import get_current_user
from app.services.payment_request_handler import payment_request_handler

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


class SMSProcessor:
    """Process incoming SMS messages through the AI pipeline."""
    
    @staticmethod
    async def process_sms_message(phone_number: str, message_content: str, 
                                provider: str, provider_data: Dict[str, Any] = None) -> Dict[str, Any]:
        """Process incoming SMS message through the new classification and queue system."""
        try:
            # Log incoming SMS
            log_sms_received(phone_number, message_content, provider)
            
            # Initialize services if needed
            if not language_service.initialized:
                await language_service.initialize()
            if not queue_processor.connection:
                await queue_processor.initialize()
            
            # Create or get user ID
            user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
            
            # Check if user is new (by checking if user limits exist in MongoDB)
            user_limit_doc = await cost_tracker.user_limits_collection.find_one({"user_id": user_id})
            is_new_user = user_limit_doc is None
            if is_new_user:
                # This will create the user limit record
                await cost_tracker.get_user_limit(user_id)
                # Send welcome message (does NOT count towards credits)
                welcome_msg = (
                    "Hey there! I'm Zara, your AI assistant. I have access to the latest OpenAI, Anthropic, and Google models. "
                    "I can help you with research, writing, translations, brainstorming, and more. "
                    "Just text me your question or task—I'm here to help!"
                )
                await SMSProcessor._send_free_sms(phone_number, welcome_msg, provider, provider_data.get("is_test_mode", False) if provider_data else False)
            
            # Step 1: AI-powered message classification
            logger.info(f"🔍 [CLASSIFICATION] Starting AI classification for message: '{message_content}' from {phone_number}")
            
            classification_result = await message_classifier.classify_message(
                message_content, phone_number
            )
            
            logger.info(f"✅ [CLASSIFICATION] Result: {classification_result.next_action}")
            logger.info(f"📊 [CLASSIFICATION] Confidence: {classification_result.confidence}")
            logger.info(f"📝 [CLASSIFICATION] Summary: {classification_result.summary}")
            logger.info(f"💬 [CLASSIFICATION] Message: {classification_result.message}")
            logger.info(f"🌍 [CLASSIFICATION] Language: {classification_result.detected_language}")
            logger.info(f"🔄 [CLASSIFICATION] Is Interruption: {classification_result.is_interruption}")
            
            # Update conversation context for interruption detection
            message_classifier.update_conversation_context(phone_number, message_content, classification_result)
            
            # Log the classification result
            logger.info(f"Message classification for {phone_number}: {classification_result.next_action} (confidence: {classification_result.confidence})")
            
            # Step 2: Log message to database
            await SMSProcessor._log_message_to_database(
                phone_number, message_content, provider, provider_data, classification_result
            )
            
            # Extract test mode flag from provider data
            is_test_mode = provider_data.get("is_test_mode", False) if provider_data else False
            
            # Store incoming test message in test provider for admin dashboard
            if is_test_mode:
                test_provider = sms_gateway.get_test_provider()
                if test_provider:
                    test_message = {
                        "phone_number": phone_number,
                        "message": message_content,
                        "timestamp": datetime.now(timezone.utc),
                        "provider": "africas_talking",
                        "message_id": f"test_in_{datetime.now(timezone.utc).timestamp()}",
                        "status": "received",
                        "metadata": {"is_incoming": True}
                    }
                    test_provider.sent_messages.append(test_message)
                    
                    # Keep only last 100 messages to prevent memory bloat
                    if len(test_provider.sent_messages) > 100:
                        test_provider.sent_messages = test_provider.sent_messages[-100:]
                    
                    logger.info(f"[TEST MODE] Incoming test message stored for admin dashboard: {phone_number}")
            
            # Step 3: Handle based on classification result
            if classification_result.next_action in [NextAction.PROCESS_AI, NextAction.INTERRUPTION]:
                # Create user ID
                user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
                
                # Process language detection
                language_analysis = await language_service.process_sms_text(message_content)
                
                # Use default provider for complexity check (or pick based on config)
                provider_for_calc = provider if provider in ["claude-sonnet", "gemini-flash", "gpt-4o"] else "claude-sonnet"
                from app.services.credit_calculator import credit_calculator
                credit_calc = await credit_calculator.calculate_credits_needed(
                    text=message_content,
                    provider=provider_for_calc,
                    language=language_analysis["detected_language"]
                )
                credits_needed = credit_calc["credits_needed"]
                
                # Check user credits
                user_credit_ok = await cost_tracker.can_user_afford_credits(user_id, credits_needed)
                if not user_credit_ok:
                    # Check if this is a payment confirmation message
                    if message_content.upper().strip() in ["PAY", "CANCEL"]:
                        # Handle payment confirmation
                        payment_result = await payment_request_handler.handle_payment_confirmation(
                            phone_number, message_content
                        )
                        
                        if payment_result["success"]:
                            return "Payment confirmation processed"
                        else:
                            return "Payment confirmation failed"
                    
                    # Check if there's already a pending payment request
                    pending_payment = await payment_request_handler.get_pending_payment(phone_number)
                    if pending_payment:
                        # User has a pending payment request
                        payment_msg = "You have a pending payment request. Reply with PAY to confirm or CANCEL to cancel."
                        if classification_result.detected_language == "sw":
                            payment_msg = "Una ombi la malipo linalosubiri. Jibu PAY kuthibitisha au CANCEL kughairi."
                        
                        await SMSProcessor._send_free_sms(phone_number, payment_msg, provider, is_test_mode)
                        return "Payment reminder sent"
                    
                    # Calculate cost in USD
                    cost_usd = credit_calc["cost_usd"]
                    
                    # Create payment request
                    payment_request_result = await payment_request_handler.create_payment_request(
                        phone_number=phone_number,
                        credits_needed=credits_needed,
                        cost_usd=cost_usd,
                        original_message=message_content
                    )
                    
                    if payment_request_result["success"]:
                        # Send payment request message
                        payment_msg = f"Reply with PAY to purchase {credits_needed} credits for ${cost_usd:.3f} or CANCEL to cancel."
                        if classification_result.detected_language == "sw":
                            payment_msg = f"Jibu PAY kununua mikopo {credits_needed} kwa ${cost_usd:.3f} au CANCEL kughairi."
                        
                        await SMSProcessor._send_free_sms(phone_number, payment_msg, provider, is_test_mode)
                        
                        # Broadcast to websocket for admin dashboard
                        try:
                            message_dict = {
                                "phone_number": phone_number,
                                "message": payment_msg,
                                "provider": "africas_talking",
                                "is_free": True,
                                "is_test_mode": is_test_mode,
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                                "status": "sent",
                                "message_id": f"payment_request_{datetime.now(timezone.utc).timestamp()}",
                                "metadata": {
                                    "live_feed": True, 
                                    "payment_request": True,
                                    "credits_needed": credits_needed,
                                    "cost_usd": cost_usd
                                }
                            }
                            asyncio.create_task(websocket_manager.notify_new_message(message_dict))
                        except Exception as e:
                            logger.warning(f"[LIVE FEED] Failed to broadcast payment request via WebSocket: {e}")
                        
                        return {
                            "success": True,
                            "phone_number": phone_number,
                            "message_type": "payment_request_sent",
                            "response_sent": payment_msg,
                            "classification": classification_result.__dict__,
                            "credits_needed": credits_needed,
                            "cost_usd": cost_usd
                        }
                    else:
                        # Payment request creation failed
                        error_msg = "Unable to process payment request. Please try again."
                        if classification_result.detected_language == "sw":
                            error_msg = "Hawezi kufanya ombi la malipo. Tafadhali jaribu tena."
                        
                        await SMSProcessor._send_free_sms(phone_number, error_msg, provider, is_test_mode)
                        return {
                            "success": False,
                            "phone_number": phone_number,
                            "message_type": "payment_request_failed",
                            "response_sent": error_msg,
                            "classification": classification_result.__dict__,
                            "credits_needed": credits_needed
                        }
                
                # Enqueue AI processing request
                ai_request = AIProcessingRequest(
                    user_id=user_id,
                    phone_number=phone_number,
                    original_message=message_content,
                    normalized_message=language_analysis["normalized_text"],
                    detected_language=language_analysis["detected_language"],
                    provider=provider,
                    provider_data=provider_data or {},
                    classification_result=classification_result.__dict__,
                    timestamp=datetime.now(timezone.utc),
                    is_interruption=classification_result.is_interruption,
                    previous_context=classification_result.previous_context
                )
                
                await queue_processor.enqueue_ai_request(ai_request)
                
                return {
                    "success": True,
                    "phone_number": phone_number,
                    "message_type": "ai_processing_queued",
                    "classification": classification_result.__dict__,
                    "is_interruption": classification_result.is_interruption,
                    "credits_needed": credits_needed
                }
            
            elif classification_result.next_action == NextAction.MEMORY_QUERY:
                # Handle memory queries - retrieve previous conversation history
                logger.info(f"🔍 [MEMORY] Processing memory query for {phone_number}: {message_content}")
                
                # Send immediate "Searching..." response (FREE - system feedback)
                searching_msg = "Searching your conversation history..."
                if classification_result.detected_language == "sw":
                    searching_msg = "Ninafanya tafiti katika historia ya mazungumzo yako..."
                
                await SMSProcessor._send_free_sms(phone_number, searching_msg, provider, is_test_mode)
                
                # Retrieve conversation history from memory
                try:
                    # Initialize memory manager if needed
                    if not memory_manager.initialized:
                        await memory_manager.initialize()
                    
                    # Get user's conversation history
                    history = await memory_manager.episodic_memory.get_user_history(user_id, limit=5)
                    
                    if history:
                        # Format the history for the user
                        memory_response = await SMSProcessor._synthesize_memory_response(message_content, history, classification_result.detected_language)
                        
                        await SMSProcessor._send_free_sms(phone_number, memory_response, provider, is_test_mode)
                        
                        logger.info(f"✅ [MEMORY] Memory query processed for {phone_number}: {len(history)} items found")
                        
                        return {
                            "success": True,
                            "phone_number": phone_number,
                            "message_type": "memory_query_processed",
                            "classification": classification_result.__dict__,
                            "searching_sent": searching_msg,
                            "memory_response_sent": memory_response,
                            "history_items_found": len(history)
                        }
                    else:
                        # No history found
                        no_history_msg = "I don't have any previous conversation history for you yet."
                        if classification_result.detected_language == "sw":
                            no_history_msg = "Sina historia ya mazungumzo yako ya awali bado."
                        
                        await SMSProcessor._send_free_sms(phone_number, no_history_msg, provider, is_test_mode)
                        
                        logger.info(f"ℹ️ [MEMORY] No conversation history found for {phone_number}")
                        
                        return {
                            "success": True,
                            "phone_number": phone_number,
                            "message_type": "memory_query_no_history",
                            "classification": classification_result.__dict__,
                            "searching_sent": searching_msg,
                            "no_history_response_sent": no_history_msg
                        }
                        
                except Exception as memory_error:
                    logger.error(f"❌ [MEMORY] Error processing memory query for {phone_number}: {memory_error}")
                    
                    # Send error response
                    memory_error_msg = "Sorry, I couldn't retrieve your conversation history. Please try again."
                    if classification_result.detected_language == "sw":
                        memory_error_msg = "Samahani, sikuweza kupata historia ya mazungumzo yako. Tafadhali jaribu tena."
                    
                    await SMSProcessor._send_free_sms(phone_number, memory_error_msg, provider, is_test_mode)
                    
                    return {
                        "success": False,
                        "phone_number": phone_number,
                        "message_type": "memory_query_error",
                        "classification": classification_result.__dict__,
                        "searching_sent": searching_msg,
                        "error_response_sent": memory_error_msg,
                        "error": str(memory_error)
                    }
            
            elif classification_result.next_action in [NextAction.PRIVACY_COMMAND, NextAction.CONSENT_COMMAND]:
                # Handle privacy/consent commands immediately (FREE - system feedback)
                consent_response = await sms_consent_service.handle_consent_request(
                    user_id, phone_number, message_content, "en"
                )
                
                await SMSProcessor._send_free_sms(phone_number, consent_response[0], provider)
                
                return {
                    "success": True,
                    "phone_number": phone_number,
                    "message_type": "consent_command",
                    "response_sent": consent_response[0],
                    "classification": classification_result.__dict__
                }
            
            elif classification_result.next_action == NextAction.SPAM:
                # Handle spam - send minimal response (FREE - system feedback)
                spam_msg = "Message not processed."
                if classification_result.detected_language == "sw":
                    spam_msg = "Ujumbe haujafanyiwa kazi."
                
                await SMSProcessor._send_free_sms(phone_number, spam_msg, provider)
                
                return {
                    "success": True,
                    "phone_number": phone_number,
                    "message_type": "spam",
                    "response_sent": spam_msg,
                    "classification": classification_result.__dict__
                }
            
            elif classification_result.next_action == NextAction.ERROR:
                # Handle error cases (FREE - system feedback)
                error_msg = "Sorry, I couldn't understand your message. Please try again."
                if classification_result.detected_language == "sw":
                    error_msg = "Samahani, sikuweza kuelewa ujumbe wako. Tafadhali jaribu tena."
                
                await SMSProcessor._send_free_sms(phone_number, error_msg, provider)
                
                return {
                    "success": True,
                    "phone_number": phone_number,
                    "message_type": "error",
                    "response_sent": error_msg,
                    "classification": classification_result.__dict__
                }
            
            elif classification_result.next_action == NextAction.CONTEXT_GATHERING:
                # Handle context gathering - start or continue multi-step conversation
                logger.info(f"🔄 [CONTEXT] Processing context gathering for {phone_number}: {message_content}")
                
                # Initialize context gathering service if needed
                if not hasattr(context_gathering_service, 'initialized'):
                    await context_gathering_service.initialize()
                    context_gathering_service.initialized = True
                
                # Check if user is already in a context gathering conversation
                if context_gathering_service.is_in_context_gathering(phone_number):
                    # Process user's response to previous question
                    is_complete, next_question, updated_context = context_gathering_service.process_user_response(
                        phone_number, message_content
                    )
                    
                    if is_complete:
                        # Context gathering is complete, now process the original query with context
                        context_msg = "Thanks! Now I can give you a better answer. Let me process your question..."
                        if classification_result.detected_language == "sw":
                            context_msg = "Asante! Sasa naweza kukupa jibu bora. Wacha nifanye kazi na swali lako..."
                        
                        await SMSProcessor._send_free_sms(phone_number, context_msg, provider, is_test_mode)
                        
                        # Process the original query with gathered context
                        return await SMSProcessor._process_with_context(
                            phone_number, message_content, provider, provider_data, 
                            updated_context, classification_result
                        )
                    else:
                        # Ask the next question
                        await SMSProcessor._send_free_sms(phone_number, next_question, provider, is_test_mode)
                        
                        return {
                            "success": True,
                            "phone_number": phone_number,
                            "message_type": "context_gathering_question",
                            "response_sent": next_question,
                            "classification": classification_result.__dict__,
                            "context_gathering": True
                        }
                else:
                    # Start new context gathering conversation
                    user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
                    conversation = context_gathering_service.start_conversation(phone_number, user_id)
                    
                    # Get the first question
                    first_question = context_gathering_service.get_next_question(phone_number)
                    if first_question:
                        await SMSProcessor._send_free_sms(phone_number, first_question.question, provider, is_test_mode)
                        
                        return {
                            "success": True,
                            "phone_number": phone_number,
                            "message_type": "context_gathering_started",
                            "response_sent": first_question.question,
                            "classification": classification_result.__dict__,
                            "context_gathering": True
                        }
                    else:
                        # No questions available, fall back to regular processing
                        logger.warning(f"⚠️ [CONTEXT] No context questions available for {phone_number}, falling back to regular processing")
                        return await SMSProcessor._process_with_context(
                            phone_number, message_content, provider, provider_data, 
                            {}, classification_result
                        )
            
            else:  # UNSUPPORTED
                # Handle unsupported messages (FREE - system feedback)
                unsupported_msg = "Sorry, this type of message is not supported."
                if classification_result.detected_language == "sw":
                    unsupported_msg = "Samahani, aina hii ya ujumbe haitengenezwi."
                
                await SMSProcessor._send_free_sms(phone_number, unsupported_msg, provider)
            
            return {
                "success": True,
                "phone_number": phone_number,
                    "message_type": "unsupported",
                    "response_sent": unsupported_msg,
                    "classification": classification_result.__dict__
            }
            
        except Exception as e:
            log_error(e, {
                "operation": "process_sms_message",
                "phone": phone_number,
                "provider": provider
            })
            
            # Send error response (FREE - system feedback)
            error_msg = "Sorry, something went wrong. Please try again."
            try:
                await SMSProcessor._send_free_sms(phone_number, error_msg, provider)
            except:
                pass  # Don't fail if error SMS fails
            
            return {
                "success": False,
                "error": str(e),
                "phone_number": phone_number,
                "original_message": message_content
            }
    
    @staticmethod
    async def _send_free_sms(phone_number: str, message: str, provider: str, is_test_mode: bool = False):
        """Send SMS for free (system feedback - no cost tracking)."""
        try:
            if is_test_mode:
                # In test mode, store message in test provider for admin dashboard display
                logger.info(f"[TEST MODE] Free system SMS would be sent to {phone_number}: {message[:50]}...")
                
                # Store in test provider's sent_messages list for admin dashboard
                test_provider = sms_gateway.get_test_provider()
                if test_provider:
                    test_message = {
                        "phone_number": phone_number,
                        "message": message,
                        "timestamp": datetime.now(timezone.utc),
                        "provider": "test",
                        "message_id": f"test_free_{datetime.now(timezone.utc).timestamp()}",
                        "status": "sent",
                        "metadata": {"is_free_system_message": True, "original_provider": provider}
                    }
                    test_provider.sent_messages.append(test_message)
                    
                    # Keep only last 100 messages to prevent memory bloat
                    if len(test_provider.sent_messages) > 100:
                        test_provider.sent_messages = test_provider.sent_messages[-100:]
                    
                    # Broadcast to WebSocket connections for real-time updates
                    try:
                        asyncio.create_task(websocket_manager.notify_new_message(test_message))
                    except Exception as e:
                        logger.warning(f"Failed to broadcast test message via WebSocket: {e}")
                    
                    logger.info(f"[TEST MODE] Test message stored for admin dashboard: {phone_number}")
            else:
                # Send directly without cost tracking
                await sms_gateway.send_sms(phone_number, message)
                logger.info(f"Free system SMS sent to {phone_number}: {message[:50]}...")
        except Exception as e:
            log_error(e, {"operation": "send_free_sms", "phone_number": phone_number})
    
    @staticmethod
    async def _log_message_to_database(phone_number: str, message_content: str, 
                                     provider: str, provider_data: Dict[str, Any], 
                                     classification_result) -> None:
        """Log incoming message to database with classification results."""
        try:
            mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
            db = mongo_client.sms_ai_service
            messages = db.sms_messages
            
            message_doc = {
                "phone_number": phone_number,
                "message_content": message_content,
                "direction": "inbound",
                "provider": provider,
                "provider_data": provider_data or {},
                "status": MessageStatus.RECEIVED,
                "received_at": datetime.now(timezone.utc),
                "classification": {
                    "success": classification_result.success,
                    "message": classification_result.message,
                    "reasoning": classification_result.reasoning,
                    "confidence": classification_result.confidence,
                    "next_action": classification_result.next_action.value if hasattr(classification_result.next_action, 'value') else classification_result.next_action,
                    "summary": classification_result.summary,
                    "is_interruption": classification_result.is_interruption
                },
                "status_history": [{
                    "status": "received",
                    "timestamp": datetime.now(timezone.utc),
                    "metadata": {
                        "provider": provider,
                        "classification": classification_result.__dict__
                    }
                }]
            }
            
            await messages.insert_one(message_doc)
            logger.info(f"Message logged to database for {phone_number}")
            
        except Exception as e:
            log_error(e, {"operation": "log_message_to_database", "phone_number": phone_number})
    
    @staticmethod
    async def _synthesize_memory_response(memory_query: str, history: list, language: str = "en") -> str:
        """Intelligently synthesize memory response using AI analysis."""
        try:
            if not history:
                no_history_msg = "I don't have any previous conversation history to share with you yet."
                if language == "sw":
                    no_history_msg = "Sina historia ya mazungumzo ya awali ya kushiriki na wewe bado."
                return no_history_msg
            
            # Format conversation history for AI analysis
            conversation_context = []
            for i, item in enumerate(history[:5], 1):  # Use last 5 interactions
                query = item.get("content", {}).get("query", "Unknown")
                response = item.get("content", {}).get("response", "No response recorded")
                timestamp = item.get("created_at", "Unknown time")
                
                conversation_context.append({
                    "interaction": i,
                    "query": query,
                    "response": response,
                    "timestamp": timestamp
                })
            
            # Create AI prompt for memory synthesis
            if language == "sw":
                prompt = f"""You are Zara, a helpful AI assistant. Answer this memory query based on the conversation history.

Memory Query: "{memory_query}"

Conversation History:
"""
                for item in conversation_context:
                    prompt += f"""
Interaction {item['interaction']}:
Question: {item['query']}
Response: {item['response']}
Time: {item['timestamp']}
"""
                prompt += """

Instructions:
- Analyze what the user is asking about from their memory query
- Provide a direct, factual response in Swahili
- Be concise and to the point
- If the answer is 'no', briefly acknowledge and offer a relevant, helpful follow-up question or suggestion (e.g., 'No, you haven't. Is this something that is of interest to you?')
- Focus on answering the specific question asked
- If the query is about a specific topic, focus on that topic from the history
- Do not use greetings or pleasantries like "Jambo" or "Habari"
- Do not include any prefixes, names, or labels (like 'Assistant:'). Only return the direct answer.
- Keep responses under 140 characters

Respond in Swahili:"""
            else:
                prompt = f"""You are Zara, a helpful AI assistant. Answer this memory query based on the conversation history.

Memory Query: "{memory_query}"

Conversation History:
"""
                for item in conversation_context:
                    prompt += f"""
Interaction {item['interaction']}:
Question: {item['query']}
Response: {item['response']}
Time: {item['timestamp']}
"""
                prompt += """

Instructions:
- Analyze what the user is asking about from their memory query
- Provide a direct, factual response
- Be concise and to the point
- If the answer is 'no', briefly acknowledge and offer a relevant, helpful follow-up question or suggestion (e.g., 'No, you haven't. Is this something that is of interest to you?')
- Focus on answering the specific question asked
- If the query is about a specific topic, focus on that topic from the history
- Do not use greetings or pleasantries
- Do not include any prefixes, names, or labels (like 'Assistant:'). Only return the direct answer.
- Keep responses under 140 characters

Respond:"""
            
            # Use AI router to generate intelligent response
            try:
                from ..services.ai_router import ai_router
                
                # Create user_id for AI processing
                user_id = f"sms_user_memory_synthesis"
                
                ai_response = await ai_router.process_with_fallback(prompt, user_id)
                
                if ai_response.success and ai_response.content:
                    # Clean and format the response
                    response = ai_response.content.strip()
                    
                    # Truncate if too long for SMS
                    if len(response) > 160:
                        response = response[:157] + "..."
                    
                    return response
                else:
                    # Fallback to simple formatting if AI fails
                    return SMSProcessor._format_memory_response_fallback(history, language)
                    
            except Exception as ai_error:
                logger.warning(f"AI memory synthesis failed, using fallback: {ai_error}")
                return SMSProcessor._format_memory_response_fallback(history, language)
            
        except Exception as e:
            logger.error(f"Error synthesizing memory response: {e}")
            return "Sorry, I couldn't process your memory query. Please try again."
    
    @staticmethod
    def _format_memory_response_fallback(history: list, language: str = "en") -> str:
        """Fallback formatting for memory response when AI synthesis fails."""
        try:
            if not history:
                return "No conversation history found."
            
            # Limit to last 3 interactions to keep SMS short
            recent_history = history[:3]
            
            if language == "sw":
                # Swahili format
                response = "Historia ya mazungumzo yako ya hivi karibuni:\n\n"
                for i, item in enumerate(recent_history, 1):
                    query = item.get("content", {}).get("query", "Unknown")
                    response += f"{i}. Swali: {query[:50]}...\n"
                    if i < len(recent_history):
                        response += "\n"
            else:
                # English format
                response = "Your recent conversation history:\n\n"
                for i, item in enumerate(recent_history, 1):
                    query = item.get("content", {}).get("query", "Unknown")
                    response += f"{i}. Question: {query[:50]}...\n"
                    if i < len(recent_history):
                        response += "\n"
            
            # Truncate if too long for SMS
            if len(response) > 160:
                response = response[:157] + "..."
            
            return response
            
        except Exception as e:
            logger.error(f"Error formatting memory response fallback: {e}")
            return "Error retrieving conversation history."
    
    @staticmethod
    async def _process_with_context(phone_number: str, original_message: str, provider: str, 
                                  provider_data: Dict[str, Any], user_context: Dict[str, Any], 
                                  classification_result) -> Dict[str, Any]:
        """Process a query with gathered user context."""
        try:
            # Create user ID
            user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
            
            # Process language detection
            language_analysis = await language_service.process_sms_text(original_message)
            
            # Use default provider for complexity check
            provider_for_calc = provider if provider in ["claude-sonnet", "gemini-flash", "gpt-4o"] else "claude-sonnet"
            from app.services.credit_calculator import credit_calculator
            credit_calc = await credit_calculator.calculate_credits_needed(
                text=original_message,
                provider=provider_for_calc,
                language=language_analysis["detected_language"]
            )
            credits_needed = credit_calc["credits_needed"]
            
            # Check user credits
            user_credit_ok = await cost_tracker.can_user_afford_credits(user_id, credits_needed)
            if not user_credit_ok:
                # Calculate next reload time (next day at midnight UTC)
                now = datetime.now(timezone.utc)
                tomorrow = now + timedelta(days=1)
                next_reload = tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)
                reload_time_str = next_reload.strftime("%I:%M %p UTC")
                
                credit_limit_msg = f"Daily usage reached. Please try again at {reload_time_str} or purchase more credits."
                if classification_result.detected_language == "sw":
                    credit_limit_msg = f"Matumizi ya leo yamefikia kikomo. Jaribu tena saa {reload_time_str} au nunua mikopo zaidi."
                
                await SMSProcessor._send_free_sms(phone_number, credit_limit_msg, provider, provider_data.get("is_test_mode", False) if provider_data else False)
                
                return {
                    "success": False,
                    "phone_number": phone_number,
                    "message_type": "credit_limit_reached",
                    "response_sent": credit_limit_msg,
                    "classification": classification_result.__dict__,
                    "credits_needed": credits_needed
                }
            
            # Create AI processing request with context
            ai_request = AIProcessingRequest(
                user_id=user_id,
                phone_number=phone_number,
                original_message=original_message,
                normalized_message=language_analysis["normalized_text"],
                detected_language=language_analysis["detected_language"],
                provider=provider,
                provider_data=provider_data or {},
                classification_result=classification_result.__dict__,
                timestamp=datetime.now(timezone.utc),
                is_interruption=classification_result.is_interruption,
                previous_context=classification_result.previous_context,
                user_context=user_context  # Add gathered context
            )
            
            # Enqueue AI processing request
            await queue_processor.enqueue_ai_request(ai_request)
            
            return {
                "success": True,
                "phone_number": phone_number,
                "message_type": "ai_processing_queued_with_context",
                "classification": classification_result.__dict__,
                "is_interruption": classification_result.is_interruption,
                "credits_needed": credits_needed,
                "user_context": user_context
            }
            
        except Exception as e:
            log_error(e, {
                "operation": "process_with_context",
                "phone": phone_number,
                "provider": provider
            })
            
            # Send error response
            error_msg = "Sorry, something went wrong. Please try again."
            try:
                await SMSProcessor._send_free_sms(phone_number, error_msg, provider)
            except:
                pass
            
            return {
                "success": False,
                "error": str(e),
                "phone_number": phone_number,
                "original_message": original_message
            }


def verify_africas_talking_signature(request_body: bytes, signature: str) -> bool:
    """Verify Africa's Talking webhook signature."""
    if not settings.sms_gateway.sms_webhook_secret:
        return True  # Skip verification if no secret set
    
    try:
        expected_signature = hmac.new(
            settings.sms_gateway.sms_webhook_secret.encode(),
            request_body,
            hashlib.sha256
        ).hexdigest()
        
        return hmac.compare_digest(signature, expected_signature)
    except Exception as e:
        log_error(e, {"operation": "verify_at_signature"})
        return False


def verify_twilio_signature(request_body: bytes, signature: str, url: str) -> bool:
    """Verify Twilio webhook signature."""
    if not settings.sms_gateway.sms_webhook_secret:
        return True  # Skip verification if no secret set
    
    try:
        from twilio.request_validator import RequestValidator
        
        validator = RequestValidator(settings.sms_gateway.sms_webhook_secret)
        
        # Parse form data
        form_data = {}
        if request_body:
            for pair in request_body.decode().split('&'):
                if '=' in pair:
                    key, value = pair.split('=', 1)
                    form_data[unquote_plus(key)] = unquote_plus(value)
        
        return validator.validate(url, form_data, signature)
    except Exception as e:
        log_error(e, {"operation": "verify_twilio_signature"})
        return False


@router.post("/sms/at", response_class=PlainTextResponse)
async def africas_talking_webhook(request: Request, background_tasks: BackgroundTasks):
    """Handle incoming SMS from Africa's Talking."""
    try:
        # Get request body and headers
        body = await request.body()
        signature = request.headers.get("X-Africas-Talking-Signature", "")
        
        # Check for test mode
        is_test_mode = (
            settings.application.debug or 
            request.headers.get("X-Admin-Test") == "true"
        )
        
        # Verify signature (skip in test mode or debug mode)
        if not is_test_mode:
            if not verify_africas_talking_signature(body, signature):
                raise HTTPException(status_code=401, detail="Invalid signature")
        
        # Parse form data
        form_data = await request.form()
        
        # Extract required fields
        phone_number = form_data.get("from", "")
        message_content = form_data.get("text", "")
        message_id = form_data.get("id", "")
        
        if not phone_number or not message_content:
            raise HTTPException(status_code=400, detail="Missing required fields")
        
        # Normalize phone number
        if not phone_number.startswith('+'):
            phone_number = '+' + phone_number
        
        # Classify the message to determine next action
        logger.info(f"🔍 [CLASSIFICATION] Starting AI classification for message: '{message_content}' from {phone_number}")
        
        classification_result = await message_classifier.classify_message(
            message_content, phone_number
        )
        
        logger.info(f"✅ [CLASSIFICATION] Result: {classification_result.next_action}")
        logger.info(f"📊 [CLASSIFICATION] Confidence: {classification_result.confidence}")
        logger.info(f"📝 [CLASSIFICATION] Summary: {classification_result.summary}")
        logger.info(f"💬 [CLASSIFICATION] Message: {classification_result.message}")
        logger.info(f"🌍 [CLASSIFICATION] Language: {classification_result.detected_language}")
        logger.info(f"🔄 [CLASSIFICATION] Is Interruption: {classification_result.is_interruption}")
        
        # Log the incoming message (use test storage if in test mode)
        await SMSProcessor._log_message_to_database(
            phone_number, message_content, "africas_talking", 
            {
                "message_id": message_id,
                "linkId": form_data.get("linkId", ""),
                "date": form_data.get("date", ""),
                "to": form_data.get("to", ""),
                "is_test_mode": is_test_mode
            },
            classification_result
        )
        
        # Extract test mode flag from provider data
        is_test_mode = form_data.get("is_test_mode", False) if form_data else False
        
        # Store incoming test message in test provider for admin dashboard
        if is_test_mode:
            test_provider = sms_gateway.get_test_provider()
            if test_provider:
                test_message = {
                    "phone_number": phone_number,
                    "message": message_content,
                    "timestamp": datetime.now(timezone.utc),
                    "provider": "africas_talking",
                    "message_id": f"test_in_{datetime.now(timezone.utc).timestamp()}",
                    "status": "received",
                    "metadata": {"is_incoming": True}
                }
                test_provider.sent_messages.append(test_message)
                
                # Keep only last 100 messages to prevent memory bloat
                if len(test_provider.sent_messages) > 100:
                    test_provider.sent_messages = test_provider.sent_messages[-100:]
                
                # Broadcast to WebSocket connections for real-time updates
                try:
                    asyncio.create_task(websocket_manager.notify_new_message(test_message))
                except Exception as e:
                    logger.warning(f"Failed to broadcast test message via WebSocket: {e}")
                
                logger.info(f"[TEST MODE] Incoming test message stored for admin dashboard: {phone_number}")
        
        # Handle different message types based on classification
        if classification_result.next_action == NextAction.PROCESS_AI:
            # Create user ID
            user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
            
            # Process language detection
            language_analysis = await language_service.process_sms_text(message_content)
            
            # Use default provider for complexity check (or pick based on config)
            provider_for_calc = "africas_talking" if "africas_talking" in ["claude-sonnet", "gemini-flash", "gpt-4o"] else "claude-sonnet"
            from app.services.credit_calculator import credit_calculator
            credit_calc = await credit_calculator.calculate_credits_needed(
                text=message_content,
                provider=provider_for_calc,
                language=language_analysis["detected_language"]
            )
            credits_needed = credit_calc["credits_needed"]
            
            # Check user credits
            user_credit_ok = await cost_tracker.can_user_afford_credits(user_id, credits_needed)
            if not user_credit_ok:
                # Check if this is a payment confirmation message
                if message_content.upper().strip() in ["PAY", "CANCEL"]:
                    # Handle payment confirmation
                    payment_result = await payment_request_handler.handle_payment_confirmation(
                        phone_number, message_content
                    )
                    
                    if payment_result["success"]:
                        return "Payment confirmation processed"
                    else:
                        return "Payment confirmation failed"
                
                # Check if there's already a pending payment request
                pending_payment = await payment_request_handler.get_pending_payment(phone_number)
                if pending_payment:
                    # User has a pending payment request
                    payment_msg = "You have a pending payment request. Reply with PAY to confirm or CANCEL to cancel."
                    if classification_result.detected_language == "sw":
                        payment_msg = "Una ombi la malipo linalosubiri. Jibu PAY kuthibitisha au CANCEL kughairi."
                    
                    await SMSProcessor._send_free_sms(phone_number, payment_msg, "africas_talking", is_test_mode)
                    return "Payment reminder sent"
                
                # Calculate cost in USD
                cost_usd = credit_calc["cost_usd"]
                
                # Create payment request
                payment_request_result = await payment_request_handler.create_payment_request(
                    phone_number=phone_number,
                    credits_needed=credits_needed,
                    cost_usd=cost_usd,
                    original_message=message_content
                )
                
                if payment_request_result["success"]:
                    # Send payment request message
                    payment_msg = f"Reply with PAY to purchase {credits_needed} credits for ${cost_usd:.3f} or CANCEL to cancel."
                    if classification_result.detected_language == "sw":
                        payment_msg = f"Jibu PAY kununua mikopo {credits_needed} kwa ${cost_usd:.3f} au CANCEL kughairi."
                    
                    await SMSProcessor._send_free_sms(phone_number, payment_msg, "africas_talking", is_test_mode)
                    
                    # Broadcast to websocket for admin dashboard
                    try:
                        message_dict = {
                            "phone_number": phone_number,
                            "message": payment_msg,
                            "provider": "africas_talking",
                            "is_free": True,
                            "is_test_mode": is_test_mode,
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "status": "sent",
                            "message_id": f"payment_request_{datetime.now(timezone.utc).timestamp()}",
                            "metadata": {
                                "live_feed": True, 
                                "payment_request": True,
                                "credits_needed": credits_needed,
                                "cost_usd": cost_usd
                            }
                        }
                        asyncio.create_task(websocket_manager.notify_new_message(message_dict))
                    except Exception as e:
                        logger.warning(f"[LIVE FEED] Failed to broadcast payment request via WebSocket: {e}")
                    
                    return {
                        "success": True,
                        "phone_number": phone_number,
                        "message_type": "payment_request_sent",
                        "response_sent": payment_msg,
                        "classification": classification_result.__dict__,
                        "credits_needed": credits_needed,
                        "cost_usd": cost_usd
                    }
                else:
                    # Payment request creation failed
                    error_msg = "Unable to process payment request. Please try again."
                    if classification_result.detected_language == "sw":
                        error_msg = "Hawezi kufanya ombi la malipo. Tafadhali jaribu tena."
                    
                    await SMSProcessor._send_free_sms(phone_number, error_msg, "africas_talking", is_test_mode)
                    return {
                        "success": False,
                        "phone_number": phone_number,
                        "message_type": "payment_request_failed",
                        "response_sent": error_msg,
                        "classification": classification_result.__dict__,
                        "credits_needed": credits_needed
                    }
            
            # Enqueue AI processing request
            ai_request = AIProcessingRequest(
                user_id=user_id,
                phone_number=phone_number,
                original_message=message_content,
                normalized_message=language_analysis["normalized_text"],
                detected_language=language_analysis["detected_language"],
                provider="africas_talking",
                provider_data={
                    "message_id": message_id,
                    "linkId": form_data.get("linkId", ""),
                    "date": form_data.get("date", ""),
                    "to": form_data.get("to", ""),
                    "is_test_mode": is_test_mode
                },
                classification_result=classification_result.__dict__,
                timestamp=datetime.now(timezone.utc),
                is_interruption=classification_result.is_interruption,
                previous_context=classification_result.previous_context
            )
            
            logger.info(f"🚀 [WEBHOOK] About to enqueue AI request for {phone_number}")
            await queue_processor.enqueue_ai_request(ai_request)
            
            return "SMS received successfully"
            
        elif classification_result.next_action == NextAction.INTERRUPTION:
            # Create user ID
            user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
            
            # Process language detection
            language_analysis = await language_service.process_sms_text(message_content)
            
            # Use default provider for complexity check (or pick based on config)
            provider_for_calc = "africas_talking" if "africas_talking" in ["claude-sonnet", "gemini-flash", "gpt-4o"] else "claude-sonnet"
            from app.services.credit_calculator import credit_calculator
            credit_calc = await credit_calculator.calculate_credits_needed(
                text=message_content,
                provider=provider_for_calc,
                language=language_analysis["detected_language"]
            )
            credits_needed = credit_calc["credits_needed"]
            
            # Check user credits
            user_credit_ok = await cost_tracker.can_user_afford_credits(user_id, credits_needed)
            if not user_credit_ok:
                # Calculate next reload time (next day at midnight UTC)
                now = datetime.now(timezone.utc)
                tomorrow = now + timedelta(days=1)
                next_reload = tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)
                reload_time_str = next_reload.strftime("%I:%M %p UTC")
                
                credit_limit_msg = f"Daily usage reached. Please try again at {reload_time_str} or purchase more credits."
                if classification_result.detected_language == "sw":
                    credit_limit_msg = f"Matumizi ya leo yamefikia kikomo. Jaribu tena saa {reload_time_str} au nunua mikopo zaidi."
                
                await SMSProcessor._send_free_sms(phone_number, credit_limit_msg, "africas_talking", is_test_mode)
                # Optionally broadcast to websocket (live feed)
                try:
                    message_dict = {
                        "phone_number": phone_number,
                        "message": credit_limit_msg,
                        "provider": "africas_talking",
                        "is_free": True,
                        "is_test_mode": is_test_mode,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "status": "sent",
                        "message_id": f"credit_limit_{datetime.now(timezone.utc).timestamp()}",
                        "metadata": {"live_feed": True, "credit_limit": True}
                    }
                    asyncio.create_task(websocket_manager.notify_new_message(message_dict))
                except Exception as e:
                    logger.warning(f"[LIVE FEED] Failed to broadcast credit limit SMS via WebSocket: {e}")
                return {
                    "success": False,
                    "phone_number": phone_number,
                    "message_type": "credit_limit_reached",
                    "response_sent": credit_limit_msg,
                    "classification": classification_result.__dict__,
                    "credits_needed": credits_needed
                }
            
            # Enqueue AI processing request (will cancel previous)
            ai_request = AIProcessingRequest(
                user_id=user_id,
                phone_number=phone_number,
                original_message=message_content,
                normalized_message=language_analysis["normalized_text"],
                detected_language=language_analysis["detected_language"],
                provider="africas_talking",
                provider_data={
                    "message_id": message_id,
                    "linkId": form_data.get("linkId", ""),
                    "date": form_data.get("date", ""),
                    "to": form_data.get("to", ""),
                    "is_test_mode": is_test_mode
                },
                classification_result=classification_result.__dict__,
                timestamp=datetime.now(timezone.utc),
                is_interruption=classification_result.is_interruption,
                previous_context=classification_result.previous_context
            )
            
            logger.info(f"🚀 [WEBHOOK] About to enqueue AI request for {phone_number}")
            await queue_processor.enqueue_ai_request(ai_request)
            
            return "SMS received successfully"
            
        elif classification_result.next_action == NextAction.MEMORY_QUERY:
            # Handle memory queries - retrieve previous conversation history
            logger.info(f"🔍 [MEMORY] Processing memory query for {phone_number}: {message_content}")
            
            # Send immediate "Searching..." response (FREE - system feedback)
            searching_msg = "Searching your conversation history..."
            if classification_result.detected_language == "sw":
                searching_msg = "Ninafanya tafiti katika historia ya mazungumzo yako..."
            
            await SMSProcessor._send_free_sms(phone_number, searching_msg, "africas_talking", is_test_mode)
            
            # Retrieve conversation history from memory
            try:
                # Initialize memory manager if needed
                if not memory_manager.initialized:
                    await memory_manager.initialize()
                
                # Get user's conversation history
                history = await memory_manager.episodic_memory.get_user_history(user_id, limit=5)
                
                if history:
                    # Format the history for the user
                    memory_response = await SMSProcessor._synthesize_memory_response(message_content, history, classification_result.detected_language)
                    
                    await SMSProcessor._send_free_sms(phone_number, memory_response, "africas_talking", is_test_mode)
                    
                    logger.info(f"✅ [MEMORY] Memory query processed for {phone_number}: {len(history)} items found")
                else:
                    # No history found
                    no_history_msg = "I don't have any previous conversation history to share with you yet."
                    if classification_result.detected_language == "sw":
                        no_history_msg = "Sina historia ya mazungumzo ya awali ya kushiriki na wewe bado."
                    
                    await SMSProcessor._send_free_sms(phone_number, no_history_msg, "africas_talking", is_test_mode)
                    
                    logger.info(f"ℹ️ [MEMORY] No history found for {phone_number}")
                
            except Exception as memory_error:
                logger.error(f"❌ [MEMORY] Error processing memory query for {phone_number}: {memory_error}")
                
                # Send error response
                memory_error_msg = "Sorry, I couldn't retrieve your conversation history. Please try again."
                if classification_result.detected_language == "sw":
                    memory_error_msg = "Samahani, sikuweza kupata historia ya mazungumzo yako. Tafadhali jaribu tena."
                
                await SMSProcessor._send_free_sms(phone_number, memory_error_msg, "africas_talking", is_test_mode)
            
            return "SMS received successfully"
            
        elif classification_result.next_action in [NextAction.PRIVACY_COMMAND, NextAction.CONSENT_COMMAND]:
            # Handle privacy/consent commands immediately (FREE - system feedback)
            consent_response = await sms_consent_service.handle_consent_request(
                None, phone_number, message_content, classification_result.detected_language
            )
            
            await SMSProcessor._send_free_sms(phone_number, consent_response[0], "africas_talking", is_test_mode)
            
            return "SMS received successfully"
            
        elif classification_result.next_action == NextAction.SPAM:
            # Handle spam - send minimal response (FREE - system feedback)
            spam_msg = "Message not processed."
            if classification_result.detected_language == "sw":
                spam_msg = "Ujumbe haujafanyiwa kazi."
            
            await SMSProcessor._send_free_sms(phone_number, spam_msg, "africas_talking", is_test_mode)
            
            return "SMS received successfully"
        
        # Return success response (required by Africa's Talking)
        return "SMS received successfully"
        
    except HTTPException:
        raise
    except Exception as e:
        log_error(e, {"operation": "africas_talking_webhook"})
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/sms/twilio", response_class=PlainTextResponse)
async def twilio_webhook(request: Request, background_tasks: BackgroundTasks):
    """Handle incoming SMS from Twilio."""
    try:
        # Get request body and headers
        body = await request.body()
        signature = request.headers.get("X-Twilio-Signature", "")
        
        # Check for test mode
        is_test_mode = (
            settings.application.debug or 
            request.headers.get("X-Admin-Test") == "true"
        )
        
        # Verify signature (skip in test mode or debug mode)
        if not is_test_mode:
            url = str(request.url)
            if not verify_twilio_signature(body, signature, url):
                raise HTTPException(status_code=401, detail="Invalid signature")
        
        # Parse form data
        form_data = await request.form()
        
        # Extract required fields
        phone_number = form_data.get("From", "")
        message_content = form_data.get("Body", "")
        message_sid = form_data.get("MessageSid", "")
        
        if not phone_number or not message_content:
            raise HTTPException(status_code=400, detail="Missing required fields")
        
        # Classify the message to determine next action
        logger.info(f"🔍 [CLASSIFICATION] Starting AI classification for message: '{message_content}' from {phone_number}")
        
        classification_result = await message_classifier.classify_message(
            message_content, phone_number
        )
        
        logger.info(f"✅ [CLASSIFICATION] Result: {classification_result.next_action}")
        logger.info(f"📊 [CLASSIFICATION] Confidence: {classification_result.confidence}")
        logger.info(f"📝 [CLASSIFICATION] Summary: {classification_result.summary}")
        logger.info(f"💬 [CLASSIFICATION] Message: {classification_result.message}")
        logger.info(f"🌍 [CLASSIFICATION] Language: {classification_result.detected_language}")
        logger.info(f"🔄 [CLASSIFICATION] Is Interruption: {classification_result.is_interruption}")
        
        # Log the incoming message (use test storage if in test mode)
        await SMSProcessor._log_message_to_database(
            phone_number, message_content, "twilio", 
            {
                "message_sid": message_sid,
                "account_sid": form_data.get("AccountSid", ""),
                "to": form_data.get("To", ""),
                "num_media": form_data.get("NumMedia", "0"),
                "sms_status": form_data.get("SmsStatus", ""),
                "is_test_mode": is_test_mode
            },
            classification_result
        )
        
        # Store incoming test message in test provider for admin dashboard
        if is_test_mode:
            test_provider = sms_gateway.get_test_provider()
            if test_provider:
                test_message = {
                    "phone_number": phone_number,
                    "message": message_content,
                    "timestamp": datetime.now(timezone.utc),
                    "provider": "twilio",
                    "message_id": f"test_in_{datetime.now(timezone.utc).timestamp()}",
                    "status": "received",
                    "metadata": {"is_incoming": True}
                }
                test_provider.sent_messages.append(test_message)
                
                # Keep only last 100 messages to prevent memory bloat
                if len(test_provider.sent_messages) > 100:
                    test_provider.sent_messages = test_provider.sent_messages[-100:]
                
                # Broadcast to WebSocket connections for real-time updates
                try:
                    asyncio.create_task(websocket_manager.notify_new_message(test_message))
                except Exception as e:
                    logger.warning(f"Failed to broadcast test message via WebSocket: {e}")
                
                logger.info(f"[TEST MODE] Incoming test message stored for admin dashboard: {phone_number}")
        
        # Handle different message types based on classification
        if classification_result.next_action == NextAction.PROCESS_AI:
            # Create user ID
            user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
            
            # Process language detection
            language_analysis = await language_service.process_sms_text(message_content)
            
            # Use default provider for complexity check (or pick based on config)
            provider_for_calc = "twilio" if "twilio" in ["claude-sonnet", "gemini-flash", "gpt-4o"] else "claude-sonnet"
            from app.services.credit_calculator import credit_calculator
            credit_calc = await credit_calculator.calculate_credits_needed(
                text=message_content,
                provider=provider_for_calc,
                language=language_analysis["detected_language"]
            )
            credits_needed = credit_calc["credits_needed"]
            
            # Check user credits
            user_credit_ok = await cost_tracker.can_user_afford_credits(user_id, credits_needed)
            if not user_credit_ok:
                # Calculate next reload time (next day at midnight UTC)
                now = datetime.now(timezone.utc)
                tomorrow = now + timedelta(days=1)
                next_reload = tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)
                reload_time_str = next_reload.strftime("%I:%M %p UTC")
                
                credit_limit_msg = f"Daily usage reached. Please try again at {reload_time_str} or purchase more credits."
                if classification_result.detected_language == "sw":
                    credit_limit_msg = f"Matumizi ya leo yamefikia kikomo. Jaribu tena saa {reload_time_str} au nunua mikopo zaidi."
                
                await SMSProcessor._send_free_sms(phone_number, credit_limit_msg, "twilio", is_test_mode)
                # Optionally broadcast to websocket (live feed)
                try:
                    message_dict = {
                        "phone_number": phone_number,
                        "message": credit_limit_msg,
                        "provider": "twilio",
                        "is_free": True,
                        "is_test_mode": is_test_mode,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "status": "sent",
                        "message_id": f"credit_limit_{datetime.now(timezone.utc).timestamp()}",
                        "metadata": {"live_feed": True, "credit_limit": True}
                    }
                    asyncio.create_task(websocket_manager.notify_new_message(message_dict))
                except Exception as e:
                    logger.warning(f"[LIVE FEED] Failed to broadcast credit limit SMS via WebSocket: {e}")
                return {
                    "success": False,
                    "phone_number": phone_number,
                    "message_type": "credit_limit_reached",
                    "response_sent": credit_limit_msg,
                    "classification": classification_result.__dict__,
                    "credits_needed": credits_needed
                }
            
            # Enqueue AI processing request
            ai_request = AIProcessingRequest(
                user_id=user_id,
                phone_number=phone_number,
                original_message=message_content,
                normalized_message=language_analysis["normalized_text"],
                detected_language=language_analysis["detected_language"],
                provider="twilio",
                provider_data={
                    "message_sid": message_sid,
                    "account_sid": form_data.get("AccountSid", ""),
                    "to": form_data.get("To", ""),
                    "num_media": form_data.get("NumMedia", "0"),
                    "sms_status": form_data.get("SmsStatus", ""),
                    "is_test_mode": is_test_mode
                },
                classification_result=classification_result.__dict__,
                timestamp=datetime.now(timezone.utc),
                is_interruption=classification_result.is_interruption,
                previous_context=classification_result.previous_context
            )
            
            await queue_processor.enqueue_ai_request(ai_request)
            
            return '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
            
        elif classification_result.next_action == NextAction.INTERRUPTION:
            # Create user ID
            user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
            
            # Process language detection
            language_analysis = await language_service.process_sms_text(message_content)
            
            # Use default provider for complexity check (or pick based on config)
            provider_for_calc = "twilio" if "twilio" in ["claude-sonnet", "gemini-flash", "gpt-4o"] else "claude-sonnet"
            from app.services.credit_calculator import credit_calculator
            credit_calc = await credit_calculator.calculate_credits_needed(
                text=message_content,
                provider=provider_for_calc,
                language=language_analysis["detected_language"]
            )
            credits_needed = credit_calc["credits_needed"]
            
            # Check user credits
            user_credit_ok = await cost_tracker.can_user_afford_credits(user_id, credits_needed)
            if not user_credit_ok:
                # Calculate next reload time (next day at midnight UTC)
                now = datetime.now(timezone.utc)
                tomorrow = now + timedelta(days=1)
                next_reload = tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)
                reload_time_str = next_reload.strftime("%I:%M %p UTC")
                
                credit_limit_msg = f"Daily usage reached. Please try again at {reload_time_str} or purchase more credits."
                if classification_result.detected_language == "sw":
                    credit_limit_msg = f"Matumizi ya leo yamefikia kikomo. Jaribu tena saa {reload_time_str} au nunua mikopo zaidi."
                
                await SMSProcessor._send_free_sms(phone_number, credit_limit_msg, "twilio", is_test_mode)
                # Optionally broadcast to websocket (live feed)
                try:
                    message_dict = {
                        "phone_number": phone_number,
                        "message": credit_limit_msg,
                        "provider": "twilio",
                        "is_free": True,
                        "is_test_mode": is_test_mode,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "status": "sent",
                        "message_id": f"credit_limit_{datetime.now(timezone.utc).timestamp()}",
                        "metadata": {"live_feed": True, "credit_limit": True}
                    }
                    asyncio.create_task(websocket_manager.notify_new_message(message_dict))
                except Exception as e:
                    logger.warning(f"[LIVE FEED] Failed to broadcast credit limit SMS via WebSocket: {e}")
                return {
                    "success": False,
                    "phone_number": phone_number,
                    "message_type": "credit_limit_reached",
                    "response_sent": credit_limit_msg,
                    "classification": classification_result.__dict__,
                    "credits_needed": credits_needed
                }
            
            # Enqueue AI processing request (will cancel previous)
            ai_request = AIProcessingRequest(
                user_id=user_id,
                phone_number=phone_number,
                original_message=message_content,
                normalized_message=language_analysis["normalized_text"],
                detected_language=language_analysis["detected_language"],
                provider="twilio",
                provider_data={
                    "message_sid": message_sid,
                    "account_sid": form_data.get("AccountSid", ""),
                    "to": form_data.get("To", ""),
                    "num_media": form_data.get("NumMedia", "0"),
                    "sms_status": form_data.get("SmsStatus", ""),
                    "is_test_mode": is_test_mode
                },
                classification_result=classification_result.__dict__,
                timestamp=datetime.now(timezone.utc),
                is_interruption=classification_result.is_interruption,
                previous_context=classification_result.previous_context
            )
            
            await queue_processor.enqueue_ai_request(ai_request)
            
            return '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
            
        elif classification_result.next_action == NextAction.MEMORY_QUERY:
            # Handle memory queries - retrieve previous conversation history
            logger.info(f"🔍 [MEMORY] Processing memory query for {phone_number}: {message_content}")
            
            # Send immediate "Searching..." response (FREE - system feedback)
            searching_msg = "Searching your conversation history..."
            if classification_result.detected_language == "sw":
                searching_msg = "Ninafanya tafiti katika historia ya mazungumzo yako..."
            
            await SMSProcessor._send_free_sms(phone_number, searching_msg, "twilio", is_test_mode)
            
            # Retrieve conversation history from memory
            try:
                # Initialize memory manager if needed
                if not memory_manager.initialized:
                    await memory_manager.initialize()
                
                # Get user's conversation history
                history = await memory_manager.episodic_memory.get_user_history(user_id, limit=5)
                
                if history:
                    # Format the history for the user
                    memory_response = await SMSProcessor._synthesize_memory_response(message_content, history, classification_result.detected_language)
                    
                    await SMSProcessor._send_free_sms(phone_number, memory_response, "twilio", is_test_mode)
                    
                    logger.info(f"✅ [MEMORY] Memory query processed for {phone_number}: {len(history)} items found")
                else:
                    # No history found
                    no_history_msg = "I don't have any previous conversation history to share with you yet."
                    if classification_result.detected_language == "sw":
                        no_history_msg = "Sina historia ya mazungumzo ya awali ya kushiriki na wewe bado."
                    
                    await SMSProcessor._send_free_sms(phone_number, no_history_msg, "twilio", is_test_mode)
                    
                    logger.info(f"ℹ️ [MEMORY] No history found for {phone_number}")
                
            except Exception as memory_error:
                logger.error(f"❌ [MEMORY] Error processing memory query for {phone_number}: {memory_error}")
                
                # Send error response
                memory_error_msg = "Sorry, I couldn't retrieve your conversation history. Please try again."
                if classification_result.detected_language == "sw":
                    memory_error_msg = "Samahani, sikuweza kupata historia ya mazungumzo yako. Tafadhali jaribu tena."
                
                await SMSProcessor._send_free_sms(phone_number, memory_error_msg, "twilio", is_test_mode)
            
            return '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
            
        elif classification_result.next_action in [NextAction.PRIVACY_COMMAND, NextAction.CONSENT_COMMAND]:
            # Handle privacy/consent commands immediately (FREE - system feedback)
            consent_response = await sms_consent_service.handle_consent_request(
                None, phone_number, message_content, classification_result.detected_language
            )
            
            await SMSProcessor._send_free_sms(phone_number, consent_response[0], "twilio", is_test_mode)
            
            return '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
            
        elif classification_result.next_action == NextAction.SPAM:
            # Handle spam - send minimal response (FREE - system feedback)
            spam_msg = "Message not processed."
            if classification_result.detected_language == "sw":
                spam_msg = "Ujumbe haujafanyiwa kazi."
            
            await SMSProcessor._send_free_sms(phone_number, spam_msg, "twilio", is_test_mode)
            
            return '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
        
        # Return TwiML response
        return '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
        
    except HTTPException:
        raise
    except Exception as e:
        log_error(e, {"operation": "twilio_webhook"})
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/sms/delivery/at")
async def africas_talking_delivery_report(request: Request):
    """Handle delivery reports from Africa's Talking."""
    try:
        form_data = await request.form()
        message_id = form_data.get("id", "")
        phone_number = form_data.get("phoneNumber", "")
        status = form_data.get("status", "")
        error_code = form_data.get("errorCode", "")
        error_message = form_data.get("errorMessage", "")
        
        logger.info(f"Delivery report: {message_id} to {phone_number} - {status}")

        # Update message status in MongoDB with enhanced fields
        mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
        db = mongo_client.sms_ai_service
        messages = db.sms_messages
        
        # Get current message to update status history
        current_message = await messages.find_one({"provider_message_id": message_id})
        if not current_message:
            logger.warning(f"Message not found for delivery report: {message_id}")
            return {"success": True, "message": "Message not found"}
        
        # Prepare status update
        timestamp = datetime.now(timezone.utc)
        status_update = {
            "status": status.lower(),
            "delivery_status_code": status,
            "updated_at": timestamp,
            "provider_metadata.delivery_report": dict(form_data)
        }
        
        # Add specific fields based on status
        if status.lower() == "delivered":
            status_update["delivered_at"] = timestamp
        elif status.lower() == "failed":
            status_update["delivery_error_code"] = error_code
            status_update["delivery_error_message"] = error_message
            status_update["failed_at"] = timestamp
        elif status.lower() == "sent":
            status_update["sent_at"] = timestamp
        
        # Add to status history
        status_history_entry = {
            "status": status.lower(),
            "timestamp": timestamp,
            "metadata": {
                "provider": "africas_talking",
                "error_code": error_code,
                "error_message": error_message,
                "raw_data": dict(form_data)
            }
        }
        
        # Update the message
        await messages.update_one(
            {"provider_message_id": message_id}, 
            {
                "$set": status_update,
                "$push": {"status_history": status_history_entry}
            }
        )

        return {"success": True, "message": "Delivery report processed"}
    except Exception as e:
        log_error(e, {"operation": "at_delivery_report"})
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/sms/delivery/twilio")
async def twilio_delivery_report(request: Request):
    """Handle delivery reports from Twilio."""
    try:
        form_data = await request.form()
        message_sid = form_data.get("MessageSid", "")
        message_status = form_data.get("MessageStatus", "")
        to = form_data.get("To", "")
        error_code = form_data.get("ErrorCode", "")
        error_message = form_data.get("ErrorMessage", "")
        
        logger.info(f"Delivery report: {message_sid} to {to} - {message_status}")

        # Update message status in MongoDB with enhanced fields
        mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
        db = mongo_client.sms_ai_service
        messages = db.sms_messages
        
        # Get current message to update status history
        current_message = await messages.find_one({"provider_message_id": message_sid})
        if not current_message:
            logger.warning(f"Message not found for delivery report: {message_sid}")
            return {"success": True, "message": "Message not found"}
        
        # Prepare status update
        timestamp = datetime.now(timezone.utc)
        status_update = {
            "status": message_status.lower(),
            "delivery_status_code": message_status,
            "updated_at": timestamp,
            "provider_metadata.delivery_report": dict(form_data)
        }
        
        # Add specific fields based on status
        if message_status.lower() == "delivered":
            status_update["delivered_at"] = timestamp
        elif message_status.lower() == "failed":
            status_update["delivery_error_code"] = error_code
            status_update["delivery_error_message"] = error_message
            status_update["failed_at"] = timestamp
        elif message_status.lower() == "sent":
            status_update["sent_at"] = timestamp
        
        # Add to status history
        status_history_entry = {
            "status": message_status.lower(),
            "timestamp": timestamp,
            "metadata": {
                "provider": "twilio",
                "error_code": error_code,
                "error_message": error_message,
                "raw_data": dict(form_data)
            }
        }
        
        # Update the message
        await messages.update_one(
            {"provider_message_id": message_sid}, 
            {
                "$set": status_update,
                "$push": {"status_history": status_history_entry}
            }
        )

        return {"success": True, "message": "Delivery report processed"}
    except Exception as e:
        log_error(e, {"operation": "twilio_delivery_report"})
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/payment/africastalking")
async def africas_talking_payment_webhook(request: Request):
    """Handle payment confirmation webhook from Africa's Talking."""
    try:
        # Get request body and headers
        body = await request.body()
        signature = request.headers.get("X-Africas-Talking-Signature", "")
        
        # Check for test mode
        is_test_mode = (
            settings.application.debug or 
            request.headers.get("X-Admin-Test") == "true"
        )
        
        # Verify signature (skip in test mode or debug mode)
        if not is_test_mode:
            if not verify_africas_talking_signature(body, signature):
                raise HTTPException(status_code=401, detail="Invalid signature")
        
        # Parse form data
        form_data = await request.form()
        
        # Extract payment information
        checkout_request_id = form_data.get("CheckoutRequestID", "")
        result_code = form_data.get("ResultCode", "")
        result_desc = form_data.get("ResultDesc", "")
        amount = form_data.get("Amount", "")
        mpesa_receipt_number = form_data.get("MpesaReceiptNumber", "")
        transaction_date = form_data.get("TransactionDate", "")
        phone_number = form_data.get("PhoneNumber", "")
        metadata = form_data.get("Metadata", "")
        
        logger.info(f"💰 [PAYMENT] Webhook received: {checkout_request_id}, Result: {result_code}")
        
        if result_code == "0":  # Success
            # Process successful payment
            payment_result = await payment_request_handler.process_payment_success(
                phone_number=phone_number,
                transaction_id=checkout_request_id,
                mpesa_receipt=mpesa_receipt_number
            )
            
            if payment_result["success"]:
                # Send success message to user
                success_msg = f"Payment successful! {payment_result['credits_added']} credits added to your account."
                if metadata and "sw" in metadata.lower():
                    success_msg = f"Malipo yafanikiwa! Mikopo {payment_result['credits_added']} imeongezwa kwenye akaunti yako."
                
                await SMSProcessor._send_free_sms(phone_number, success_msg, "africas_talking", is_test_mode)
                
                # Process the original message that triggered the payment
                if payment_result.get("original_message"):
                    # Re-process the original message now that user has credits
                    await SMSProcessor.process_sms_message(
                        phone_number=phone_number,
                        message_content=payment_result["original_message"],
                        provider="africas_talking",
                        provider_data={"is_payment_followup": True}
                    )
                
                logger.info(f"✅ [PAYMENT] Payment processed successfully: {checkout_request_id}")
                return {"success": True, "message": "Payment processed successfully"}
            else:
                logger.error(f"❌ [PAYMENT] Failed to process payment: {payment_result['error']}")
                return {"success": False, "error": payment_result["error"]}
        else:
            # Payment failed
            logger.warning(f"❌ [PAYMENT] Payment failed: {result_desc}")
            
            # Send failure message to user
            failure_msg = f"Payment failed: {result_desc}. Please try again."
            if metadata and "sw" in metadata.lower():
                failure_msg = f"Malipo yashindwa: {result_desc}. Tafadhali jaribu tena."
            
            await SMSProcessor._send_free_sms(phone_number, failure_msg, "africas_talking", is_test_mode)
            
            return {"success": False, "error": result_desc}
            
    except HTTPException:
        raise
    except Exception as e:
        log_error(e, {"operation": "africas_talking_payment_webhook"})
        raise HTTPException(status_code=500, detail="Internal server error")