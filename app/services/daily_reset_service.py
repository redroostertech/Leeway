"""
Daily Reset Service using RabbitMQ Delayed Messages
Handles daily credit resets and cleanup tasks using the existing RabbitMQ infrastructure.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
import aio_pika
from app.core.logging import logger
from app.services.cost_tracker import cost_tracker
from app.services.memory_manager import memory_manager
from app.services.ai_router import ai_router
from app.core.config import settings


class DailyResetService:
    """Service for handling daily resets using RabbitMQ delayed messages."""
    
    def __init__(self):
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.consumer_task: Optional[asyncio.Task] = None
        self.running = False
        
    async def initialize(self):
        """Initialize the daily reset service."""
        try:
            # Connect to RabbitMQ
            self.connection = await aio_pika.connect_robust(
                settings.database.rabbitmq_url,
                timeout=30
            )
            self.channel = await self.connection.channel()
            
            # Declare the cost tracking exchange and queue
            exchange = await self.channel.declare_exchange(
                "cost.tracking",
                aio_pika.ExchangeType.FANOUT,
                durable=True
            )
            
            queue = await self.channel.declare_queue(
                "cost.tracking",
                durable=True
            )
            
            await queue.bind(exchange)
            
            logger.info("✅ Daily reset service initialized")
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize daily reset service: {e}")
            raise
    
    async def start_consuming(self):
        """Start consuming daily reset messages."""
        if self.running:
            logger.warning("Daily reset service is already running")
            return
            
        self.running = True
        logger.info("🚀 Starting daily reset service...")
        
        # Start consuming messages
        queue = await self.channel.declare_queue("cost.tracking", durable=True)
        self.consumer_task = asyncio.create_task(
            self._consume_messages(queue)
        )
        
        # Schedule the next daily reset
        await self._schedule_next_daily_reset()
        
        logger.info("✅ Daily reset service started")
    
    async def stop_consuming(self):
        """Stop consuming messages."""
        if not self.running:
            return
            
        self.running = False
        logger.info("🛑 Stopping daily reset service...")
        
        if self.consumer_task and not self.consumer_task.done():
            self.consumer_task.cancel()
            try:
                await self.consumer_task
            except asyncio.CancelledError:
                pass
        
        if self.connection and not self.connection.is_closed:
            await self.connection.close()
        
        logger.info("✅ Daily reset service stopped")
    
    async def _consume_messages(self, queue: aio_pika.Queue):
        """Consume messages from the cost tracking queue."""
        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                if not self.running:
                    break
                    
                async with message.process():
                    try:
                        await self._process_message(message)
                    except Exception as e:
                        logger.error(f"❌ Error processing daily reset message: {e}")
    
    async def _process_message(self, message: aio_pika.IncomingMessage):
        """Process a daily reset message."""
        try:
            body = message.body.decode()
            data = json.loads(body)
            
            message_type = data.get("type")
            
            if message_type == "daily_reset":
                await self._perform_daily_reset()
            elif message_type == "cleanup":
                await self._perform_cleanup()
            else:
                logger.warning(f"Unknown message type: {message_type}")
                
        except Exception as e:
            logger.error(f"❌ Error processing message: {e}")
    
    async def _schedule_next_daily_reset(self):
        """Schedule the next daily reset using delayed messages."""
        try:
            # Calculate time until next midnight UTC
            now = datetime.now(timezone.utc)
            tomorrow = now + timedelta(days=1)
            next_midnight = tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)
            
            # Calculate delay in milliseconds
            delay_ms = int((next_midnight - now).total_seconds() * 1000)
            
            # Create delayed message
            message_data = {
                "type": "daily_reset",
                "scheduled_for": next_midnight.isoformat(),
                "timestamp": now.isoformat()
            }
            
            # Send to delayed exchange
            await self._send_delayed_message(message_data, delay_ms)
            
            logger.info(f"⏰ Daily reset scheduled for {next_midnight.strftime('%Y-%m-%d %H:%M:%S UTC')} (in {delay_ms/1000:.0f} seconds)")
            
        except Exception as e:
            logger.error(f"❌ Error scheduling daily reset: {e}")
    
    async def _send_delayed_message(self, data: Dict[str, Any], delay_ms: int):
        """Send a delayed message to RabbitMQ."""
        try:
            # Declare delayed exchange
            delayed_exchange = await self.channel.declare_exchange(
                "sms.delayed",
                aio_pika.ExchangeType.X_DELAYED_MESSAGE,
                durable=True,
                arguments={"x-delayed-type": "direct"}
            )
            
            # Create message
            message_body = json.dumps(data).encode()
            message = aio_pika.Message(
                body=message_body,
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                headers={"x-delay": delay_ms}
            )
            
            # Send to delayed exchange, which will route to cost.tracking after delay
            await delayed_exchange.publish(
                message,
                routing_key="cost.tracking"
            )
            
        except Exception as e:
            logger.error(f"❌ Error sending delayed message: {e}")
    
    async def _perform_daily_reset(self):
        """Perform daily reset tasks."""
        logger.info("🔄 Performing daily reset...")
        
        try:
            # Reset cost tracker daily usage
            await cost_tracker.reset_daily_usage()
            logger.info("✅ Daily usage counters reset")
            
            # Reset AI router daily costs
            ai_router.cost_tracker.reset_daily_costs()
            logger.info("✅ AI router daily costs reset")
            
            # Clean up expired memory sessions
            await memory_manager.cleanup_old_data()
            logger.info("✅ Memory cleanup completed")
            
            # Schedule next daily reset
            await self._schedule_next_daily_reset()
            
            logger.info("🎉 Daily reset completed successfully")
            
        except Exception as e:
            logger.error(f"❌ Error during daily reset: {e}")
    
    async def _perform_cleanup(self):
        """Perform periodic cleanup tasks."""
        logger.info("🧹 Performing periodic cleanup...")
        
        try:
            # Clean up old cost records
            cleanup_stats = await cost_tracker.cleanup_old_records()
            logger.info(f"✅ Cost records cleanup: {cleanup_stats['cleaned_records']} records deleted")
            
            # Clean up expired memory sessions
            await memory_manager.cleanup_old_data()
            logger.info("✅ Memory cleanup completed")
            
            logger.info("🎉 Periodic cleanup completed successfully")
            
        except Exception as e:
            logger.error(f"❌ Error during cleanup: {e}")
    
    async def trigger_daily_reset(self):
        """Manually trigger daily reset (for testing)."""
        logger.info("🔧 Manually triggering daily reset...")
        await self._perform_daily_reset()
    
    async def trigger_cleanup(self):
        """Manually trigger cleanup (for testing)."""
        logger.info("🔧 Manually triggering cleanup...")
        await self._perform_cleanup()


# Global daily reset service instance
daily_reset_service = DailyResetService() 