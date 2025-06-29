# 🎯 Action Plan: Immediate Implementation Steps

This document provides the specific, actionable steps to implement our market-validated pricing strategy, prioritized by impact and feasibility.

---

## 🚨 IMMEDIATE PRIORITIES (Next 48 Hours)

### **Priority 1: Regional Pricing Foundation**
**Impact:** High - Enables market-validated pricing model
**Effort:** Medium - 4-6 hours

#### **Task 1.1: Install Phone Number Library**
```bash
# Add to requirements.txt
phonenumbers==8.13.27
```

#### **Task 1.2: Create Regional Detector Service**
**File:** `app/services/regional_detector.py`
```python
import phonenumbers
from typing import Dict, Any, Optional
from enum import Enum
from app.core.logging import logger

class Region(str, Enum):
    AFRICA = "africa"
    INDIA = "india"
    LATAM = "latam"
    GLOBAL = "global"

class RegionalDetector:
    """Detects user region from phone number for market-validated pricing."""
    
    # Country to region mapping based on our target markets
    REGION_MAPPING = {
        # Africa (Primary market - 70% of users)
        "KE": Region.AFRICA, "NG": Region.AFRICA, "GH": Region.AFRICA,
        "ZA": Region.AFRICA, "EG": Region.AFRICA, "UG": Region.AFRICA,
        "TZ": Region.AFRICA, "RW": Region.AFRICA, "BI": Region.AFRICA,
        "ET": Region.AFRICA, "SD": Region.AFRICA, "SO": Region.AFRICA,
        
        # India (Secondary market - 20% of users)
        "IN": Region.INDIA,
        
        # LATAM (Tertiary market - 8% of users)
        "BR": Region.LATAM, "MX": Region.LATAM, "CO": Region.LATAM,
        "AR": Region.LATAM, "PE": Region.LATAM, "CL": Region.LATAM,
        "VE": Region.LATAM, "EC": Region.LATAM, "BO": Region.LATAM,
        
        # Default to global for others (2% of users)
    }
    
    def detect_region(self, phone_number: str) -> Region:
        """Detect region from phone number."""
        try:
            # Clean phone number
            clean_number = phone_number.replace(' ', '').replace('-', '')
            if not clean_number.startswith('+'):
                clean_number = '+' + clean_number
            
            parsed = phonenumbers.parse(clean_number)
            country_code = phonenumbers.region_code_for_number(parsed)
            
            detected_region = self.REGION_MAPPING.get(country_code, Region.GLOBAL)
            logger.info(f"🌍 [REGIONAL] Phone {phone_number} detected as {detected_region}")
            
            return detected_region
            
        except Exception as e:
            logger.warning(f"⚠️ [REGIONAL] Failed to detect region for {phone_number}: {e}")
            return Region.GLOBAL
    
    def get_region_info(self, region: Region) -> Dict[str, Any]:
        """Get region information and market-validated pricing."""
        from app.core.regional_config import RegionalPricing
        
        return {
            "region": region,
            "pricing": RegionalPricing.get_pricing(region.value, "basic"),
            "premium_pricing": RegionalPricing.get_pricing(region.value, "premium"),
            "currency": "USD",
            "sms_provider": RegionalPricing.get_sms_provider(region.value),
            "timezone": self._get_region_timezone(region),
            "purchasing_power": self._get_region_purchasing_power(region)
        }
    
    def _get_region_timezone(self, region: Region) -> str:
        """Get timezone for region."""
        timezones = {
            Region.AFRICA: "Africa/Nairobi",
            Region.INDIA: "Asia/Kolkata", 
            Region.LATAM: "America/Sao_Paulo",
            Region.GLOBAL: "UTC"
        }
        return timezones.get(region, "UTC")
    
    def _get_region_purchasing_power(self, region: Region) -> Dict[str, Any]:
        """Get purchasing power information for region."""
        purchasing_power = {
            Region.AFRICA: {
                "monthly_mobile_spend": "$5-15",
                "price_sensitivity": "High",
                "recommended_strategy": "Penetration pricing"
            },
            Region.INDIA: {
                "monthly_mobile_spend": "$3-8",
                "price_sensitivity": "Medium",
                "recommended_strategy": "Balanced growth"
            },
            Region.LATAM: {
                "monthly_mobile_spend": "$10-25",
                "price_sensitivity": "Low",
                "recommended_strategy": "Premium positioning"
            },
            Region.GLOBAL: {
                "monthly_mobile_spend": "$30-60",
                "price_sensitivity": "Low",
                "recommended_strategy": "Competitive pricing"
            }
        }
        return purchasing_power.get(region, purchasing_power[Region.GLOBAL])

# Global instance
regional_detector = RegionalDetector()
```

#### **Task 1.3: Create Regional Pricing Configuration**
**File:** `app/core/regional_config.py`
```python
from typing import Dict, Any
from dataclasses import dataclass

class RegionalPricing:
    """Regional pricing configuration with market-validated rates."""
    
    # MARKET-VALIDATED MODEL - Based on purchasing power and competitive analysis
    REGIONAL_PRICING = {
        'africa': {
            'basic': 0.025,      # $0.025 per credit (60% reduction from original)
            'premium': 0.040,    # $0.040 per credit (50% reduction from original)
            'currency': 'USD',
            'sms_provider': 'africas_talking',
            'timezone': 'Africa/Nairobi',
            'target_users': 0.70,  # 70% of paid users
            'pricing_strategy': 'penetration_pricing',
            'break_even_year': 3
        },
        'india': {
            'basic': 0.045,      # $0.045 per credit (25% reduction from original)
            'premium': 0.075,    # $0.075 per credit (25% reduction from original)
            'currency': 'USD',
            'sms_provider': 'twilio',
            'timezone': 'Asia/Kolkata',
            'target_users': 0.20,  # 20% of paid users
            'pricing_strategy': 'balanced_growth',
            'break_even_year': 2
        },
        'latam': {
            'basic': 0.075,      # $0.075 per credit (6% reduction from original)
            'premium': 0.110,    # $0.110 per credit (8% reduction from original)
            'currency': 'USD',
            'sms_provider': 'twilio',
            'timezone': 'America/Sao_Paulo',
            'target_users': 0.08,  # 8% of paid users
            'pricing_strategy': 'premium_positioning',
            'break_even_year': 1
        },
        'global': {
            'basic': 0.100,      # $0.100 per credit (unchanged)
            'premium': 0.150,    # $0.150 per credit (unchanged)
            'currency': 'USD',
            'sms_provider': 'twilio',
            'timezone': 'UTC',
            'target_users': 0.02,  # 2% of paid users
            'pricing_strategy': 'competitive_pricing',
            'break_even_year': 1
        }
    }
    
    @classmethod
    def get_pricing(cls, region: str, tier: str) -> float:
        """Get pricing for region and tier."""
        return cls.REGIONAL_PRICING[region][tier]
    
    @classmethod
    def get_sms_provider(cls, region: str) -> str:
        """Get SMS provider for region."""
        return cls.REGIONAL_PRICING[region]['sms_provider']
    
    @classmethod
    def get_weighted_average_pricing(cls) -> float:
        """Calculate weighted average pricing across all regions."""
        total_weight = 0
        weighted_sum = 0
        
        for region, config in cls.REGIONAL_PRICING.items():
            weight = config['target_users']
            basic_price = config['basic']
            premium_price = config['premium']
            
            # Assume 70% basic, 30% premium users
            avg_price = (basic_price * 0.7) + (premium_price * 0.3)
            
            weighted_sum += avg_price * weight
            total_weight += weight
        
        return weighted_sum / total_weight if total_weight > 0 else 0.045
    
    @classmethod
    def get_region_strategy(cls, region: str) -> Dict[str, Any]:
        """Get pricing strategy for region."""
        return {
            "pricing_strategy": cls.REGIONAL_PRICING[region]['pricing_strategy'],
            "break_even_year": cls.REGIONAL_PRICING[region]['break_even_year'],
            "target_users": cls.REGIONAL_PRICING[region]['target_users']
        }
```

### **Priority 2: Update Credit Calculator**
**Impact:** High - Enables market-validated regional pricing
**Effort:** Low - 2-3 hours

#### **Task 2.1: Enhance Credit Calculator**
**File:** `app/services/credit_calculator.py` (Update existing)
```python
# Add to existing CreditCalculator class

from app.services.regional_detector import regional_detector
from app.core.regional_config import RegionalPricing

class CreditCalculator:
    def __init__(self):
        self.settings = settings.ai_provider
        self.regional_detector = regional_detector
    
    async def calculate_regional_credits(
        self, 
        text: str, 
        phone_number: str,
        provider: str, 
        language: str = "en",
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Calculate credits with market-validated regional pricing."""
        
        # Detect region
        region = self.regional_detector.detect_region(phone_number)
        region_info = self.regional_detector.get_region_info(region)
        
        # Get base credit calculation (existing logic)
        base_calculation = await self.calculate_credits_needed(
            text=text,
            provider=provider,
            language=language,
            context=context
        )
        
        # Apply market-validated regional pricing
        user_tier = self._determine_user_tier(phone_number)
        regional_price = RegionalPricing.get_pricing(region.value, user_tier)
        
        # Calculate final cost
        final_cost = base_calculation["credits_needed"] * regional_price
        
        # Get pricing strategy information
        strategy_info = RegionalPricing.get_region_strategy(region.value)
        
        return {
            **base_calculation,
            "region": region.value,
            "regional_price_per_credit": regional_price,
            "final_cost_usd": final_cost,
            "user_tier": user_tier,
            "region_info": region_info,
            "pricing_strategy": strategy_info,
            "calculation_method": "market_validated_regional_pricing"
        }
    
    def _determine_user_tier(self, phone_number: str) -> str:
        """Determine user tier (basic/premium) based on usage patterns."""
        # TODO: Implement user tier logic based on usage history
        # For now, default to basic tier (70% of users)
        return "basic"
    
    async def get_user_pricing_info(self, phone_number: str) -> Dict[str, Any]:
        """Get pricing information for user's region."""
        region = self.regional_detector.detect_region(phone_number)
        region_info = self.regional_detector.get_region_info(region)
        
        return {
            "region": region.value,
            "basic_price_per_credit": region_info["pricing"],
            "premium_price_per_credit": region_info["premium_pricing"],
            "currency": region_info["currency"],
            "sms_provider": region_info["sms_provider"],
            "purchasing_power": region_info["purchasing_power"],
            "pricing_strategy": RegionalPricing.get_region_strategy(region.value)
        }
```

---

## 🔄 WEEK 1: CORE IMPLEMENTATION

### **Day 1-2: Regional Pricing Foundation**
- [x] Install phonenumbers library
- [ ] Create RegionalDetector service with market validation
- [ ] Create RegionalPricing configuration with validated rates
- [ ] Update CreditCalculator with market-validated pricing
- [ ] Test with sample phone numbers

### **Day 3-4: AI Routing Enhancement**
- [ ] Update AI Router with regional optimization
- [ ] Add regional provider selection logic
- [ ] Enhance provider health monitoring
- [ ] Test regional routing decisions

### **Day 5-7: Integration & Testing**
- [ ] Update webhook handlers to use market-validated pricing
- [ ] Update queue processor with regional routing
- [ ] Add comprehensive error handling
- [ ] Create test suite for regional functionality

---

## 🔄 WEEK 2: PAYMENT & ANALYTICS

### **Day 8-10: Payment Processing**
- [ ] Create PaymentService with Stripe integration
- [ ] Add payment configuration to settings
- [ ] Create payment webhook handlers
- [ ] Add credit purchase functionality

### **Day 11-14: Analytics & Monitoring**
- [ ] Enhance AnalyticsService with regional tracking
- [ ] Add real-time metrics collection
- [ ] Create analytics dashboard endpoints
- [ ] Add data retention policies

---

## 🧪 TESTING STRATEGY

### **Unit Tests**
**File:** `tests/test_regional_pricing.py`
```python
import pytest
from app.services.regional_detector import RegionalDetector
from app.core.regional_config import RegionalPricing

class TestRegionalPricing:
    
    def test_africa_phone_detection(self):
        detector = RegionalDetector()
        
        # Test Kenya phone numbers
        assert detector.detect_region("+254712345678") == Region.AFRICA
        assert detector.detect_region("254712345678") == Region.AFRICA
        
        # Test Nigeria phone numbers
        assert detector.detect_region("+2348012345678") == Region.AFRICA
        
        # Test Ghana phone numbers
        assert detector.detect_region("+233201234567") == Region.AFRICA
    
    def test_india_phone_detection(self):
        detector = RegionalDetector()
        
        # Test India phone numbers
        assert detector.detect_region("+919876543210") == Region.INDIA
        assert detector.detect_region("919876543210") == Region.INDIA
    
    def test_latam_phone_detection(self):
        detector = RegionalDetector()
        
        # Test Brazil phone numbers
        assert detector.detect_region("+5511987654321") == Region.LATAM
        
        # Test Mexico phone numbers
        assert detector.detect_region("+525512345678") == Region.LATAM
    
    def test_global_fallback(self):
        detector = RegionalDetector()
        
        # Test unknown country codes
        assert detector.detect_region("+1234567890") == Region.GLOBAL
        assert detector.detect_region("invalid") == Region.GLOBAL
    
    def test_market_validated_pricing(self):
        # Test Africa pricing (market-validated)
        assert RegionalPricing.get_pricing("africa", "basic") == 0.025
        assert RegionalPricing.get_pricing("africa", "premium") == 0.040
        
        # Test India pricing (market-validated)
        assert RegionalPricing.get_pricing("india", "basic") == 0.045
        assert RegionalPricing.get_pricing("india", "premium") == 0.075
        
        # Test LATAM pricing (market-validated)
        assert RegionalPricing.get_pricing("latam", "basic") == 0.075
        assert RegionalPricing.get_pricing("latam", "premium") == 0.110
        
        # Test Global pricing (unchanged)
        assert RegionalPricing.get_pricing("global", "basic") == 0.100
        assert RegionalPricing.get_pricing("global", "premium") == 0.150
        
        # Test weighted average (should be around $0.045)
        avg_price = RegionalPricing.get_weighted_average_pricing()
        assert 0.04 < avg_price < 0.05  # Should be around $0.045
    
    def test_pricing_strategies(self):
        # Test Africa strategy
        africa_strategy = RegionalPricing.get_region_strategy("africa")
        assert africa_strategy["pricing_strategy"] == "penetration_pricing"
        assert africa_strategy["break_even_year"] == 3
        assert africa_strategy["target_users"] == 0.70
        
        # Test India strategy
        india_strategy = RegionalPricing.get_region_strategy("india")
        assert india_strategy["pricing_strategy"] == "balanced_growth"
        assert india_strategy["break_even_year"] == 2
        assert india_strategy["target_users"] == 0.20
```

### **Integration Tests**
**File:** `tests/test_regional_integration.py`
```python
import pytest
from app.services.credit_calculator import credit_calculator
from app.services.ai_router import ai_router

class TestRegionalIntegration:
    
    @pytest.mark.asyncio
    async def test_market_validated_credit_calculation(self):
        # Test Africa user (penetration pricing)
        africa_result = await credit_calculator.calculate_regional_credits(
            text="What's the weather like?",
            phone_number="+254712345678",
            provider="claude-sonnet"
        )
        
        assert africa_result["region"] == "africa"
        assert africa_result["regional_price_per_credit"] == 0.025
        assert africa_result["user_tier"] == "basic"
        assert africa_result["pricing_strategy"]["pricing_strategy"] == "penetration_pricing"
        
        # Test India user (balanced growth)
        india_result = await credit_calculator.calculate_regional_credits(
            text="How do I start a business?",
            phone_number="+919876543210",
            provider="gpt-4o"
        )
        
        assert india_result["region"] == "india"
        assert india_result["regional_price_per_credit"] == 0.045
        assert india_result["pricing_strategy"]["pricing_strategy"] == "balanced_growth"
        
        # Test LATAM user (premium positioning)
        latam_result = await credit_calculator.calculate_regional_credits(
            text="What are the best investment strategies?",
            phone_number="+5511987654321",
            provider="claude-sonnet"
        )
        
        assert latam_result["region"] == "latam"
        assert latam_result["regional_price_per_credit"] == 0.075
        assert latam_result["pricing_strategy"]["pricing_strategy"] == "premium_positioning"
    
    @pytest.mark.asyncio
    async def test_regional_ai_routing(self):
        # Test Africa routing (should prefer Claude Sonnet)
        africa_provider = await ai_router.select_optimal_provider(
            query="What crops grow well in Kenya?",
            phone_number="+254712345678"
        )
        
        # Should prefer Claude Sonnet for African users
        assert africa_provider in ["claude-sonnet", "gemini-flash", "gpt-4o"]
        
        # Test India routing (should prefer GPT-4o)
        india_provider = await ai_router.select_optimal_provider(
            query="How do I implement machine learning?",
            phone_number="+919876543210"
        )
        
        # Should prefer GPT-4o for Indian users
        assert india_provider in ["gpt-4o", "claude-sonnet", "gemini-flash"]
```

---

## 📊 MONITORING & VALIDATION

### **Key Metrics to Track**
1. **Regional Distribution:** % of users by region
2. **Pricing Accuracy:** Actual vs expected revenue per region
3. **Provider Performance:** Success rates by region and provider
4. **Cost Optimization:** Average cost per query by region
5. **User Satisfaction:** Response quality by region
6. **Market Adoption:** User growth by region with new pricing

### **Dashboard Metrics**
```python
# Add to admin dashboard
MARKET_VALIDATED_METRICS = {
    "user_distribution": {
        "africa": 0.70,
        "india": 0.20,
        "latam": 0.08,
        "global": 0.02
    },
    "revenue_by_region": {
        "africa": 0.0,  # Will be populated from analytics
        "india": 0.0,
        "latam": 0.0,
        "global": 0.0
    },
    "pricing_strategies": {
        "africa": {"strategy": "penetration_pricing", "break_even": 3},
        "india": {"strategy": "balanced_growth", "break_even": 2},
        "latam": {"strategy": "premium_positioning", "break_even": 1},
        "global": {"strategy": "competitive_pricing", "break_even": 1}
    },
    "provider_performance": {
        "claude-sonnet": {"success_rate": 0.0, "avg_cost": 0.0},
        "gpt-4o": {"success_rate": 0.0, "avg_cost": 0.0},
        "gemini-flash": {"success_rate": 0.0, "avg_cost": 0.0}
    }
}
```

---

## 🚨 ROLLBACK PLAN

### **If Market-Validated Pricing Fails:**
1. **Immediate:** Revert to global pricing ($0.045 per credit average)
2. **Short-term:** Use fallback pricing based on SMS provider
3. **Long-term:** Implement gradual regional rollout with A/B testing

### **If Regional Detection Fails:**
1. **Immediate:** Default to global pricing for all users
2. **Short-term:** Use IP-based region detection as fallback
3. **Long-term:** Implement multiple region detection methods

---

## 📈 SUCCESS CRITERIA

### **Week 1 Success Metrics:**
- [ ] Regional pricing configuration implemented
- [ ] Phone number detection working for all target regions
- [ ] Credit calculator returns market-validated pricing
- [ ] All unit tests passing

### **Week 2 Success Metrics:**
- [ ] Payment processing integrated
- [ ] Analytics tracking regional metrics
- [ ] Admin dashboard shows regional data
- [ ] Integration tests passing

### **Month 1 Success Metrics:**
- [ ] 90% of users correctly routed to regional pricing
- [ ] Average revenue per query: $0.045 (target)
- [ ] User adoption rates by region meeting targets
- [ ] No significant user complaints about pricing

---

*This action plan implements market-validated pricing that reflects real purchasing power and competitive landscape in each target region.*

*Last Updated: December 2024*
*Next Review: Daily during implementation* 