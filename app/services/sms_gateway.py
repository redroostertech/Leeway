"""
SMS Gateway abstraction layer for SMS-Based AI Chat Service.
Provides unified interface for multiple SMS providers with failover support.
"""

import asyncio
import aiohttp
import httpx
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime, timezone
from enum import Enum
from dataclasses import dataclass

from twilio.rest import Client as TwilioClient
from twilio.base.exceptions import TwilioException

from ..core.config import settings
from ..core.logging import log_sms_sent, log_sms_received, log_error, logger
from ..models.base import SMSProvider, MessageStatus


class SMSDeliveryStatus(str, Enum):
    """SMS delivery status."""
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    UNDELIVERED = "undelivered"


@dataclass
class SMSResponse:
    """Standardized SMS response."""
    success: bool
    message_id: Optional[str] = None
    cost: Optional[float] = None
    status: SMSDeliveryStatus = SMSDeliveryStatus.QUEUED
    error_message: Optional[str] = None
    provider_response: Optional[Dict[str, Any]] = None


class BaseSMSProvider(ABC):
    """Abstract base class for SMS providers."""
    
    def __init__(self, provider_name: str):
        self.provider_name = provider_name
        self.max_retries = 3
        self.timeout = 30
    
    @abstractmethod
    async def send_sms(self, phone_number: str, message: str, **kwargs) -> SMSResponse:
        """Send SMS message."""
        pass
    
    @abstractmethod
    async def check_balance(self) -> Dict[str, Any]:
        """Check account balance."""
        pass
    
    @abstractmethod
    async def get_delivery_status(self, message_id: str) -> SMSDeliveryStatus:
        """Get message delivery status."""
        pass
    
    def validate_phone_number(self, phone_number: str) -> str:
        """Validate and normalize phone number."""
        # Remove spaces and special characters except +
        clean_number = ''.join(filter(str.isdigit, phone_number.replace('+', '')))
        
        # Add + if not present
        if not phone_number.startswith('+'):
            clean_number = '+' + clean_number
        else:
            clean_number = '+' + clean_number
        
        # Basic validation
        if len(clean_number) < 11:  # +1234567890 minimum
            raise ValueError(f"Invalid phone number: {phone_number}")
        
        return clean_number
    
    def split_long_message(self, message: str, max_length: int = 160) -> List[str]:
        """Split long messages into SMS segments."""
        if len(message) <= max_length:
            return [message]
        
        segments = []
        words = message.split()
        current_segment = ""
        
        for word in words:
            if len(current_segment + " " + word) <= max_length:
                current_segment += (" " + word) if current_segment else word
            else:
                if current_segment:
                    segments.append(current_segment)
                    current_segment = word
                else:
                    # Word is longer than max_length, force split
                    segments.append(word[:max_length])
                    current_segment = word[max_length:]
        
        if current_segment:
            segments.append(current_segment)
        
        # Add part indicators for multiple segments
        if len(segments) > 1:
            for i, segment in enumerate(segments, 1):
                segments[i-1] = f"({i}/{len(segments)}) {segment}"
        
        return segments


class TestSMSProvider(BaseSMSProvider):
    """Test SMS provider that logs messages instead of sending them."""
    
    def __init__(self):
        super().__init__("test")
        self.sent_messages = []  # Store test messages for admin dashboard
    
    async def send_sms(self, phone_number: str, message: str, **kwargs) -> SMSResponse:
        """Log SMS message instead of sending (for testing)."""
        try:
            phone_number = self.validate_phone_number(phone_number)
            
            # Create test message record
            test_message = {
                "phone_number": phone_number,
                "message": message,
                "timestamp": datetime.now(timezone.utc),
                "provider": self.provider_name,
                "message_id": f"test_{datetime.now(timezone.utc).timestamp()}",
                "metadata": kwargs
            }
            
            # Store in memory for admin dashboard access
            self.sent_messages.append(test_message)
            
            # Keep only last 100 messages to prevent memory bloat
            if len(self.sent_messages) > 100:
                self.sent_messages = self.sent_messages[-100:]
            
            # Broadcast to WebSocket connections for real-time updates
            try:
                import asyncio
                from ..services.websocket_manager import websocket_manager
                
                # Create task for WebSocket broadcast (non-blocking)
                asyncio.create_task(websocket_manager.notify_new_message(test_message))
                
            except Exception as e:
                # Don't fail SMS sending if WebSocket fails
                logger.warning(f"Failed to broadcast test message via WebSocket: {e}")
            
            logger.info(f"[TEST MODE] SMS would be sent to {phone_number}: {message[:50]}...")
            
            return SMSResponse(
                success=True,
                message_id=test_message["message_id"],
                cost=0.0,  # Test messages are free
                status=SMSDeliveryStatus.SENT,
                provider_response={"test_mode": True, "message": test_message}
            )
            
        except Exception as e:
            log_error(e, {"provider": self.provider_name, "phone": phone_number})
            return SMSResponse(
                success=False,
                error_message=str(e),
                status=SMSDeliveryStatus.FAILED
            )
    
    async def check_balance(self) -> Dict[str, Any]:
        """Return test balance information."""
        return {
            "success": True,
            "balance": "∞",  # Infinite test credits
            "currency": "TEST",
            "provider": self.provider_name
        }
    
    async def get_delivery_status(self, message_id: str) -> SMSDeliveryStatus:
        """Return test delivery status."""
        return SMSDeliveryStatus.DELIVERED
    
    def get_test_messages(self) -> List[Dict[str, Any]]:
        """Get stored test messages for admin dashboard."""
        return self.sent_messages.copy()
    
    def clear_test_messages(self):
        """Clear stored test messages."""
        self.sent_messages.clear()


class AfricasTalkingSMSProvider(BaseSMSProvider):
    """Africa's Talking SMS provider implementation."""
    
    def __init__(self):
        super().__init__("africas_talking")
        # Credentials loaded from settings.sms_gateway.africas_talking_api_key and africas_talking_username
        self.api_key = settings.sms_gateway.africas_talking_api_key
        self.username = settings.sms_gateway.africas_talking_username
        self.base_url = "https://api.africastalking.com/version1"
        
        if not self.api_key or not self.username:
            raise ValueError("Africa's Talking API key and username are required")
    
    async def send_sms(self, phone_number: str, message: str, **kwargs) -> SMSResponse:
        """Send SMS via Africa's Talking."""
        try:
            phone_number = self.validate_phone_number(phone_number)
            
            # Split long messages
            segments = self.split_long_message(message)
            results = []
            
            for segment in segments:
                result = await self._send_single_sms(phone_number, segment, **kwargs)
                results.append(result)
                
                if not result.success:
                    # If any segment fails, return the failure
                    return result
                
                # Small delay between segments
                if len(segments) > 1:
                    await asyncio.sleep(0.5)
            
            # Return the last successful result
            final_result = results[-1]
            final_result.cost = sum(r.cost or 0 for r in results)
            
            log_sms_sent(phone_number, message, self.provider_name)
            return final_result
            
        except Exception as e:
            log_error(e, {"provider": self.provider_name, "phone": phone_number})
            return SMSResponse(
                success=False,
                error_message=str(e),
                status=SMSDeliveryStatus.FAILED
            )
    
    async def _send_single_sms(self, phone_number: str, message: str, **kwargs) -> SMSResponse:
        """Send a single SMS segment."""
        headers = {
            "apiKey": self.api_key,
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json"
        }
        
        data = {
            "username": self.username,
            "to": phone_number,
            "message": message,
            "from": kwargs.get("from", None)  # Optional sender ID
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/messaging",
                    headers=headers,
                    data=data
                )
                response.raise_for_status()
                
                result = response.json()
                
                if "SMSMessageData" in result:
                    sms_data = result["SMSMessageData"]
                    recipients = sms_data.get("Recipients", [])
                    
                    if recipients:
                        recipient = recipients[0]
                        return SMSResponse(
                            success=True,
                            message_id=recipient.get("messageId"),
                            cost=float(recipient.get("cost", "0").replace("KES ", "").replace("USD ", "")),
                            status=SMSDeliveryStatus.SENT,
                            provider_response=result
                        )
                
                return SMSResponse(
                    success=False,
                    error_message="No recipients in response",
                    status=SMSDeliveryStatus.FAILED,
                    provider_response=result
                )
                
            except httpx.HTTPStatusError as e:
                return SMSResponse(
                    success=False,
                    error_message=f"HTTP {e.response.status_code}: {e.response.text}",
                    status=SMSDeliveryStatus.FAILED
                )
            except Exception as e:
                return SMSResponse(
                    success=False,
                    error_message=str(e),
                    status=SMSDeliveryStatus.FAILED
                )
    
    async def check_balance(self) -> Dict[str, Any]:
        """Check Africa's Talking account balance."""
        headers = {
            "apiKey": self.api_key,
            "Accept": "application/json"
        }
        
        params = {"username": self.username}
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(
                    f"{self.base_url}/user",
                    headers=headers,
                    params=params
                )
                response.raise_for_status()
                
                result = response.json()
                user_data = result.get("UserData", {})
                
                return {
                    "success": True,
                    "balance": user_data.get("balance", "Unknown"),
                    "currency": "KES",  # Africa's Talking typically uses KES
                    "provider": self.provider_name
                }
                
            except Exception as e:
                return {
                    "success": False,
                    "error": str(e),
                    "provider": self.provider_name
                }
    
    async def get_delivery_status(self, message_id: str) -> SMSDeliveryStatus:
        """Get delivery status for a message."""
        # Africa's Talking doesn't have a simple status check API
        # This would require webhook implementation for real-time status
        return SMSDeliveryStatus.SENT


class TwilioSMSProvider(BaseSMSProvider):
    """Twilio SMS provider implementation."""
    
    def __init__(self):
        super().__init__("twilio")
        self.account_sid = settings.sms_gateway.twilio_account_sid
        self.auth_token = settings.sms_gateway.twilio_auth_token
        
        if not self.account_sid or not self.auth_token:
            raise ValueError("Twilio Account SID and Auth Token are required")
        
        self.client = TwilioClient(self.account_sid, self.auth_token)
    
    async def send_sms(self, phone_number: str, message: str, **kwargs) -> SMSResponse:
        """Send SMS via Twilio."""
        try:
            phone_number = self.validate_phone_number(phone_number)
            
            # Split long messages
            segments = self.split_long_message(message)
            results = []
            
            for segment in segments:
                result = await self._send_single_sms(phone_number, segment, **kwargs)
                results.append(result)
                
                if not result.success:
                    return result
                
                if len(segments) > 1:
                    await asyncio.sleep(0.5)
            
            final_result = results[-1]
            final_result.cost = sum(r.cost or 0 for r in results)
            
            log_sms_sent(phone_number, message, self.provider_name)
            return final_result
            
        except Exception as e:
            log_error(e, {"provider": self.provider_name, "phone": phone_number})
            return SMSResponse(
                success=False,
                error_message=str(e),
                status=SMSDeliveryStatus.FAILED
            )
    
    async def _send_single_sms(self, phone_number: str, message: str, **kwargs) -> SMSResponse:
        """Send a single SMS segment via Twilio."""
        try:
            # Run Twilio call in thread pool since it's synchronous
            loop = asyncio.get_event_loop()
            from_number = kwargs.get("from", settings.sms_gateway.twilio_phone_number)
            twilio_message = await loop.run_in_executor(
                None,
                lambda: self.client.messages.create(
                    body=message,
                    from_=from_number,  # Twilio phone number or service
                    to=phone_number
                )
            )
            
            return SMSResponse(
                success=True,
                message_id=twilio_message.sid,
                cost=float(twilio_message.price) if twilio_message.price else None,
                status=SMSDeliveryStatus.SENT,
                provider_response={
                    "sid": twilio_message.sid,
                    "status": twilio_message.status,
                    "price": twilio_message.price,
                    "date_created": str(twilio_message.date_created)
                }
            )
            
        except TwilioException as e:
            return SMSResponse(
                success=False,
                error_message=str(e),
                status=SMSDeliveryStatus.FAILED
            )
        except Exception as e:
            return SMSResponse(
                success=False,
                error_message=str(e),
                status=SMSDeliveryStatus.FAILED
            )
    
    async def check_balance(self) -> Dict[str, Any]:
        """Check Twilio account balance."""
        try:
            loop = asyncio.get_event_loop()
            balance = await loop.run_in_executor(
                None,
                lambda: self.client.api.v2010.balance.fetch()
            )
            
            return {
                "success": True,
                "balance": balance.balance,
                "currency": balance.currency,
                "provider": self.provider_name
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "provider": self.provider_name
            }
    
    async def get_delivery_status(self, message_id: str) -> SMSDeliveryStatus:
        """Get delivery status for a Twilio message."""
        try:
            loop = asyncio.get_event_loop()
            message = await loop.run_in_executor(
                None,
                lambda: self.client.messages(message_id).fetch()
            )
            
            status_mapping = {
                "queued": SMSDeliveryStatus.QUEUED,
                "sending": SMSDeliveryStatus.SENT,
                "sent": SMSDeliveryStatus.SENT,
                "delivered": SMSDeliveryStatus.DELIVERED,
                "undelivered": SMSDeliveryStatus.UNDELIVERED,
                "failed": SMSDeliveryStatus.FAILED
            }
            
            return status_mapping.get(message.status, SMSDeliveryStatus.FAILED)
            
        except Exception:
            return SMSDeliveryStatus.FAILED


class SMSGatewayService:
    """Main SMS gateway service with provider management and failover."""
    
    def __init__(self):
        self.providers: Dict[str, BaseSMSProvider] = {}
        self.primary_provider = settings.sms_gateway.sms_provider_primary
        self.fallback_provider = settings.sms_gateway.sms_provider_fallback
        
        self._initialize_providers()
    
    def _initialize_providers(self):
        """Initialize available SMS providers."""
        try:
            # Initialize Africa's Talking
            if settings.sms_gateway.africas_talking_api_key:
                self.providers["africas_talking"] = AfricasTalkingSMSProvider()
                logger.info("Africa's Talking SMS provider initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize Africa's Talking: {e}")
        
        try:
            # Initialize Twilio
            if (settings.sms_gateway.twilio_account_sid and 
                settings.sms_gateway.twilio_auth_token):
                self.providers["twilio"] = TwilioSMSProvider()
                logger.info("Twilio SMS provider initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize Twilio: {e}")
        
        # Always initialize test provider for admin dashboard testing
        try:
            self.providers["test"] = TestSMSProvider()
            logger.info("Test SMS provider initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize Test provider: {e}")
        
        if not self.providers:
            raise RuntimeError("No SMS providers could be initialized")
        
        logger.info(f"SMS Gateway initialized with providers: {list(self.providers.keys())}")
    
    def get_test_provider(self) -> Optional[TestSMSProvider]:
        """Get the test SMS provider for admin dashboard access."""
        if "test" in self.providers:
            return self.providers["test"]
        return None
    
    async def send_sms(self, phone_number: str, message: str, 
                      retry_on_failure: bool = True, **kwargs) -> SMSResponse:
        """Send SMS with automatic failover."""
        
        # Try primary provider first
        if self.primary_provider in self.providers:
            provider = self.providers[self.primary_provider]
            result = await provider.send_sms(phone_number, message, **kwargs)
            
            if result.success:
                return result
            
            logger.warning(
                f"Primary SMS provider {self.primary_provider} failed: {result.error_message}"
            )
        
        # Try fallback provider if primary fails and retry is enabled
        if (retry_on_failure and 
            self.fallback_provider in self.providers and 
            self.fallback_provider != self.primary_provider):
            
            logger.info(f"Attempting fallback to {self.fallback_provider}")
            provider = self.providers[self.fallback_provider]
            result = await provider.send_sms(phone_number, message, **kwargs)
            
            if result.success:
                logger.info(f"Fallback SMS provider {self.fallback_provider} succeeded")
                return result
            
            logger.error(
                f"Fallback SMS provider {self.fallback_provider} also failed: {result.error_message}"
            )
        
        # If all providers fail, return the last failure
        return SMSResponse(
            success=False,
            error_message="All SMS providers failed",
            status=SMSDeliveryStatus.FAILED
        )
    
    async def send_bulk_sms(self, phone_numbers: List[str], message: str, 
                           **kwargs) -> List[Tuple[str, SMSResponse]]:
        """Send SMS to multiple recipients."""
        results = []
        
        # Use semaphore to limit concurrent requests
        semaphore = asyncio.Semaphore(10)  # Max 10 concurrent SMS
        
        async def send_single(phone_number: str):
            async with semaphore:
                result = await self.send_sms(phone_number, message, **kwargs)
                return (phone_number, result)
        
        # Create tasks for all recipients
        tasks = [send_single(phone) for phone in phone_numbers]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle any exceptions
        final_results = []
        for phone_number, result in zip(phone_numbers, results):
            if isinstance(result, Exception):
                final_results.append((
                    phone_number,
                    SMSResponse(
                        success=False,
                        error_message=str(result),
                        status=SMSDeliveryStatus.FAILED
                    )
                ))
            else:
                final_results.append(result)
        
        return final_results
    
    async def check_all_balances(self) -> Dict[str, Dict[str, Any]]:
        """Check balances for all providers."""
        balances = {}
        
        for provider_name, provider in self.providers.items():
            try:
                balance = await provider.check_balance()
                balances[provider_name] = balance
            except Exception as e:
                balances[provider_name] = {
                    "success": False,
                    "error": str(e),
                    "provider": provider_name
                }
        
        return balances
    
    async def get_delivery_status(self, message_id: str, 
                                 provider_name: str) -> SMSDeliveryStatus:
        """Get delivery status for a message."""
        if provider_name not in self.providers:
            return SMSDeliveryStatus.FAILED
        
        provider = self.providers[provider_name]
        return await provider.get_delivery_status(message_id)
    
    def get_available_providers(self) -> List[str]:
        """Get list of available providers."""
        return list(self.providers.keys())
    
    def is_provider_available(self, provider_name: str) -> bool:
        """Check if a provider is available."""
        return provider_name in self.providers


# Global SMS gateway instance
sms_gateway = SMSGatewayService()