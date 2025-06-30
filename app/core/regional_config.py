"""
Regional Pricing Configuration
Defines pricing structure for different geographic regions.

Source of truth: See docs/PRICING_STRATEGY.md for the latest market-validated rates.
"""

from typing import Dict, Any
from dataclasses import dataclass
from app.services.regional_detector import Region


@dataclass
class RegionalPricing:
    """Regional pricing configuration based on MARKET-VALIDATED MODEL from PRICING_STRATEGY.md."""
    # See docs/PRICING_STRATEGY.md for rationale and updates
    REGIONAL_PRICING = {
        'africa': {
            'basic': 0.025,
            'premium': 0.040,
            'currency': 'USD',
            'sms_provider': 'africas_talking',
            'timezone': 'Africa/Nairobi',
            'description': 'African markets with competitive pricing'
        },
        'india': {
            'basic': 0.045,
            'premium': 0.075,
            'currency': 'USD',
            'sms_provider': 'twilio',
            'timezone': 'Asia/Kolkata',
            'description': 'Indian market with moderate pricing'
        },
        'latam': {
            'basic': 0.075,
            'premium': 0.110,
            'currency': 'USD',
            'sms_provider': 'twilio',
            'timezone': 'America/Sao_Paulo',
            'description': 'Latin American markets with standard pricing'
        },
        'global': {
            'basic': 0.100,
            'premium': 0.150,
            'currency': 'USD',
            'sms_provider': 'twilio',
            'timezone': 'UTC',
            'description': 'Global markets with premium pricing'
        }
    }
    
    @classmethod
    def get_pricing(cls, region: str, tier: str) -> float:
        """Get pricing for region and tier."""
        region_key = region.lower() if isinstance(region, str) else region.value.lower()
        return cls.REGIONAL_PRICING.get(region_key, cls.REGIONAL_PRICING['global'])[tier]
    
    @classmethod
    def get_sms_provider(cls, region: str) -> str:
        """Get SMS provider for region."""
        region_key = region.lower() if isinstance(region, str) else region.value.lower()
        return cls.REGIONAL_PRICING.get(region_key, cls.REGIONAL_PRICING['global'])['sms_provider']
    
    @classmethod
    def get_currency(cls, region: str) -> str:
        """Get currency for region."""
        region_key = region.lower() if isinstance(region, str) else region.value.lower()
        return cls.REGIONAL_PRICING.get(region_key, cls.REGIONAL_PRICING['global'])['currency']
    
    @classmethod
    def get_timezone(cls, region: str) -> str:
        """Get timezone for region."""
        region_key = region.lower() if isinstance(region, str) else region.value.lower()
        return cls.REGIONAL_PRICING.get(region_key, cls.REGIONAL_PRICING['global'])['timezone']
    
    @classmethod
    def get_region_info(cls, region: str) -> Dict[str, Any]:
        """Get complete region information."""
        region_key = region.lower() if isinstance(region, str) else region.value.lower()
        return cls.REGIONAL_PRICING.get(region_key, cls.REGIONAL_PRICING['global'])
    
    @classmethod
    def get_all_regions(cls) -> Dict[str, Dict[str, Any]]:
        """Get all regional pricing information."""
        return cls.REGIONAL_PRICING
    
    @classmethod
    def calculate_cost(cls, region: str, tier: str, credits: int) -> float:
        """Calculate total cost for region, tier, and number of credits."""
        price_per_credit = cls.get_pricing(region, tier)
        return price_per_credit * credits
    
    @classmethod
    def get_tier_discount(cls, region: str, tier: str) -> float:
        """Get discount percentage for premium tier compared to basic."""
        basic_price = cls.get_pricing(region, 'basic')
        premium_price = cls.get_pricing(region, 'premium')
        
        if basic_price == 0:
            return 0.0
        
        # Premium tier is more expensive, so this returns the premium markup
        return ((premium_price - basic_price) / basic_price) * 100
    
    @classmethod
    def is_region_supported(cls, region: str) -> bool:
        """Check if region is supported."""
        region_key = region.lower() if isinstance(region, str) else region.value.lower()
        return region_key in cls.REGIONAL_PRICING
    
    @classmethod
    def get_supported_regions(cls) -> list:
        """Get list of supported regions."""
        return list(cls.REGIONAL_PRICING.keys()) 