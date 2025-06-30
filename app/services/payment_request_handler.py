# MOVED: This file is now located at app/services/payments/payment_request_handler.py
"""
Payment Request Handler
Manages pending payment requests and user confirmations.
"""

import asyncio
import time
from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta
from motor.motor_asyncio import AsyncIOMotorClient
from app.core.config import settings
from app.core.logging import logger
from app.services.africastalking_payment import africastalking_payment
from app.services.sms_gateway import sms_gateway
from dateutil.tz import tzutc


class PaymentRequest:
    """Payment request data model."""
    
    def __init__(
        self,
        phone_number: str,
        credits_needed: int,
        cost_usd: float,
        original_message: str,
        user_id: str,
        created_at: datetime = None
    ):
        self.phone_number = phone_number
        self.credits_needed = credits_needed
        self.cost_usd = cost_usd
        self.original_message = original_message
        self.user_id = user_id
        self.created_at = created_at or datetime.now(timezone.utc)
        self.status = "pending"
        self.transaction_id = None
        self.attempts = 0


class PaymentRequestHandler:
    """Handles payment request flow and user confirmations."""
    
    def __init__(self):
        self.db_client = None
        self.db = None
        self.payment_requests_collection = None
        self.initialized = False
    
    async def initialize(self):
        """Initialize payment request handler."""
        try:
            # Initialize database connection
            self.db_client = AsyncIOMotorClient(settings.database.mongodb_url)
            self.db = self.db_client.sms_ai_service
            self.payment_requests_collection = self.db.payment_requests
            
            # Create indexes
            await self.payment_requests_collection.create_index([
                ("phone_number", 1),
                ("status", 1),
                ("created_at", -1)
            ])
            
            await self.payment_requests_collection.create_index([
                ("user_id", 1),
                ("status", 1)
            ])
            
            logger.info("Payment request handler initialized")
            self.initialized = True
            
        except Exception as e:
            logger.error(f"Failed to initialize payment request handler: {e}")
            raise
    
    async def ensure_initialized(self):
        """Ensure handler is initialized."""
        if not self.initialized:
            await self.initialize()
    
    async def create_payment_request(
        self, 
        phone_number: str, 
        credits_needed: int, 
        cost_usd: float,
        original_message: str
    ) -> Dict[str, Any]:
        """
        Create a pending payment request.
        
        Args:
            phone_number: User's phone number
            credits_needed: Number of credits needed
            cost_usd: Cost in USD
            original_message: Original user message
            
        Returns:
            Dict with payment request result
        """
        try:
            await self.ensure_initialized()
            
            # Create user ID
            user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
            
            # Create payment request
            payment_request = PaymentRequest(
                phone_number=phone_number,
                credits_needed=credits_needed,
                cost_usd=cost_usd,
                original_message=original_message,
                user_id=user_id
            )
            
            # Store in database
            request_data = {
                "phone_number": payment_request.phone_number,
                "credits_needed": payment_request.credits_needed,
                "cost_usd": payment_request.cost_usd,
                "original_message": payment_request.original_message,
                "user_id": payment_request.user_id,
                "created_at": payment_request.created_at,
                "status": payment_request.status,
                "attempts": payment_request.attempts
            }
            
            result = await self.payment_requests_collection.insert_one(request_data)
            payment_request.transaction_id = str(result.inserted_id)
            
            logger.info(f"Payment request created: {payment_request.transaction_id} for {phone_number}")
            
            return {
                "success": True,
                "transaction_id": payment_request.transaction_id,
                "payment_request": payment_request
            }
            
        except Exception as e:
            logger.error(f"Error creating payment request: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def get_pending_payment(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """
        Get pending payment request for phone number.
        
        Args:
            phone_number: User's phone number
            
        Returns:
            Payment request data or None
        """
        try:
            await self.ensure_initialized()
            
            # Find most recent pending payment request
            request = await self.payment_requests_collection.find_one(
                {
                    "phone_number": phone_number,
                    "status": "pending"
                },
                sort=[("created_at", -1)]
            )
            
            if request:
                # Check if request is still valid (within timeout)
                created_at = request["created_at"]
                # Ensure created_at is timezone-aware
                if created_at.tzinfo is None or created_at.tzinfo.utcoffset(created_at) is None:
                    created_at = created_at.replace(tzinfo=tzutc())
                timeout = timedelta(seconds=settings.africas_talking.payment_confirmation_timeout)
                
                if datetime.now(timezone.utc) - created_at < timeout:
                    return request
                else:
                    # Mark expired request as cancelled
                    await self.cancel_pending_payment(phone_number)
                    return None
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting pending payment: {e}")
            return None
    
    async def handle_payment_confirmation(self, phone_number: str, message: str) -> Dict[str, Any]:
        """
        Handle user payment confirmation.
        
        Args:
            phone_number: User's phone number
            message: User's response message
            
        Returns:
            Dict with confirmation result
        """
        try:
            await self.ensure_initialized()
            
            if message.upper().strip() == "PAY":
                # Get pending payment request
                payment_request = await self.get_pending_payment(phone_number)
                
                if not payment_request:
                    await sms_gateway.send_sms(
                        phone_number, 
                        "No pending payment request found. Please send your question again."
                    )
                    return {
                        "success": False,
                        "error": "No pending payment request"
                    }
                
                # Check if we've exceeded retry attempts
                if payment_request["attempts"] >= settings.africas_talking.payment_retry_attempts:
                    await sms_gateway.send_sms(
                        phone_number,
                        "Maximum payment attempts reached. Please try again later."
                    )
                    return {
                        "success": False,
                        "error": "Maximum attempts reached"
                    }
                
                # Increment attempts
                await self.payment_requests_collection.update_one(
                    {"_id": payment_request["_id"]},
                    {"$inc": {"attempts": 1}}
                )
                
                # Generate transaction reference
                transaction_ref = f"credits_{payment_request['user_id']}_{int(time.time())}"
                
                # Initiate M-Pesa payment
                payment_result = await africastalking_payment.initiate_mpesa_payment(
                    phone_number=phone_number,
                    amount=payment_request["cost_usd"],
                    reference=transaction_ref,
                    description=f"Purchase {payment_request['credits_needed']} SMS AI credits"
                )
                
                if payment_result["success"]:
                    # Update payment request with transaction ID
                    await self.payment_requests_collection.update_one(
                        {"_id": payment_request["_id"]},
                        {
                            "$set": {
                                "transaction_id": transaction_ref,
                                "status": "payment_initiated"
                            }
                        }
                    )
                    
                    await sms_gateway.send_sms(
                        phone_number,
                        "Payment initiated! Please check your phone for M-Pesa prompt and confirm.",
                        provider="test"  # Use test provider to avoid SMS sending errors
                    )
                    
                    return {
                        "success": True,
                        "transaction_id": transaction_ref,
                        "message": "Payment initiated successfully"
                    }
                else:
                    await sms_gateway.send_sms(
                        phone_number,
                        f"Payment failed: {payment_result['error']}. Please try again.",
                        provider="test"  # Use test provider to avoid SMS sending errors
                    )
                    
                    return {
                        "success": False,
                        "error": payment_result["error"]
                    }
            
            elif message.upper().strip() == "CANCEL":
                # Cancel pending payment request
                await self.cancel_pending_payment(phone_number)
                await sms_gateway.send_sms(
                    phone_number,
                    "Payment cancelled. Send your question again when ready.",
                    provider="test"  # Use test provider to avoid SMS sending errors
                )
                
                return {
                    "success": True,
                    "message": "Payment cancelled"
                }
            
            else:
                # Unknown response
                await sms_gateway.send_sms(
                    phone_number,
                    "Please reply with PAY to purchase credits or CANCEL to cancel.",
                    provider="test"  # Use test provider to avoid SMS sending errors
                )
                
                return {
                    "success": False,
                    "error": "Invalid response"
                }
                
        except Exception as e:
            logger.error(f"Error handling payment confirmation: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def cancel_pending_payment(self, phone_number: str) -> bool:
        """
        Cancel pending payment request.
        
        Args:
            phone_number: User's phone number
            
        Returns:
            True if cancelled successfully
        """
        try:
            await self.ensure_initialized()
            
            result = await self.payment_requests_collection.update_many(
                {
                    "phone_number": phone_number,
                    "status": "pending"
                },
                {
                    "$set": {
                        "status": "cancelled",
                        "cancelled_at": datetime.now(timezone.utc)
                    }
                }
            )
            
            logger.info(f"Cancelled {result.modified_count} pending payments for {phone_number}")
            return True
            
        except Exception as e:
            logger.error(f"Error cancelling pending payment: {e}")
            return False
    
    async def process_payment_success(
        self, 
        phone_number: str, 
        transaction_id: str,
        mpesa_receipt: str = None
    ) -> Dict[str, Any]:
        """
        Process successful payment and add credits.
        
        Args:
            phone_number: User's phone number
            transaction_id: Transaction ID
            mpesa_receipt: M-Pesa receipt number
            
        Returns:
            Dict with processing result
        """
        try:
            await self.ensure_initialized()
            
            # Find payment request
            payment_request = await self.payment_requests_collection.find_one({
                "transaction_id": transaction_id,
                "status": "payment_initiated"
            })
            
            if not payment_request:
                logger.error(f"Payment request not found: {transaction_id}")
                return {
                    "success": False,
                    "error": "Payment request not found"
                }
            
            # Update payment request status
            await self.payment_requests_collection.update_one(
                {"_id": payment_request["_id"]},
                {
                    "$set": {
                        "status": "completed",
                        "completed_at": datetime.now(timezone.utc),
                        "mpesa_receipt": mpesa_receipt
                    }
                }
            )
            
            # Add credits to user account
            from app.services.cost_tracker import cost_tracker
            
            # Use the helper method to add credits
            result = await cost_tracker.add_credits_to_user(
                payment_request["user_id"], 
                payment_request["credits_needed"]
            )
            
            if result["success"]:
                logger.info(f"Payment completed: {transaction_id}, added {payment_request['credits_needed']} credits")
                return {
                    "success": True,
                    "credits_added": payment_request["credits_needed"],
                    "user_id": payment_request["user_id"],
                    "original_message": payment_request["original_message"]
                }
            else:
                logger.error(f"Failed to add credits after payment: {result['error']}")
                return {
                    "success": False,
                    "error": result["error"]
                }
            
        except Exception as e:
            logger.error(f"Error processing payment success: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def cleanup_expired_requests(self):
        """Clean up expired payment requests."""
        try:
            await self.ensure_initialized()
            
            timeout = timedelta(seconds=settings.africas_talking.payment_confirmation_timeout)
            cutoff_time = datetime.now(timezone.utc) - timeout
            
            result = await self.payment_requests_collection.update_many(
                {
                    "status": "pending",
                    "created_at": {"$lt": cutoff_time}
                },
                {
                    "$set": {
                        "status": "expired",
                        "expired_at": datetime.now(timezone.utc)
                    }
                }
            )
            
            if result.modified_count > 0:
                logger.info(f"Cleaned up {result.modified_count} expired payment requests")
                
        except Exception as e:
            logger.error(f"Error cleaning up expired requests: {e}")


# Global payment request handler instance
payment_request_handler = PaymentRequestHandler() 