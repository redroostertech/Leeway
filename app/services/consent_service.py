"""
SMS-based consent management service for GDPR compliance.
Allows users to manage privacy preferences through SMS commands.
"""

import re
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple
from enum import Enum

from ..core.logging import logger, log_error
from ..models.analytics import UserConsent, ConsentLevel
from ..services.analytics_service import analytics_service


class ConsentCommand(str, Enum):
    """SMS consent commands."""
    HELP = "help"
    PRIVACY = "privacy"
    ANALYTICS_ON = "analytics on"
    ANALYTICS_OFF = "analytics off"
    HEALTH_ON = "health on"
    HEALTH_OFF = "health off"
    MARKETING_ON = "marketing on"
    MARKETING_OFF = "marketing off"
    WITHDRAW = "withdraw"
    STATUS = "status"


class SMSConsentService:
    """SMS-based consent management for privacy compliance."""
    
    def __init__(self):
        self.consent_patterns = {
            ConsentCommand.HELP: r"^(help|msaada|aid)$",
            ConsentCommand.PRIVACY: r"^(privacy|faragha|privacy policy)$",
            ConsentCommand.ANALYTICS_ON: r"^(analytics on|tracking on|allow analytics)$",
            ConsentCommand.ANALYTICS_OFF: r"^(analytics off|tracking off|no analytics)$",
            ConsentCommand.HEALTH_ON: r"^(health on|medical on|allow health)$",
            ConsentCommand.HEALTH_OFF: r"^(health off|medical off|no health)$",
            ConsentCommand.MARKETING_ON: r"^(marketing on|ads on|allow marketing)$",
            ConsentCommand.MARKETING_OFF: r"^(marketing off|ads off|no marketing)$",
            ConsentCommand.WITHDRAW: r"^(withdraw|delete|remove|opt out)$",
            ConsentCommand.STATUS: r"^(status|my privacy|consent status)$"
        }
    
    def parse_consent_command(self, message: str, language: str = "en") -> Optional[ConsentCommand]:
        """Parse SMS message for consent commands."""
        message_lower = message.lower().strip()
        
        for command, pattern in self.consent_patterns.items():
            if re.search(pattern, message_lower):
                return command
        
        return None
    
    async def handle_consent_request(self, user_id: str, phone_number: str, 
                                   message: str, language: str = "en") -> Tuple[str, bool]:
        """Handle consent-related SMS requests."""
        try:
            command = self.parse_consent_command(message, language)
            
            if not command:
                return self._get_help_message(language), False
            
            if command == ConsentCommand.HELP:
                return self._get_help_message(language), False
            
            elif command == ConsentCommand.PRIVACY:
                return self._get_privacy_info(language), False
            
            elif command == ConsentCommand.STATUS:
                return await self._get_consent_status(user_id, language)
            
            elif command == ConsentCommand.ANALYTICS_ON:
                return await self._update_analytics_consent(user_id, phone_number, True, language)
            
            elif command == ConsentCommand.ANALYTICS_OFF:
                return await self._update_analytics_consent(user_id, phone_number, False, language)
            
            elif command == ConsentCommand.HEALTH_ON:
                return await self._update_health_consent(user_id, phone_number, True, language)
            
            elif command == ConsentCommand.HEALTH_OFF:
                return await self._update_health_consent(user_id, phone_number, False, language)
            
            elif command == ConsentCommand.MARKETING_ON:
                return await self._update_marketing_consent(user_id, phone_number, True, language)
            
            elif command == ConsentCommand.MARKETING_OFF:
                return await self._update_marketing_consent(user_id, phone_number, False, language)
            
            elif command == ConsentCommand.WITHDRAW:
                return await self._withdraw_all_consent(user_id, language)
            
            return self._get_help_message(language), False
            
        except Exception as e:
            log_error(e, {"operation": "handle_consent_request", "user_id": user_id})
            return self._get_error_message(language), False
    
    def _get_help_message(self, language: str) -> str:
        """Get help message for consent commands."""
        if language == "sw":
            return """PRIVACY COMMANDS:
• PRIVACY - Privacy policy
• STATUS - Check your settings
• ANALYTICS ON/OFF - Allow/disallow usage tracking
• HEALTH ON/OFF - Allow/disallow health data
• MARKETING ON/OFF - Allow/disallow marketing
• WITHDRAW - Remove all permissions
• HELP - Show this message"""
        else:
            return """PRIVACY COMMANDS:
• PRIVACY - Privacy policy
• STATUS - Check your settings  
• ANALYTICS ON/OFF - Allow/disallow usage tracking
• HEALTH ON/OFF - Allow/disallow health data
• MARKETING ON/OFF - Allow/disallow marketing
• WITHDRAW - Remove all permissions
• HELP - Show this message"""
    
    def _get_privacy_info(self, language: str) -> str:
        """Get privacy policy information."""
        if language == "sw":
            return """PRIVACY POLICY:
• Messages deleted after 24h
• No personal data shared
• Analytics: anonymous usage only
• Health data: requires consent
• Marketing: opt-in only
• You control all settings"""
        else:
            return """PRIVACY POLICY:
• Messages deleted after 24h
• No personal data shared
• Analytics: anonymous usage only
• Health data: requires consent
• Marketing: opt-in only
• You control all settings"""
    
    async def _get_consent_status(self, user_id: str, language: str) -> Tuple[str, bool]:
        """Get current consent status."""
        try:
            consent = await analytics_service.consent_manager.get_user_consent(user_id)
            
            if not consent:
                return self._get_no_consent_message(language), False
            
            if language == "sw":
                status = f"""YOUR SETTINGS:
• Analytics: {'ON' if consent.analytics_consent else 'OFF'}
• Health data: {'ON' if consent.health_consent else 'OFF'}
• Marketing: {'ON' if consent.marketing_consent else 'OFF'}

Text ANALYTICS ON/OFF to change"""
            else:
                status = f"""YOUR SETTINGS:
• Analytics: {'ON' if consent.analytics_consent else 'OFF'}
• Health data: {'ON' if consent.health_consent else 'OFF'}
• Marketing: {'ON' if consent.marketing_consent else 'OFF'}

Text ANALYTICS ON/OFF to change"""
            
            return status, False
            
        except Exception as e:
            log_error(e, {"operation": "get_consent_status", "user_id": user_id})
            return self._get_error_message(language), False
    
    async def _update_analytics_consent(self, user_id: str, phone_number: str, 
                                      enabled: bool, language: str) -> Tuple[str, bool]:
        """Update analytics consent."""
        try:
            success = await analytics_service.consent_manager.update_consent(
                user_id, {"analytics_consent": enabled}
            )
            
            if success:
                if language == "sw":
                    message = f"Analytics tracking {'imewezeshwa' if enabled else 'imezimwa'}. Asante!"
                else:
                    message = f"Analytics tracking {'enabled' if enabled else 'disabled'}. Thank you!"
            else:
                message = self._get_error_message(language)
            
            return message, False
            
        except Exception as e:
            log_error(e, {"operation": "update_analytics_consent", "user_id": user_id})
            return self._get_error_message(language), False
    
    async def _update_health_consent(self, user_id: str, phone_number: str, 
                                   enabled: bool, language: str) -> Tuple[str, bool]:
        """Update health data consent."""
        try:
            success = await analytics_service.consent_manager.update_consent(
                user_id, {"health_consent": enabled}
            )
            
            if success:
                if language == "sw":
                    message = f"Health data {'imewezeshwa' if enabled else 'imezimwa'}. Asante!"
                else:
                    message = f"Health data {'enabled' if enabled else 'disabled'}. Thank you!"
            else:
                message = self._get_error_message(language)
            
            return message, False
            
        except Exception as e:
            log_error(e, {"operation": "update_health_consent", "user_id": user_id})
            return self._get_error_message(language), False
    
    async def _update_marketing_consent(self, user_id: str, phone_number: str, 
                                      enabled: bool, language: str) -> Tuple[str, bool]:
        """Update marketing consent."""
        try:
            success = await analytics_service.consent_manager.update_consent(
                user_id, {"marketing_consent": enabled}
            )
            
            if success:
                if language == "sw":
                    message = f"Marketing {'imewezeshwa' if enabled else 'imezimwa'}. Asante!"
                else:
                    message = f"Marketing {'enabled' if enabled else 'disabled'}. Thank you!"
            else:
                message = self._get_error_message(language)
            
            return message, False
            
        except Exception as e:
            log_error(e, {"operation": "update_marketing_consent", "user_id": user_id})
            return self._get_error_message(language), False
    
    async def _withdraw_all_consent(self, user_id: str, language: str) -> Tuple[str, bool]:
        """Withdraw all consent."""
        try:
            success = await analytics_service.consent_manager.withdraw_consent(
                user_id, "User requested withdrawal via SMS"
            )
            
            if success:
                if language == "sw":
                    message = "Uruhuso wote umeondolewa. Data yako itafutwa kwa siku 30."
                else:
                    message = "All permissions removed. Your data will be deleted in 30 days."
            else:
                message = self._get_error_message(language)
            
            return message, False
            
        except Exception as e:
            log_error(e, {"operation": "withdraw_consent", "user_id": user_id})
            return self._get_error_message(language), False
    
    def _get_no_consent_message(self, language: str) -> str:
        """Get message when no consent record exists."""
        if language == "sw":
            return "Hakuna data ya uruhuso. Text HELP kwa msaada."
        else:
            return "No consent data found. Text HELP for assistance."
    
    def _get_error_message(self, language: str) -> str:
        """Get error message."""
        if language == "sw":
            return "Kuna tatizo. Jaribu tena au text HELP."
        else:
            return "There was an error. Please try again or text HELP."


# Global SMS consent service instance
sms_consent_service = SMSConsentService() 