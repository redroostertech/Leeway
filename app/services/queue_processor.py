"""
RabbitMQ Queue Processor for SMS-Based AI Chat Service.
Handles background processing of AI requests and SMS responses.
"""

import json
import asyncio
import aio_pika
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from dataclasses import dataclass

from ..core.config import settings
from ..core.logging import logger, log_error
from ..services.ai_router import ai_router
from ..services.sms_gateway import sms_gateway
from ..services.language_service import language_service
from ..services.memory_manager import memory_manager
from ..services.analytics_service import analytics_service, AnalyticsContext
from ..services.cost_tracker import cost_tracker
from ..services.consent_service import sms_consent_service
from ..services.message_classifier import message_classifier, NextAction
from ..models.base import SMSMessage, AIQuery, AIMetaData


@dataclass
class AIProcessingRequest:
    """AI processing request data."""
    user_id: str
    phone_number: str
    original_message: str
    normalized_message: str
    detected_language: str
    provider: str
    provider_data: Dict[str, Any]
    classification_result: Dict[str, Any]
    timestamp: datetime
    is_interruption: bool = False
    previous_context: Optional[Dict[str, Any]] = None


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
                
                # Estimate AI cost
                estimated_cost = await cost_tracker.estimate_ai_cost(
                    "gemini-flash",  # Use cheapest model for estimation
                    len(request.normalized_message) // 4,  # Rough token estimate
                    100  # Estimated response tokens
                )
                
                # Check if user can afford this query
                if not await cost_tracker.can_user_afford_query(request.user_id, estimated_cost):
                    # Send cost limit message (FREE - system feedback)
                    cost_limit_msg = "Daily cost limit reached. Please try again tomorrow."
                    if request.detected_language == "sw":
                        cost_limit_msg = "Kikomo cha gharama ya leo kimefikia. Jaribu tena kesho."
                    
                    await self._send_free_sms_response(request.phone_number, cost_limit_msg, request.provider)
                    
                    # Update test task with error if in test mode
                    if task_id and request.provider_data.get("is_test_mode", False):
                        await test_task_service.update_task_error(task_id, "Daily cost limit reached")
                    
                    self._clear_active_request(request.phone_number)
                    return
                
                # Process through AI router with context
                ai_context = self._build_ai_context(request)
                
                ai_response = await ai_router.process_with_fallback(
                    query=request.normalized_message,
                    user_id=request.user_id,
                    detected_language=request.detected_language,
                    context=ai_context
                )
                
                if not ai_response.success:
                    # Fallback response (FREE - system feedback)
                    fallback_msg = "Sorry, I'm experiencing technical difficulties. Please try again later."
                    if request.detected_language == "sw":
                        fallback_msg = "Samahani, nina shida za kiufundi. Tafadhali jaribu tena baadaye."
                    
                    ai_response.content = fallback_msg
                    ai_response.success = True
                
                # Format response for SMS
                formatted_response = self._format_for_sms(
                    ai_response.content, 
                    request.detected_language
                )
                
                # Send SMS response (FREE - system feedback)
                await self._send_free_sms_response(request.phone_number, formatted_response, request.provider)
                
                # Track costs and analytics (only for AI processing, not SMS)
                await cost_tracker.track_cost(
                    request.user_id,
                    "ai_query",
                    ai_response.cost or estimated_cost,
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
                await memory_manager.store_interaction(
                    request.user_id,
                    request.original_message,
                    formatted_response,
                    request.detected_language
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
                        ai_response.cost or estimated_cost,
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
                
                # Send error response (FREE - system feedback)
                error_msg = "Sorry, something went wrong. Please try again."
                try:
                    phone = body.get("phone_number") if body else None
                    if phone:
                        await self._send_free_sms_response(phone, error_msg, body.get("provider", "unknown"))
                except:
                    pass  # Don't fail if error SMS fails
    
    async def _handle_interruption(self, request: AIProcessingRequest):
        """Handle message interruption by canceling previous request."""
        if request.phone_number in self.active_requests:
            logger.info(f"Canceling previous request for {request.phone_number} due to interruption")
            
            # Send interruption notification (FREE - system feedback)
            interruption_msg = "Processing your new message..."
            if request.detected_language == "sw":
                interruption_msg = "Ninafanya kazi na ujumbe wako mpya..."
            
            await self._send_free_sms_response(request.phone_number, interruption_msg, request.provider)
            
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
                
                # Send SMS
                result = await sms_gateway.send_sms(phone_number, message_content)
                
                if result.success:
                    logger.info(f"SMS sent successfully to {phone_number} (free: {is_free})")
                    
                    # Only track cost if not a free system message
                    if not is_free:
                        # This would typically track SMS costs
                        pass
                else:
                    logger.error(f"Failed to send SMS to {phone_number}: {result.error_message}")
                
            except Exception as e:
                log_error(e, {"operation": "process_sms_outgoing"})
    
    async def _send_free_sms_response(self, phone_number: str, message: str, provider: str):
        """Send SMS response for free (system feedback)."""
        try:
            # Publish to SMS outgoing queue with free flag
            await self.channel.default_exchange.publish(
                aio_pika.Message(
                    body=json.dumps({
                        "phone_number": phone_number,
                        "message": message,
                        "provider": provider,
                        "is_free": True,  # Mark as free system message
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }).encode(),
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT
                ),
                routing_key="sms.outgoing"
            )
            
        except Exception as e:
            log_error(e, {"operation": "send_free_sms_response", "phone_number": phone_number})
            # Fallback: send directly
            try:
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
            context = AnalyticsContext(
                user_id=request.user_id,
                phone_number=request.phone_number,
                session_id=f"session_{request.user_id}_{datetime.now().strftime('%Y%m%d')}",
                query=request.original_message,
                response=formatted_response,
                ai_provider=ai_response.provider,
                cost=ai_response.cost or 0.0,
                latency_ms=ai_response.latency_ms or 0.0,
                success=ai_response.success,
                detected_language=request.detected_language,
                query_intent="ai_query"
            )
            
            await analytics_service.track_user_activity(context)
            
        except Exception as e:
            log_error(e, {"operation": "track_analytics", "user_id": request.user_id})
    
    def _format_for_sms(self, content: str, language: str = "en") -> str:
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


# Global queue processor instance
queue_processor = QueueProcessor() 