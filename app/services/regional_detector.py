"""
Regional Detector Service
Detects user region from phone number for regional pricing.
"""

import phonenumbers
from typing import Dict, Any, Optional
from enum import Enum
from app.core.logging import logger


class Region(str, Enum):
    """Geographic regions for pricing."""
    AFRICA = "africa"
    INDIA = "india"
    LATAM = "latam"
    GLOBAL = "global"


class RegionalDetector:
    """Detects user region from phone number for pricing."""
    
    # Country to region mapping
    REGION_MAPPING = {
        # Africa
        "KE": Region.AFRICA, "NG": Region.AFRICA, "GH": Region.AFRICA,
        "ZA": Region.AFRICA, "EG": Region.AFRICA, "UG": Region.AFRICA,
        "TZ": Region.AFRICA, "RW": Region.AFRICA, "BI": Region.AFRICA,
        "ET": Region.AFRICA, "SD": Region.AFRICA, "SO": Region.AFRICA,
        "DJ": Region.AFRICA, "ER": Region.AFRICA, "SS": Region.AFRICA,
        "CM": Region.AFRICA, "CF": Region.AFRICA, "TD": Region.AFRICA,
        "CG": Region.AFRICA, "CD": Region.AFRICA, "GQ": Region.AFRICA,
        "GA": Region.AFRICA, "ST": Region.AFRICA, "AO": Region.AFRICA,
        "BW": Region.AFRICA, "LS": Region.AFRICA, "NA": Region.AFRICA,
        "SZ": Region.AFRICA, "ZW": Region.AFRICA, "ZM": Region.AFRICA,
        "MW": Region.AFRICA, "MZ": Region.AFRICA, "MG": Region.AFRICA,
        "MU": Region.AFRICA, "SC": Region.AFRICA, "KM": Region.AFRICA,
        "YT": Region.AFRICA, "RE": Region.AFRICA, "IO": Region.AFRICA,
        
        # India
        "IN": Region.INDIA,
        
        # LATAM
        "BR": Region.LATAM, "MX": Region.LATAM, "CO": Region.LATAM,
        "AR": Region.LATAM, "PE": Region.LATAM, "CL": Region.LATAM,
        "VE": Region.LATAM, "EC": Region.LATAM, "BO": Region.LATAM,
        "PY": Region.LATAM, "UY": Region.LATAM, "GY": Region.LATAM,
        "SR": Region.LATAM, "GF": Region.LATAM, "FK": Region.LATAM,
        "GT": Region.LATAM, "BZ": Region.LATAM, "SV": Region.LATAM,
        "HN": Region.LATAM, "NI": Region.LATAM, "CR": Region.LATAM,
        "PA": Region.LATAM, "CU": Region.LATAM, "JM": Region.LATAM,
        "HT": Region.LATAM, "DO": Region.LATAM, "PR": Region.LATAM,
        "TT": Region.LATAM, "BB": Region.LATAM, "GD": Region.LATAM,
        "LC": Region.LATAM, "VC": Region.LATAM, "AG": Region.LATAM,
        "KN": Region.LATAM, "DM": Region.LATAM, "MQ": Region.LATAM,
        "GP": Region.LATAM, "BL": Region.LATAM, "MF": Region.LATAM,
        "AW": Region.LATAM, "CW": Region.LATAM, "SX": Region.LATAM,
        
        # Default to global for others
    }
    
    def detect_region(self, phone_number: str) -> Region:
        """Detect region from phone number."""
        try:
            if not phone_number:
                return Region.GLOBAL
            
            # Clean phone number
            cleaned_number = phone_number.strip()
            if not cleaned_number.startswith('+'):
                cleaned_number = '+' + cleaned_number
            
            parsed = phonenumbers.parse(cleaned_number)
            country_code = phonenumbers.region_code_for_number(parsed)
            
            if not country_code:
                logger.warning(f"Could not detect country code for phone number: {phone_number}")
                return Region.GLOBAL
            
            region = self.REGION_MAPPING.get(country_code, Region.GLOBAL)
            logger.info(f"Detected region {region} for phone number {phone_number} (country: {country_code})")
            return region
            
        except Exception as e:
            logger.error(f"Error detecting region for phone number {phone_number}: {e}")
            return Region.GLOBAL
    
    def get_region_info(self, region: Region) -> Dict[str, Any]:
        """Get region information and pricing."""
        from app.core.regional_config import RegionalPricing
        
        return {
            "region": region,
            "pricing": RegionalPricing.get_pricing(region, "basic"),
            "premium_pricing": RegionalPricing.get_pricing(region, "premium"),
            "currency": self._get_region_currency(region),
            "timezone": self._get_region_timezone(region),
            "sms_provider": RegionalPricing.get_sms_provider(region)
        }
    
    def _get_region_currency(self, region: Region) -> str:
        """Get currency for region."""
        currency_map = {
            Region.AFRICA: "USD",  # Most African countries use USD for international transactions
            Region.INDIA: "USD",   # USD for international transactions
            Region.LATAM: "USD",   # USD for international transactions
            Region.GLOBAL: "USD"
        }
        return currency_map.get(region, "USD")
    
    def _get_region_timezone(self, region: Region) -> str:
        """Get timezone for region."""
        timezone_map = {
            Region.AFRICA: "Africa/Nairobi",
            Region.INDIA: "Asia/Kolkata",
            Region.LATAM: "America/Sao_Paulo",
            Region.GLOBAL: "UTC"
        }
        return timezone_map.get(region, "UTC")


# Global instance
regional_detector = RegionalDetector() 