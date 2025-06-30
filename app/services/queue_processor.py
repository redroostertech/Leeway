"""
RabbitMQ Queue Processor for SMS-Based AI Chat Service.
Handles background processing of AI requests and SMS responses.
"""

import json
import asyncio
import aio_pika
from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
import logging

from ..core.config import settings
from ..core.logging import logger, log_error
from ..services.ai_router import ai_router
from ..services.sms_gateway import sms_gateway
from ..services.language_service import language_service
from ..services.memory_manager import memory_manager
from ..services.analytics_service import analytics_service, AnalyticsContext
from ..services.cost_tracker import cost_tracker, CostType
from ..services.consent_service import sms_consent_service
from ..services.message_classifier import message_classifier, NextAction
from ..models.base import SMSMessage, AIQuery, AIMetaData, AIProcessingRequest
from ..services.auth_service import auth_service
from ..services.credit_calculator import credit_calculator
from ..services.memory_manager import MemoryContext
from app.services.fact_checker_agent import fact_checker, FactCheckResult
from app.services.regional_detector import regional_detector
from app.services.provider_health import provider_health_monitor

logger = logging.getLogger(__name__)

class QueueProcessor:
    """RabbitMQ queue processor for background AI processing."""
    
    def __init__(self):
        self.connection = None
        self.channel = None
        self.ai_processing_queue = None
        self.sms_outgoing_queue = None
        self.is_running = False
        self.active_requests = {}  # Track active requests by phone number
        self._cleanup_task = None
    
    async def initialize(self):
        """Initialize RabbitMQ connection and queues."""
        try:
            # Connect to RabbitMQ
            self.connection = await aio_pika.connect_robust(
                settings.database.rabbitmq_url
            )
            self.channel = await self.connection.channel()
            
            # Declare queues
            self.ai_processing_queue = await self.channel.declare_queue(
                "ai.processing",
                durable=True
            )
            
            self.sms_outgoing_queue = await self.channel.declare_queue(
                "sms.outgoing",
                durable=True
            )
            
            logger.info("Queue processor initialized")
            
        except Exception as e:
            log_error(e, {"operation": "queue_processor_initialize"})
            raise
    
    async def start_processing(self):
        """Start processing messages from queues."""
        if self.is_running:
            return
        
        self.is_running = True
        logger.info("Starting queue processor...")
        
        try:
            # Start AI processing consumer
            await self.ai_processing_queue.consume(self._process_ai_request)
            
            # Start SMS outgoing consumer
            await self.sms_outgoing_queue.consume(self._process_sms_outgoing)
            
            logger.info("Queue processor started successfully")
            
        except Exception as e:
            log_error(e, {"operation": "start_queue_processing"})
            self.is_running = False
            raise
    
    async def stop_processing(self):
        """Stop processing messages."""
        self.is_running = False
        
        # Cancel any pending cleanup task
        if self._cleanup_task and not self._cleanup_task.done():
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
        
        # Close connection properly
        if self.connection and not self.connection.is_closed:
            try:
                await self.connection.close()
            except Exception as e:
                logger.warning(f"Error closing RabbitMQ connection: {e}")
        
        logger.info("Queue processor stopped")
    
    def __del__(self):
        """Cleanup when object is destroyed."""
        if hasattr(self, 'connection') and self.connection and not self.connection.is_closed:
            # Schedule cleanup in the event loop if it exists
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(self._async_cleanup())
            except RuntimeError:
                # No event loop, connection will be cleaned up by garbage collector
                pass
    
    async def _async_cleanup(self):
        """Async cleanup method."""
        if self.connection and not self.connection.is_closed:
            try:
                await self.connection.close()
            except Exception:
                pass
    
    async def _process_ai_request(self, message: aio_pika.IncomingMessage):
        """Process AI processing request from queue."""
        async with message.process():
            body = None
            try:
                # Parse message body with better error handling
                try:
                    body = json.loads(message.body.decode())
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse JSON message: {e}")
                    return
                except UnicodeDecodeError as e:
                    logger.error(f"Failed to decode message body: {e}")
                    return
                
                # Validate required fields
                required_fields = [
                    "user_id", "phone_number", "original_message", 
                    "normalized_message", "detected_language", "provider",
                    "provider_data", "classification_result", "timestamp"
                ]
                
                missing_fields = [field for field in required_fields if field not in body]
                if missing_fields:
                    logger.error(f"Missing required fields in message: {missing_fields}")
                    return
                
                # Convert timestamp string back to datetime
                if isinstance(body.get("timestamp"), str):
                    try:
                        body["timestamp"] = datetime.fromisoformat(body["timestamp"])
                    except ValueError:
                        logger.error(f"Invalid timestamp format: {body.get('timestamp')}")
                        return
                
                request = AIProcessingRequest(**body)
                
                logger.info(f"Processing AI request for {request.phone_number}")
                
                # Update test task status if in test mode
                task_id = body.get("task_id")
                if task_id and request.provider_data.get("is_test_mode", False):
                    from ..services.admin_service import test_task_service
                    await test_task_service.update_task_processing(task_id)
                
                # Check for interruption and cancel previous request if needed
                if request.is_interruption:
                    await self._handle_interruption(request)
                
                # Initialize services if needed
                if not language_service.initialized:
                    await language_service.initialize()
                if not memory_manager.initialized:
                    await memory_manager.initialize()
                if not analytics_service.initialized:
                    await analytics_service.initialize()
                if not cost_tracker.initialized:
                    await cost_tracker.initialize()
                
                # Track active request
                self.active_requests[request.phone_number] = {
                    "request_id": id(request),
                    "start_time": datetime.now(timezone.utc),
                    "message": request.original_message
                }
                
                # Start timeout task for "working on it" message
                timeout_task = asyncio.create_task(
                    self._send_working_message_if_needed(request, 3.0)  # 3.0 seconds timeout
                )
                
                # Estimate credits needed for the query with regional pricing
                credit_calc = await credit_calculator.calculate_regional_credits(
                    text=request.normalized_message,
                    phone_number=request.phone_number,
                    provider=request.provider,
                    language=request.detected_language
                )
                credits_needed = credit_calc["credits_needed"]
                final_cost = credit_calc.get("final_cost_usd", 0.0)
                region = credit_calc.get("region", "global")
                
                logger.info(f"🌍 [QUEUE] Regional credit calculation: {credits_needed} credits, "
                           f"region: {region}, cost: ${final_cost:.4f}")
                
                # Check if user can afford the query
                if not await cost_tracker.can_user_afford_credits(request.user_id, credits_needed):
                    # Cancel timeout task
                    timeout_task.cancel()
                    
                    # Calculate next reload time (next day at midnight UTC)
                    now = datetime.now(timezone.utc)
                    tomorrow = now + timedelta(days=1)
                    next_reload = tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)
                    reload_time_str = next_reload.strftime("%I:%M %p UTC")
                    
                    cost_limit_msg = f"Daily usage reached. Please try again at {reload_time_str} or purchase more credits."
                    await self._send_free_sms_response(request.phone_number, cost_limit_msg, request.provider, request.provider_data.get("is_test_mode", False))
                    # Update test task with error if in test mode
                    if task_id and request.provider_data.get("is_test_mode", False):
                        from ..services.admin_service import test_task_service
                        await test_task_service.update_task_error(task_id, "Daily usage reached")
                    self._clear_active_request(request.phone_number)
                    return
                
                # Process through AI router with regional optimization
                ai_context = self._build_ai_context(request)
                
                # Use regional AI routing
                ai_response = await ai_router.process_with_regional_optimization(
                    query=request.normalized_message,
                    user_id=request.user_id,
                    phone_number=request.phone_number,
                    context=ai_context
                )
                
                # Record query result for health monitoring
                query_type = request.classification_result.get("query_type", "general")
                await provider_health_monitor.record_query_result(
                    provider=ai_response.provider,
                    region=region,
                    success=not bool(ai_response.error),
                    cost=ai_response.cost or 0.0,
                    latency=ai_response.latency_ms or 0.0,
                    query_type=query_type
                )
                
                # Cancel timeout task since processing is complete
                timeout_task.cancel()
                
                if ai_response.error:
                    # Improved error handling with user-friendly messages
                    error_msg = self._get_user_friendly_error_message(ai_response.error, request.detected_language)
                    
                    ai_response.content = error_msg
                    ai_response.error = None  # Clear the error
                
                # FACT CHECKING: Verify AI response for factual accuracy
                # DISABLED: Commented out to skip fact checking while keeping code intact
                # logger.info(f"🔍 [FACT_CHECKER] Starting fact check for user {request.user_id}")
                # fact_check_result = await fact_checker.check_response(
                #     original_response=ai_response.content,
                #     user_query=request.original_message,
                #     user_id=request.user_id
                # )
                # 
                # # Use corrected response if issues were found
                # if not fact_check_result.is_accurate and fact_check_result.corrected_response:
                #     logger.info(f"🔍 [FACT_CHECKER] Using corrected response for user {request.user_id}")
                #     logger.info(f"🔍 [FACT_CHECKER] Issues found: {fact_check_result.issues_found}")
                #     ai_response.content = fact_check_result.corrected_response
                #     ai_response.fact_check_info = {
                #         "original_response": ai_response.content,
                #         "corrected_response": fact_check_result.corrected_response,
                #         "issues_found": fact_check_result.issues_found,
                #         "verification_notes": fact_check_result.verification_notes
                #     }
                # elif fact_check_result.is_accurate:
                #     logger.info(f"✅ [FACT_CHECKER] Response verified as accurate for user {request.user_id}")
                #     ai_response.fact_check_info = None
                # else:
                #     logger.warning(f"⚠️ [FACT_CHECKER] Fact checking failed, using original response for user {request.user_id}")
                #     ai_response.fact_check_info = None
                
                # Set fact check info to None since fact checking is disabled
                ai_response.fact_check_info = None
                
                # Format response for SMS
                formatted_response = self._format_for_sms(
                    ai_response.content, 
                    request.detected_language
                )
                
                logger.info(f"📱 [QUEUE] AI Response: '{ai_response.content}'")
                logger.info(f"📱 [QUEUE] Formatted for SMS: '{formatted_response}'")
                logger.info(f"📱 [QUEUE] Sending SMS to {request.phone_number} via {request.provider}")
                
                # Send SMS response (FREE - system feedback)
                await self._send_free_sms_response(
                    request.phone_number, 
                    formatted_response, 
                    request.provider,
                    request.provider_data.get("is_test_mode", False)
                )
                
                # Track credits (decrement user credits for this query)
                await cost_tracker.track_credits(
                    request.user_id,
                    credits_needed,
                    CostType.AI_QUERY,
                    {
                        "provider": ai_response.provider,
                        "phone_number": request.phone_number,
                        "original_message": request.original_message,
                        "response_length": len(formatted_response),
                        "is_interruption": request.is_interruption
                    }
                )
                # Track costs and analytics (only for AI processing, not SMS)
                await cost_tracker.track_cost(
                    request.user_id,
                    CostType.AI_QUERY,
                    ai_response.cost or 0.0,
                    {
                        "provider": ai_response.provider,
                        "phone_number": request.phone_number,
                        "original_message": request.original_message,
                        "response_length": len(formatted_response),
                        "is_interruption": request.is_interruption
                    }
                )
                
                # Track analytics
                await self._track_analytics(request, ai_response, formatted_response)
                
                # Store interaction in memory
                memory_context = MemoryContext(
                    user_id=request.user_id,
                    phone_number=request.phone_number,
                    session_id=f"session_{request.user_id}_{datetime.now().strftime('%Y%m%d')}",
                    current_query=request.original_message,
                    detected_language=request.detected_language
                )
                
                await memory_manager.store_interaction(
                    memory_context,
                    formatted_response,
                    ai_response.provider,
                    ai_response.cost or 0.0,
                    ai_response.success,
                    ai_response.latency_ms or 0.0
                )
                
                # Store AI query with structured response and metadata
                await self._store_ai_query_with_metadata(
                    request, ai_response, formatted_response, task_id
                )
                
                # Update test task with completion if in test mode
                if task_id and request.provider_data.get("is_test_mode", False):
                    processing_duration = (datetime.now(timezone.utc) - request.timestamp).total_seconds()
                    await test_task_service.update_task_completed(
                        task_id,
                        formatted_response,
                        ai_response.provider,
                        ai_response.cost or 0.0,
                        processing_duration
                    )
                
                # Clear conversation context
                message_classifier.clear_conversation_context(request.phone_number)
                self._clear_active_request(request.phone_number)
                
                logger.info(f"AI processing completed for {request.phone_number}")
                
            except Exception as e:
                log_error(e, {
                    "operation": "process_ai_request",
                    "phone_number": body.get("phone_number") if body else "unknown"
                })
                
                # Update test task with error if in test mode
                task_id = body.get("task_id") if body else None
                if task_id and body and body.get("provider_data", {}).get("is_test_mode", False):
                    from ..services.admin_service import test_task_service
                    await test_task_service.update_task_error(task_id, str(e))
                
                # Send improved error response (FREE - system feedback)
                phone = body.get("phone_number") if body else None
                language = body.get("detected_language", "en") if body else "en"
                
                if phone:
                    error_msg = self._get_user_friendly_error_message(str(e), language)
                    try:
                        await self._send_free_sms_response(phone, error_msg, body.get("provider", "unknown"), body.get("provider_data", {}).get("is_test_mode", False))
                        logger.info(f"📱 [ERROR] Sent error message to {phone}: {error_msg}")
                    except Exception as sms_error:
                        logger.error(f"❌ [ERROR] Failed to send error SMS to {phone}: {sms_error}")
                        # Don't fail if error SMS fails
    
    async def _handle_interruption(self, request: AIProcessingRequest):
        """Handle message interruption by canceling previous request."""
        if request.phone_number in self.active_requests:
            logger.info(f"Canceling previous request for {request.phone_number} due to interruption")
            
            # Send interruption notification (FREE - system feedback)
            interruption_msg = "Processing your new message..."
            if request.detected_language == "sw":
                interruption_msg = "Ninafanya kazi na ujumbe wako mpya..."
            
            await self._send_free_sms_response(request.phone_number, interruption_msg, request.provider, request.provider_data.get("is_test_mode", False))
            
            # Clear previous request
            self._clear_active_request(request.phone_number)
    
    def _build_ai_context(self, request: AIProcessingRequest) -> Dict[str, Any]:
        """Build AI context including previous conversation if interruption."""
        context = {
            "phone_number": request.phone_number,
            "provider": request.provider,
            "original_message": request.original_message,
            "is_interruption": request.is_interruption
        }
        
        # Add previous context if this is an interruption
        if request.is_interruption and request.previous_context:
            context["previous_message"] = request.previous_context.get("last_message")
            context["conversation_start"] = request.previous_context.get("conversation_start")
            context["interruption_context"] = request.previous_context
        
        # Add user context from context gathering
        if request.user_context:
            context["user_context"] = request.user_context
            logger.info(f"🔄 [CONTEXT] Added user context to AI request: {request.user_context}")
        
        return context
    
    def _clear_active_request(self, phone_number: str):
        """Clear active request tracking."""
        if phone_number in self.active_requests:
            del self.active_requests[phone_number]
    
    async def _process_sms_outgoing(self, message: aio_pika.IncomingMessage):
        """Process outgoing SMS from queue."""
        async with message.process():
            try:
                body = json.loads(message.body.decode())
                
                phone_number = body["phone_number"]
                message_content = body["message"]
                provider = body.get("provider", "africas_talking")
                is_free = body.get("is_free", False)  # Flag for free system messages
                is_test_mode = body.get("is_test_mode") or provider == "test"
                
                logger.info(f"📤 [SMS_OUTGOING] Processing SMS: '{message_content}' to {phone_number} via {provider} (free: {is_free}, test: {is_test_mode})")
                
                # Always use test provider in test mode
                if is_test_mode:
                    test_provider = sms_gateway.get_test_provider()
                    if test_provider:
                        await test_provider.send_sms(phone_number, message_content, is_free=is_free, provider=provider)
                        logger.info(f"[TEST MODE] Outgoing test message stored for admin dashboard: {phone_number}")
                        return
                
                # Send SMS via normal provider logic
                result = await sms_gateway.send_sms(phone_number, message_content)

                # Broadcast to WebSocket connections for real-time updates (live feed)
                try:
                    from ..services.websocket_manager import websocket_manager
                    import asyncio
                    message_dict = {
                        "phone_number": phone_number,
                        "message": message_content,
                        "provider": provider,
                        "is_free": is_free,
                        "is_test_mode": is_test_mode,
                        "timestamp": body.get("timestamp"),
                        "status": "sent" if result.success else "failed",
                        "message_id": getattr(result, "message_id", None),
                        "metadata": {"live_feed": True}
                    }
                    asyncio.create_task(websocket_manager.notify_new_message(message_dict))
                except Exception as e:
                    logger.warning(f"[LIVE FEED] Failed to broadcast outgoing SMS via WebSocket: {e}")

                if result.success:
                    logger.info(f"✅ [SMS_OUTGOING] SMS sent successfully to {phone_number} (free: {is_free})")
                else:
                    logger.error(f"❌ [SMS_OUTGOING] Failed to send SMS to {phone_number}: {result.error_message}")
                
            except Exception as e:
                log_error(e, {"operation": "process_sms_outgoing"})
    
    async def _send_free_sms_response(self, phone_number: str, message: str, provider: str, is_test_mode: bool):
        """Send SMS response for free (system feedback)."""
        try:
            logger.info(f"📤 [FREE_SMS] Queuing free SMS: '{message}' to {phone_number} via {provider}")
            
            if is_test_mode:
                # In test mode, store message in test provider for admin dashboard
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
                        from ..services.websocket_manager import websocket_manager
                        asyncio.create_task(websocket_manager.notify_new_message(test_message))
                    except Exception as e:
                        logger.warning(f"Failed to broadcast test message via WebSocket: {e}")
                    
                    logger.info(f"[TEST MODE] Test message stored for admin dashboard: {phone_number}")
                    return  # Don't queue in test mode
            else:
                # Publish to SMS outgoing queue with free flag
                await self.channel.default_exchange.publish(
                    aio_pika.Message(
                        body=json.dumps({
                            "phone_number": phone_number,
                            "message": message,
                            "provider": provider,
                            "is_free": True,  # Mark as free system message
                            "is_test_mode": is_test_mode,  # Include test mode flag
                            "timestamp": datetime.now(timezone.utc).isoformat()
                        }).encode(),
                        delivery_mode=aio_pika.DeliveryMode.PERSISTENT
                    ),
                    routing_key="sms.outgoing"
                )
                
                logger.info(f"✅ [FREE_SMS] Free SMS queued successfully for {phone_number}")
            
        except Exception as e:
            log_error(e, {"operation": "send_free_sms_response", "phone_number": phone_number})
            # Fallback: send directly
            try:
                logger.warning(f"🔄 [FREE_SMS] Fallback: sending SMS directly to {phone_number}")
                await sms_gateway.send_sms(phone_number, message)
            except:
                pass
    
    async def _send_sms_response(self, phone_number: str, message: str, provider: str):
        """Send SMS response via queue (for paid messages)."""
        try:
            # Publish to SMS outgoing queue
            await self.channel.default_exchange.publish(
                aio_pika.Message(
                    body=json.dumps({
                        "phone_number": phone_number,
                        "message": message,
                        "provider": provider,
                        "is_free": False,  # Mark as paid message
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }).encode(),
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT
                ),
                routing_key="sms.outgoing"
            )
            
        except Exception as e:
            log_error(e, {"operation": "send_sms_response", "phone_number": phone_number})
            # Fallback: send directly
            try:
                await sms_gateway.send_sms(phone_number, message)
            except:
                pass
    
    async def _track_analytics(self, request: AIProcessingRequest, ai_response, formatted_response: str):
        """Track analytics for the interaction."""
        try:
            # Get regional information from credit calculation
            credit_calc = await credit_calculator.calculate_regional_credits(
                text=request.normalized_message,
                phone_number=request.phone_number,
                provider=ai_response.provider,
                language=request.detected_language
            )
            
            region = credit_calc.get("region", "global")
            final_cost = credit_calc.get("final_cost_usd", 0.0)
            user_tier = credit_calc.get("user_tier", "basic")
            
            context = AnalyticsContext(
                user_id=request.user_id,
                phone_number=request.phone_number,
                session_id=f"session_{request.user_id}_{datetime.now().strftime('%Y%m%d')}",
                query=request.original_message,
                response=formatted_response,
                ai_provider=ai_response.provider,
                cost=final_cost,  # Use regional cost
                latency_ms=ai_response.latency_ms or 0.0,
                success=ai_response.success,
                detected_language=request.detected_language,
                query_intent="ai_query",
                region=region,  # Add regional information
                user_tier=user_tier  # Add user tier information
            )
            
            await analytics_service.track_user_activity(context)
            
            # Track regional analytics specifically
            await analytics_service.track_regional_query(
                user_id=request.user_id,
                phone_number=request.phone_number,
                region=region,
                query_type=request.classification_result.get("query_type", "general"),
                ai_provider=ai_response.provider,
                credits_used=credit_calc["credits_needed"],
                cost_usd=final_cost,
                success=ai_response.success,
                response_time_ms=ai_response.latency_ms or 0.0
            )
            
        except Exception as e:
            log_error(e, {"operation": "track_analytics", "user_id": request.user_id})
    
    def _format_for_sms(self, content: str, language: str = "en") -> str:
        """Format AI response for SMS constraints."""
        # Return content as-is without truncation
        # Character limits can be controlled via environment variables in the future
        return content
    
    async def enqueue_ai_request(self, request: AIProcessingRequest):
        """Enqueue an AI processing request."""
        try:
            # Log test task if in test mode
            task_id = None
            if request.provider_data.get("is_test_mode", False):
                from ..services.admin_service import test_task_service
                task_id = await test_task_service.log_task_queued(request)
                logger.info(f"Test task logged with ID: {task_id}")
            
            # Serialize request
            request_data = {
                "user_id": request.user_id,
                "phone_number": request.phone_number,
                "original_message": request.original_message,
                "normalized_message": request.normalized_message,
                "detected_language": request.detected_language,
                "provider": request.provider,
                "provider_data": request.provider_data,
                "classification_result": request.classification_result,
                "timestamp": request.timestamp.isoformat(),
                "is_interruption": request.is_interruption,
                "previous_context": request.previous_context,
                "task_id": task_id  # Include task_id for test mode tracking
            }
            
            # Create message
            message = aio_pika.Message(
                body=json.dumps(request_data).encode(),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT
            )
            
            # Send to queue
            await self.channel.default_exchange.publish(
                message,
                routing_key="ai.processing"
            )
            
            logger.info(f"AI request enqueued for {request.phone_number}")
            
        except Exception as e:
            logger.error(f"Failed to enqueue AI request for {request.phone_number}: {e}")
            log_error(e, {
                "operation": "enqueue_ai_request",
                "phone_number": request.phone_number
            })
            raise

    async def _store_ai_query_with_metadata(
        self, 
        request: AIProcessingRequest, 
        ai_response, 
        formatted_response: str,
        task_id: Optional[str] = None
    ):
        """Store AI query with structured response and comprehensive metadata."""
        try:
            from motor.motor_asyncio import AsyncIOMotorClient
            from ..core.config import settings
            
            mongo_client = AsyncIOMotorClient(settings.database.mongodb_url)
            db = mongo_client.sms_ai_service
            ai_queries = db.ai_queries
            
            # Parse structured response if available
            structured_response = None
            if ai_response.content:
                try:
                    import json
                    # Try to parse as JSON if it's structured
                    parsed_content = json.loads(ai_response.content)
                    if isinstance(parsed_content, dict) and "message" in parsed_content:
                        structured_response = parsed_content
                except (json.JSONDecodeError, TypeError):
                    # Not JSON, use as plain text
                    pass
            
            # Create metadata object
            ai_metadata = AIMetaData(
                provider=ai_response.provider,
                model=ai_response.metadata.get("model", "unknown"),
                cost=ai_response.cost or 0.0,
                tokens_used=ai_response.tokens_used or 0,
                input_tokens=ai_response.metadata.get("input_tokens"),
                output_tokens=ai_response.metadata.get("output_tokens"),
                latency_ms=ai_response.latency_ms,
                timestamp=datetime.now(timezone.utc),
                request_id=task_id,
                user_id=request.user_id,
                language=request.detected_language,
                query_complexity=request.classification_result.get("query_complexity"),
                confidence_score=structured_response.get("confidence") if structured_response else None,
                fallback_used=ai_response.metadata.get("fallback_used", False),
                error_type=ai_response.error_message,
                cache_hit=ai_response.metadata.get("cache_hit", False),
                rate_limit_status=ai_response.metadata.get("rate_limit_status"),
                provider_status=ai_response.metadata.get("provider_status", "healthy")
            )
            
            # Add fact check correction flag and details if available
            fact_check_info = getattr(ai_response, 'fact_check_info', None)
            if fact_check_info:
                ai_metadata.fact_check_correction = True
                ai_metadata.fact_check_details = fact_check_info
            else:
                ai_metadata.fact_check_correction = False
                ai_metadata.fact_check_details = None
            
            # Create AI query document
            ai_query_doc = AIQuery(
                user_id=request.user_id,
                phone_number=request.phone_number,
                original_query=request.original_message,
                processed_query=request.normalized_message,
                detected_language=request.detected_language,
                ai_provider=ai_response.provider,
                routing_reason=request.classification_result.get("routing_reason", "auto_routed"),
                query_cost=ai_response.cost or 0.0,
                ai_response=ai_response.content or "",
                formatted_response=formatted_response,
                response_time_ms=ai_response.latency_ms,
                structured_response=structured_response,
                ai_metadata=ai_metadata,
                success=ai_response.success,
                error_message=ai_response.error_message,
                session_id=request.user_id,  # Using user_id as session_id for now
                context_used=request.classification_result.get("context_used", {})
            )
            
            await ai_queries.insert_one(ai_query_doc.dict(by_alias=True))
            logger.info(f"AI query stored with metadata for {request.phone_number}")
            
        except Exception as e:
            logger.error(f"Failed to store AI query with metadata: {e}")
            # Don't fail the main process if storage fails

    async def _send_working_message_if_needed(self, request: AIProcessingRequest, timeout: float):
        """Send a "Just a few moments. I'm working on this." message if AI processing is still ongoing."""
        try:
            logger.info(f"⏰ [TIMEOUT] Starting timeout task for {request.phone_number} (timeout: {timeout}s)")
            await asyncio.sleep(timeout)
            
            logger.info(f"⏰ [TIMEOUT] Timeout reached for {request.phone_number}, sending working message")
            
            # Send working message (FREE - system feedback)
            working_msg = "Working on your request..."
            if request.detected_language == "sw":
                working_msg = "Ninafanya kazi na ombi lako..."
            
            await self._send_free_sms_response(
                request.phone_number,
                working_msg,
                request.provider,
                request.provider_data.get("is_test_mode", False)
            )
            
            logger.info(f"✅ [TIMEOUT] Working message sent to {request.phone_number}")
            
        except asyncio.CancelledError:
            # Task was canceled, no need to send message
            logger.info(f"❌ [TIMEOUT] Timeout task canceled for {request.phone_number} (processing completed)")
            pass

    def _get_user_friendly_error_message(self, error: str, language: str) -> str:
        """Get a user-friendly error message based on the error type."""
        error_lower = error.lower()
        
        # Check for timeout errors
        if "timeout" in error_lower or "timed out" in error_lower:
            if language == "sw":
                return "Samahani, ilichukua muda mrefu sana. Tafadhali jaribu tena."
            else:
                return "Sorry, that took too long. Please try again."
        
        # Check for API errors
        elif "api" in error_lower or "provider" in error_lower:
            if language == "sw":
                return "Samahani, kuna shida ya kiufundi. Tafadhali jaribu tena baadaye."
            else:
                return "Sorry, there's a technical issue. Please try again later."
        
        # Check for rate limit errors
        elif "rate limit" in error_lower or "too many requests" in error_lower:
            if language == "sw":
                return "Samahani, unaomba sana. Tafadhali subiri kidogo kisha jaribu tena."
            else:
                return "Sorry, too many requests. Please wait a moment and try again."
        
        # Check for authentication errors
        elif "auth" in error_lower or "key" in error_lower or "unauthorized" in error_lower:
            if language == "sw":
                return "Samahani, kuna shida ya usalama. Tafadhali jaribu tena baadaye."
            else:
                return "Sorry, there's a security issue. Please try again later."
        
        # Check for network errors
        elif "network" in error_lower or "connection" in error_lower or "unreachable" in error_lower:
            if language == "sw":
                return "Samahani, kuna shida ya mtandao. Tafadhali jaribu tena."
            else:
                return "Sorry, there's a network issue. Please try again."
        
        # Default error message
        else:
            if language == "sw":
                return "Samahani, kuna shida. Tafadhali jaribu tena."
            else:
                return "Sorry, something went wrong. Please try again."


# Global queue processor instance
queue_processor = QueueProcessor() 