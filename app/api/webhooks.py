"""
SMS webhook endpoints for Africa's Talking and Twilio.
Handles incoming SMS messages and routes them through the AI system.
"""

import asyncio
import hashlib
import hmac
import json
from datetime import datetime, timezone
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
from .dependencies import get_current_user

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


class SMSProcessor:
    """Process incoming SMS messages through the AI pipeline."""
    
    @staticmethod
    async def process_sms_message(phone_number: str, message_content: str, 
                                provider: str, provider_data: Dict[str, Any] = None) -> Dict[str, Any]:
        """Process incoming SMS message through the full AI pipeline."""
        try:
            # Log incoming SMS
            log_sms_received(phone_number, message_content, provider)
            
            # Initialize services if needed
            if not language_service.initialized:
                await language_service.initialize()
            if not memory_manager.initialized:
                await memory_manager.initialize()
            if not analytics_service.initialized:
                await analytics_service.initialize()
            if not cost_tracker.initialized:
                await cost_tracker.initialize()
            
            # Create or get user ID
            user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
            
            # Check for consent/privacy commands first
            consent_response = await sms_consent_service.handle_consent_request(
                user_id, phone_number, message_content, "en"  # Language will be detected later
            )
            
            if consent_response[1]:  # If it's a consent command
                # Send consent response directly
                await sms_gateway.send_sms(phone_number, consent_response[0])
                
                # Track consent interaction (minimal analytics)
                await cost_tracker.record_sms_cost(user_id, provider, 1, 0.008, phone_number)
                
                return {
                    "success": True,
                    "phone_number": phone_number,
                    "message_type": "consent_command",
                    "response_sent": consent_response[0]
                }
            
            # Process language and extract context
            language_analysis = await language_service.process_sms_text(message_content)
            
            # Build memory context
            context = await memory_manager.build_context(
                user_id=user_id,
                phone_number=phone_number,
                current_query=language_analysis["normalized_text"],
                detected_language=language_analysis["detected_language"],
                user_data={
                    "location": language_analysis["locations_mentioned"][0] if language_analysis["locations_mentioned"] else None,
                    "preferences": {"language": language_analysis["detected_language"]}
                }
            )
            
            # Get knowledge context for agricultural/local queries
            knowledge_context = await memory_manager.get_knowledge_context(
                language_analysis["normalized_text"],
                context.location
            )
            
            # Enhanced context for AI
            ai_context = {
                "language": language_analysis["detected_language"],
                "location": context.location,
                "occupation": context.occupation,
                "query_type": language_analysis["query_type"],
                "previous_queries": context.previous_queries,
                "knowledge_context": knowledge_context,
                "conversation_history": context.conversation_history[-3:] if context.conversation_history else []
            }
            
            # Estimate AI cost before processing
            estimated_tokens = len(language_analysis["normalized_text"].split()) * 2  # Rough estimate
            estimated_ai_cost = await cost_tracker.estimate_ai_cost("gemini-flash", estimated_tokens)
            
            # Check if user can afford this query
            if not await cost_tracker.can_user_afford_query(user_id, estimated_ai_cost):
                # Send cost limit message
                cost_limit_msg = "Daily cost limit reached. Please try again tomorrow."
                if language_analysis["detected_language"] == "sw":
                    cost_limit_msg = "Kikomo cha gharama ya leo kimefikia. Jaribu tena kesho."
                
                await sms_gateway.send_sms(phone_number, cost_limit_msg)
                await cost_tracker.record_sms_cost(user_id, provider, 1, 0.008, phone_number)
                
                return {
                    "success": True,
                    "phone_number": phone_number,
                    "message_type": "cost_limit",
                    "response_sent": cost_limit_msg
                }
            
            # Process through AI router with fallback
            ai_response = await ai_router.process_with_fallback(
                query=language_analysis["normalized_text"],
                user_id=user_id,
                detected_language=language_analysis["detected_language"],
                context=ai_context
            )
            
            if not ai_response.success:
                # Fallback response
                fallback_msg = "Sorry, I'm experiencing technical difficulties. Please try again later."
                if language_analysis["detected_language"] == "sw":
                    fallback_msg = "Samahani, nina shida za kiufundi. Tafadhali jaribu tena baadaye."
                
                ai_response.content = fallback_msg
                ai_response.success = True  # Mark as success for SMS sending
            
            # Format response for SMS (160 character limit)
            formatted_response = SMSProcessor.format_for_sms(
                ai_response.content, 
                language_analysis["detected_language"]
            )
            
            # Send SMS response
            sms_result = await sms_gateway.send_sms(phone_number, formatted_response)
            
            # Track costs
            await cost_tracker.record_ai_cost(
                user_id, ai_response.provider, 
                estimated_tokens, ai_response.cost, 
                language_analysis["query_type"]
            )
            
            await cost_tracker.record_sms_cost(
                user_id, provider, 1, 0.008, phone_number
            )
            
            # Track analytics (if consent given)
            analytics_context = AnalyticsContext(
                user_id=user_id,
                phone_number=phone_number,
                session_id=context.session_id,
                query=language_analysis["normalized_text"],
                response=formatted_response,
                ai_provider=ai_response.provider,
                cost=ai_response.cost,
                latency_ms=ai_response.latency_ms,
                success=sms_result.success,
                detected_language=language_analysis["detected_language"],
                query_intent=language_analysis["query_type"],
                location=context.location
            )
            
            await analytics_service.track_user_activity(analytics_context)
            
            # Store interaction in memory
            if ai_response.success:
                await memory_manager.store_interaction(
                    context=context,
                    ai_response=formatted_response,
                    ai_provider=ai_response.provider,
                    cost=ai_response.cost,
                    success=sms_result.success,
                    latency_ms=ai_response.latency_ms
                )
            
            return {
                "success": True,
                "phone_number": phone_number,
                "original_message": message_content,
                "processed_message": language_analysis["normalized_text"],
                "detected_language": language_analysis["detected_language"],
                "ai_provider": ai_response.provider,
                "response_sent": formatted_response,
                "sms_sent": sms_result.success,
                "cost": ai_response.cost,
                "latency_ms": ai_response.latency_ms,
                "analytics_tracked": True
            }
            
        except Exception as e:
            log_error(e, {
                "operation": "process_sms_message",
                "phone": phone_number,
                "provider": provider
            })
            
            # Send error response
            error_msg = "Sorry, something went wrong. Please try again."
            try:
                await sms_gateway.send_sms(phone_number, error_msg)
                await cost_tracker.record_sms_cost(user_id, provider, 1, 0.008, phone_number)
            except:
                pass  # Don't fail if error SMS fails
            
            return {
                "success": False,
                "error": str(e),
                "phone_number": phone_number,
                "original_message": message_content
            }
    
    @staticmethod
    def format_for_sms(content: str, language: str = "en") -> str:
        """Format AI response for SMS constraints."""
        # SMS limit (allow for some provider overhead)
        max_length = 155
        
        if len(content) <= max_length:
            return content
        
        # Truncate intelligently at sentence or word boundaries
        if '. ' in content:
            sentences = content.split('. ')
            result = sentences[0]
            for sentence in sentences[1:]:
                if len(result + '. ' + sentence) <= max_length:
                    result += '. ' + sentence
                else:
                    break
            
            # Add period if not present
            if not result.endswith('.'):
                result += '.'
            
            # Add continuation indicator
            if len(result) < len(content):
                if language == "sw":
                    result = result.rstrip('.') + "... (Tuma 'MORE' kwa maelezo zaidi)"
                else:
                    result = result.rstrip('.') + "... (Text 'MORE' for details)"
                
                # Check if it still fits
                if len(result) > max_length:
                    result = content[:max_length-3] + "..."
            
            return result
        else:
            # No sentences, truncate at word boundary
            words = content.split()
            result = ""
            
            for word in words:
                if len(result + " " + word) <= max_length - 3:  # Leave room for "..."
                    result += (" " + word) if result else word
                else:
                    break
            
            if len(result) < len(content):
                result += "..."
            
            return result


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
        
        # Verify signature (optional for development)
        if not settings.application.debug:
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
        
        # Process SMS in background
        background_tasks.add_task(
            SMSProcessor.process_sms_message,
            phone_number=phone_number,
            message_content=message_content,
            provider="africas_talking",
            provider_data={
                "message_id": message_id,
                "linkId": form_data.get("linkId", ""),
                "date": form_data.get("date", ""),
                "to": form_data.get("to", "")
            }
        )
        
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
        
        # Verify signature (optional for development)
        if not settings.application.debug:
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
        
        # Process SMS in background
        background_tasks.add_task(
            SMSProcessor.process_sms_message,
            phone_number=phone_number,
            message_content=message_content,
            provider="twilio",
            provider_data={
                "message_sid": message_sid,
                "account_sid": form_data.get("AccountSid", ""),
                "to": form_data.get("To", ""),
                "num_media": form_data.get("NumMedia", "0"),
                "sms_status": form_data.get("SmsStatus", "")
            }
        )
        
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


@router.get("/sms/test")
async def test_sms_processing(
    phone: str = "+254712345678",
    message: str = "Hello, what is the price of maize in Nairobi?",
    provider: str = "africas_talking"
):
    """Test SMS processing pipeline (development only)."""
    if not settings.application.debug:
        raise HTTPException(status_code=404, detail="Not found")
    
    try:
        result = await SMSProcessor.process_sms_message(
            phone_number=phone,
            message_content=message,
            provider=provider
        )
        
        return APIResponse(
            success=True,
            message="SMS processing test completed",
            data=result
        )
        
    except Exception as e:
        log_error(e, {"operation": "test_sms_processing"})
        return APIResponse(
            success=False,
            message="SMS processing test failed",
            error=str(e)
        )