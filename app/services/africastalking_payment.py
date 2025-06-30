# MOVED: This file is now located at app/services/payments/africastalking_payment.py
"""
Africa's Talking Payment Service
Handles M-Pesa payments via Africa's Talking USSD API.
"""

import asyncio
import aiohttp
import hashlib
import time
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from app.core.config import settings
from app.core.logging import logger
from app.services.cost_tracker import cost_tracker


class AfricasTalkingPaymentService:
    """Handles M-Pesa payments via Africa's Talking USSD API."""
    
    def __init__(self):
        self.config = settings.africas_talking
        self.base_url = "https://api.africastalking.com/version1"
        
        # Ensure apiKey is not None before setting headers
        api_key = self.config.api_key or ""
        self.headers = {
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
            "apiKey": api_key
        }
    
    async def initiate_mpesa_payment(
        self, 
        phone_number: str, 
        amount: float, 
        reference: str,
        description: str = "SMS AI Credits"
    ) -> Dict[str, Any]:
        """
        Initiate M-Pesa payment via Africa's Talking USSD API.
        
        Args:
            phone_number: User's phone number
            amount: Payment amount in USD
            reference: Unique payment reference
            description: Payment description
            
        Returns:
            Dict with payment initiation result
        """
        try:
            # Format phone number for M-Pesa (remove + and ensure proper format)
            formatted_phone = self._format_phone_for_mpesa(phone_number)
            
            # Convert USD to KES (approximate rate for sandbox)
            amount_kes = int(amount * 100)  # Convert to cents, then to KES
            
            # Prepare payment data - ensure all values are strings and handle None values
            payment_data = {
                "username": str(self.config.username or ""),
                "phoneNumber": str(formatted_phone or ""),
                "amount": str(amount_kes),
                "shortCode": str(self.config.mpesa_shortcode or ""),
                "keyword": "CREDITS",
                "metadata": f"credits_{reference}",
                "checkoutRequestID": str(reference or ""),
                "resultCode": "0",
                "resultDesc": str(description or "SMS AI Credits")
            }
            
            # Remove any None values and ensure all values are strings
            payment_data = {k: str(v) for k, v in payment_data.items() if v is not None}
            
            logger.info(f"Initiating payment with data: {payment_data}")
            
            # Make API call to Africa's Talking USSD API
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/ussd",
                    data=payment_data,
                    headers=self.headers
                ) as response:
                    
                    if response.status == 200:
                        result = await response.json()
                        logger.info(f"Payment initiated successfully: {reference}")
                        
                        return {
                            "success": True,
                            "transaction_id": reference,
                            "phone_number": formatted_phone,
                            "amount": amount_kes,
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        logger.error(f"Payment initiation failed: {error_text}")
                        
                        return {
                            "success": False,
                            "error": f"API Error: {response.status} - {error_text}",
                            "transaction_id": reference
                        }
                        
        except Exception as e:
            logger.error(f"Error initiating payment: {e}")
            return {
                "success": False,
                "error": str(e),
                "transaction_id": reference
            }
    
    async def check_payment_status(self, transaction_id: str) -> Dict[str, Any]:
        """
        Check payment status via Africa's Talking API.
        
        Args:
            transaction_id: Transaction ID to check
            
        Returns:
            Dict with payment status
        """
        try:
            # Prepare status check data - ensure all values are strings
            status_data = {
                "username": str(self.config.username or ""),
                "checkoutRequestID": str(transaction_id or "")
            }
            
            # Remove any None values and ensure all values are strings
            status_data = {k: str(v) for k, v in status_data.items() if v is not None}
            
            logger.info(f"Checking payment status with data: {status_data}")
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/ussd/status",
                    data=status_data,
                    headers=self.headers
                ) as response:
                    
                    if response.status == 200:
                        result = await response.json()
                        return {
                            "success": True,
                            "status": result.get("status", "unknown"),
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        return {
                            "success": False,
                            "error": f"Status check failed: {error_text}"
                        }
                        
        except Exception as e:
            logger.error(f"Error checking payment status: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def handle_payment_webhook(self, webhook_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handle payment confirmation webhook from Africa's Talking.
        
        Args:
            webhook_data: Webhook data from Africa's Talking
            
        Returns:
            Dict with webhook processing result
        """
        try:
            # Extract payment information from webhook
            checkout_request_id = webhook_data.get("CheckoutRequestID")
            result_code = webhook_data.get("ResultCode")
            result_desc = webhook_data.get("ResultDesc")
            amount = webhook_data.get("Amount")
            mpesa_receipt_number = webhook_data.get("MpesaReceiptNumber")
            transaction_date = webhook_data.get("TransactionDate")
            
            logger.info(f"Payment webhook received: {checkout_request_id}, Result: {result_code}")
            
            if result_code == "0":  # Success
                # Extract credits from metadata
                metadata = webhook_data.get("Metadata", "")
                credits = self._extract_credits_from_metadata(metadata)
                
                # Add credits to user account
                user_id = self._extract_user_id_from_reference(checkout_request_id)
                if user_id and credits:
                    # Use the helper method to add credits
                    result = await cost_tracker.add_credits_to_user(user_id, credits)
                    if result["success"]:
                        logger.info(f"Added {credits} credits to user {user_id}")
                    else:
                        logger.error(f"Failed to add credits to user {user_id}: {result['error']}")
                else:
                    logger.warning(f"Could not extract user_id or credits from payment: user_id={user_id}, credits={credits}")
                
                return {
                    "success": True,
                    "transaction_id": checkout_request_id,
                    "mpesa_receipt": mpesa_receipt_number,
                    "amount": amount,
                    "credits_added": credits,
                    "user_id": user_id
                }
            else:
                logger.warning(f"Payment failed: {result_desc}")
                return {
                    "success": False,
                    "transaction_id": checkout_request_id,
                    "error": result_desc,
                    "result_code": result_code
                }
                
        except Exception as e:
            logger.error(f"Error processing payment webhook: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    def _format_phone_for_mpesa(self, phone_number: str) -> str:
        """Format phone number for M-Pesa API."""
        # Remove + and spaces
        clean_number = phone_number.replace('+', '').replace(' ', '')
        
        # Ensure it starts with country code
        if clean_number.startswith('254'):
            return clean_number
        elif clean_number.startswith('0'):
            return '254' + clean_number[1:]
        else:
            return clean_number
    
    def _extract_credits_from_metadata(self, metadata: str) -> Optional[int]:
        """Extract credits from metadata string."""
        try:
            if metadata.startswith("credits_"):
                parts = metadata.split("_")
                if len(parts) >= 2:
                    return int(parts[1])
        except (ValueError, IndexError):
            pass
        return None
    
    def _extract_user_id_from_reference(self, reference: str) -> Optional[str]:
        """Extract user ID from transaction reference."""
        try:
            # Reference format: credits_<user_id>_<timestamp>
            parts = reference.split("_")
            if len(parts) >= 3:
                return parts[1]
        except IndexError:
            pass
        return None
    
    async def validate_webhook_signature(self, webhook_data: Dict[str, Any], signature: str) -> bool:
        """
        Validate webhook signature for security.
        
        Args:
            webhook_data: Webhook data
            signature: Webhook signature
            
        Returns:
            True if signature is valid
        """
        try:
            # Create signature from webhook data
            data_string = "&".join([f"{k}={v}" for k, v in sorted(webhook_data.items())])
            expected_signature = hashlib.sha256(data_string.encode()).hexdigest()
            
            return signature == expected_signature
            
        except Exception as e:
            logger.error(f"Error validating webhook signature: {e}")
            return False


# Global payment service instance
africastalking_payment = AfricasTalkingPaymentService() 