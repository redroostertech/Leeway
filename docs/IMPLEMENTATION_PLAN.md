# 🚀 Implementation Plan: Aligning Codebase with Pricing Strategy

This document outlines the comprehensive implementation plan to align the codebase with our finalized pricing strategy, including regional pricing, AI routing optimization, and all technical requirements.

---

## 📋 Current State Analysis

### **Existing Infrastructure:**
✅ **AI Router:** Basic provider selection and health monitoring
✅ **Credit Calculator:** AI-powered complexity analysis
✅ **Cost Agent:** Configurable pricing model
✅ **SMS Gateway:** Multi-provider support (Africa's Talking, Twilio)
✅ **Message Classifier:** AI-powered message classification
✅ **Language Service:** Multi-language support

### **Missing Components:**
❌ **Regional Pricing Logic:** No phone number region detection
❌ **Regional Pricing Configuration:** No regional pricing tables
❌ **Payment Processing:** No payment integration
❌ **Usage Analytics:** No comprehensive tracking
❌ **Provider Fallback Logic:** Basic fallback only

---

## 🎯 Phase 1: Regional Pricing Implementation (Week 1-2)

### **1.1 Phone Number Region Detection Service**

**File:** `app/services/regional_detector.py`
```python
import phonenumbers
from typing import Dict, Any, Optional
from enum import Enum

class Region(str, Enum):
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
        
        # India
        "IN": Region.INDIA,
        
        # LATAM
        "BR": Region.LATAM, "MX": Region.LATAM, "CO": Region.LATAM,
        "AR": Region.LATAM, "PE": Region.LATAM, "CL": Region.LATAM,
        "VE": Region.LATAM, "EC": Region.LATAM, "BO": Region.LATAM,
        
        # Default to global for others
    }
    
    def detect_region(self, phone_number: str) -> Region:
        """Detect region from phone number."""
        try:
            parsed = phonenumbers.parse(phone_number)
            country_code = phonenumbers.region_code_for_number(parsed)
            return self.REGION_MAPPING.get(country_code, Region.GLOBAL)
        except Exception:
            return Region.GLOBAL
    
    def get_region_info(self, region: Region) -> Dict[str, Any]:
        """Get region information and pricing."""
        return {
            "region": region,
            "pricing": REGIONAL_PRICING[region],
            "currency": self._get_region_currency(region),
            "timezone": self._get_region_timezone(region)
        }
```

### **1.2 Regional Pricing Configuration**

**File:** `app/core/regional_config.py`
```python
from typing import Dict, Any
from dataclasses import dataclass

@dataclass
class RegionalPricing:
    """Regional pricing configuration."""
    
    # PROFITABLE MODEL from pricing strategy
    REGIONAL_PRICING = {
        'africa': {
            'basic': 0.050,
            'premium': 0.080,
            'currency': 'USD',
            'sms_provider': 'africas_talking',
            'timezone': 'Africa/Nairobi'
        },
        'india': {
            'basic': 0.060,
            'premium': 0.100,
            'currency': 'USD',
            'sms_provider': 'twilio',
            'timezone': 'Asia/Kolkata'
        },
        'latam': {
            'basic': 0.080,
            'premium': 0.120,
            'currency': 'USD',
            'sms_provider': 'twilio',
            'timezone': 'America/Sao_Paulo'
        },
        'global': {
            'basic': 0.100,
            'premium': 0.150,
            'currency': 'USD',
            'sms_provider': 'twilio',
            'timezone': 'UTC'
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
```

### **1.3 Enhanced Credit Calculator**

**File:** `app/services/credit_calculator.py` (Update)
```python
# Add to existing CreditCalculator class

from app.services.regional_detector import RegionalDetector
from app.core.regional_config import RegionalPricing

class CreditCalculator:
    def __init__(self):
        self.settings = settings.ai_provider
        self.regional_detector = RegionalDetector()
    
    async def calculate_regional_credits(
        self, 
        text: str, 
        phone_number: str,
        provider: str, 
        language: str = "en",
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Calculate credits with regional pricing."""
        
        # Detect region
        region = self.regional_detector.detect_region(phone_number)
        region_info = self.regional_detector.get_region_info(region)
        
        # Get base credit calculation
        base_calculation = await self.calculate_credits_needed(
            text=text,
            provider=provider,
            language=language,
            context=context
        )
        
        # Apply regional pricing
        user_tier = self._determine_user_tier(phone_number)  # basic/premium
        regional_price = RegionalPricing.get_pricing(region, user_tier)
        
        # Calculate final cost
        final_cost = base_calculation["credits_needed"] * regional_price
        
        return {
            **base_calculation,
            "region": region,
            "regional_price_per_credit": regional_price,
            "final_cost_usd": final_cost,
            "user_tier": user_tier,
            "region_info": region_info
        }
    
    def _determine_user_tier(self, phone_number: str) -> str:
        """Determine user tier (basic/premium) based on usage patterns."""
        # TODO: Implement user tier logic based on usage history
        # For now, default to basic tier
        return "basic"
```

---

## 🎯 Phase 2: AI Routing Optimization (Week 2-3)

### **2.1 Enhanced AI Router with Regional Optimization**

**File:** `app/services/ai_router.py` (Update)
```python
# Add to existing AIRouter class

from app.services.regional_detector import RegionalDetector
from app.core.regional_config import RegionalPricing

class AIRouter:
    def __init__(self):
        # ... existing initialization ...
        self.regional_detector = RegionalDetector()
    
    async def select_optimal_provider(
        self, 
        query: str, 
        phone_number: str = None, 
        context: Dict[str, Any] = None
    ) -> str:
        """Select optimal provider considering region and cost."""
        
        # Get region information
        region = self.regional_detector.detect_region(phone_number) if phone_number else "global"
        region_info = self.regional_detector.get_region_info(region)
        
        # Get query classification
        query_type = await self.classifier.classify_query(query, phone_number)
        
        # Get healthy providers
        healthy_providers = self._get_healthy_providers()
        
        # Regional provider selection logic
        if region == "africa":
            # Prefer Claude Sonnet for African users (better local knowledge)
            if "claude-sonnet" in healthy_providers:
                return "claude-sonnet"
        
        elif region == "india":
            # Prefer GPT-4o for Indian users (better English/technical)
            if "gpt-4o" in healthy_providers:
                return "gpt-4o"
        
        # Fallback to cost-optimized selection
        return await self._select_cost_optimized_provider(
            query_type, healthy_providers, region_info
        )
    
    async def _select_cost_optimized_provider(
        self, 
        query_type: str, 
        healthy_providers: List[str],
        region_info: Dict[str, Any]
    ) -> str:
        """Select provider based on cost optimization."""
        
        # Cost-based provider ranking
        provider_costs = {
            "gemini-flash": 0.00005625,  # Cheapest
            "claude-sonnet": 0.0027,     # Medium
            "gpt-4o": 0.00225            # Most expensive
        }
        
        # Filter by query type requirements
        suitable_providers = []
        for provider in healthy_providers:
            if self._is_provider_suitable(query_type, provider):
                suitable_providers.append(provider)
        
        if not suitable_providers:
            suitable_providers = healthy_providers
        
        # Return cheapest suitable provider
        return min(suitable_providers, key=lambda p: provider_costs.get(p, float('inf')))
    
    def _is_provider_suitable(self, query_type: str, provider: str) -> bool:
        """Check if provider is suitable for query type."""
        if query_type == "multilingual":
            return provider in ["claude-sonnet", "gpt-4o"]
        elif query_type == "complex_analysis":
            return provider in ["gpt-4o", "claude-sonnet"]
        else:
            return True  # All providers suitable for simple queries
```

### **2.2 Enhanced Provider Health Monitoring**

**File:** `app/services/provider_health.py` (New)
```python
from typing import Dict, Any, List
from datetime import datetime, timedelta
import asyncio

class ProviderHealthMonitor:
    """Enhanced provider health monitoring with regional performance tracking."""
    
    def __init__(self):
        self.health_data = {}
        self.regional_performance = {}
        self.cost_tracking = {}
    
    async def record_query_result(
        self, 
        provider: str, 
        region: str, 
        success: bool, 
        cost: float, 
        latency: float,
        query_type: str
    ):
        """Record query result for health monitoring."""
        
        if provider not in self.health_data:
            self.health_data[provider] = {
                "success_count": 0,
                "failure_count": 0,
                "total_cost": 0.0,
                "total_latency": 0.0,
                "last_success": None,
                "last_failure": None
            }
        
        if region not in self.regional_performance:
            self.regional_performance[region] = {}
        
        if provider not in self.regional_performance[region]:
            self.regional_performance[region][provider] = {
                "success_count": 0,
                "failure_count": 0,
                "avg_cost": 0.0,
                "avg_latency": 0.0
            }
        
        # Update global stats
        if success:
            self.health_data[provider]["success_count"] += 1
            self.health_data[provider]["last_success"] = datetime.now()
            self.regional_performance[region][provider]["success_count"] += 1
        else:
            self.health_data[provider]["failure_count"] += 1
            self.health_data[provider]["last_failure"] = datetime.now()
            self.regional_performance[region][provider]["failure_count"] += 1
        
        # Update cost and latency
        self.health_data[provider]["total_cost"] += cost
        self.health_data[provider]["total_latency"] += latency
        
        # Update regional averages
        regional_stats = self.regional_performance[region][provider]
        total_queries = regional_stats["success_count"] + regional_stats["failure_count"]
        regional_stats["avg_cost"] = (
            (regional_stats["avg_cost"] * (total_queries - 1) + cost) / total_queries
        )
        regional_stats["avg_latency"] = (
            (regional_stats["avg_latency"] * (total_queries - 1) + latency) / total_queries
        )
    
    def get_provider_health_score(self, provider: str, region: str = None) -> float:
        """Get health score for provider (0.0 to 1.0)."""
        
        if provider not in self.health_data:
            return 1.0  # New provider, assume healthy
        
        if region and region in self.regional_performance:
            if provider in self.regional_performance[region]:
                regional_stats = self.regional_performance[region][provider]
                total = regional_stats["success_count"] + regional_stats["failure_count"]
                if total > 0:
                    return regional_stats["success_count"] / total
        
        # Global health score
        global_stats = self.health_data[provider]
        total = global_stats["success_count"] + global_stats["failure_count"]
        if total == 0:
            return 1.0
        
        return global_stats["success_count"] / total
    
    def get_optimal_provider_for_region(self, region: str, query_type: str) -> str:
        """Get optimal provider for region and query type."""
        
        if region not in self.regional_performance:
            return "claude-sonnet"  # Default
        
        providers = list(self.regional_performance[region].keys())
        if not providers:
            return "claude-sonnet"
        
        # Score providers based on health, cost, and latency
        provider_scores = {}
        for provider in providers:
            health_score = self.get_provider_health_score(provider, region)
            avg_cost = self.regional_performance[region][provider]["avg_cost"]
            avg_latency = self.regional_performance[region][provider]["avg_latency"]
            
            # Calculate composite score (higher is better)
            cost_score = 1.0 / (avg_cost + 0.001)  # Avoid division by zero
            latency_score = 1.0 / (avg_latency + 1.0)  # Avoid division by zero
            
            composite_score = (
                health_score * 0.5 +      # 50% weight on health
                cost_score * 0.3 +        # 30% weight on cost
                latency_score * 0.2       # 20% weight on latency
            )
            
            provider_scores[provider] = composite_score
        
        return max(provider_scores, key=provider_scores.get)
```

---

## 🎯 Phase 3: Payment Processing Integration (Week 3-4)

### **3.1 Payment Service**

**File:** `app/services/payment_service.py` (New)
```python
import stripe
from typing import Dict, Any, Optional
from app.core.config import settings

class PaymentService:
    """Payment processing service with regional support."""
    
    def __init__(self):
        self.stripe = stripe
        self.stripe.api_key = settings.payment.stripe_secret_key
    
    async def create_payment_intent(
        self, 
        amount: float, 
        currency: str, 
        phone_number: str,
        region: str,
        credits: int
    ) -> Dict[str, Any]:
        """Create payment intent for credit purchase."""
        
        try:
            intent = self.stripe.PaymentIntent.create(
                amount=int(amount * 100),  # Convert to cents
                currency=currency.lower(),
                metadata={
                    "phone_number": phone_number,
                    "region": region,
                    "credits": credits,
                    "service": "sms_ai_chat"
                }
            )
            
            return {
                "success": True,
                "payment_intent_id": intent.id,
                "client_secret": intent.client_secret,
                "amount": amount,
                "currency": currency
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    async def process_webhook(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """Process payment webhook events."""
        
        try:
            event = self.stripe.Webhook.construct_event(
                event_data,
                settings.payment.stripe_webhook_secret,
                settings.payment.stripe_webhook_tolerance
            )
            
            if event.type == "payment_intent.succeeded":
                return await self._handle_payment_success(event.data.object)
            elif event.type == "payment_intent.payment_failed":
                return await self._handle_payment_failure(event.data.object)
            
            return {"success": True, "event_processed": event.type}
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def _handle_payment_success(self, payment_intent: Dict[str, Any]) -> Dict[str, Any]:
        """Handle successful payment."""
        
        metadata = payment_intent.get("metadata", {})
        phone_number = metadata.get("phone_number")
        credits = int(metadata.get("credits", 0))
        
        if phone_number and credits > 0:
            # Add credits to user account
            from app.services.cost_tracker import cost_tracker
            user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
            await cost_tracker.add_credits(user_id, credits)
            
            return {
                "success": True,
                "credits_added": credits,
                "phone_number": phone_number
            }
        
        return {"success": False, "error": "Invalid payment metadata"}
```

### **3.2 Payment Configuration**

**File:** `app/core/config.py` (Add to existing)
```python
class PaymentSettings(BaseSettings):
    """Payment processing configuration."""
    
    # Stripe configuration
    stripe_secret_key: Optional[str] = Field(None, env="STRIPE_SECRET_KEY")
    stripe_publishable_key: Optional[str] = Field(None, env="STRIPE_PUBLISHABLE_KEY")
    stripe_webhook_secret: Optional[str] = Field(None, env="STRIPE_WEBHOOK_SECRET")
    stripe_webhook_tolerance: int = Field(300, env="STRIPE_WEBHOOK_TOLERANCE")
    
    # PayPal configuration (future)
    paypal_client_id: Optional[str] = Field(None, env="PAYPAL_CLIENT_ID")
    paypal_client_secret: Optional[str] = Field(None, env="PAYPAL_CLIENT_SECRET")
    
    # Regional payment methods
    africa_payment_methods: List[str] = Field(
        ["stripe", "mpesa"], 
        env="AFRICA_PAYMENT_METHODS"
    )
    india_payment_methods: List[str] = Field(
        ["stripe", "upi"], 
        env="INDIA_PAYMENT_METHODS"
    )
    latam_payment_methods: List[str] = Field(
        ["stripe", "pix"], 
        env="LATAM_PAYMENT_METHODS"
    )
```

---

## 🎯 Phase 4: Usage Analytics & Tracking (Week 4)

### **4.1 Enhanced Analytics Service**

**File:** `app/services/analytics_service.py` (Update)
```python
# Add to existing AnalyticsService class

class AnalyticsService:
    async def track_regional_query(
        self,
        user_id: str,
        phone_number: str,
        region: str,
        query_type: str,
        ai_provider: str,
        credits_used: float,
        cost_usd: float,
        success: bool,
        response_time_ms: float
    ):
        """Track regional query analytics."""
        
        analytics_data = {
            "user_id": user_id,
            "phone_number": phone_number,
            "region": region,
            "query_type": query_type,
            "ai_provider": ai_provider,
            "credits_used": credits_used,
            "cost_usd": cost_usd,
            "success": success,
            "response_time_ms": response_time_ms,
            "timestamp": datetime.now(timezone.utc),
            "date": datetime.now(timezone.utc).date().isoformat()
        }
        
        # Store in analytics database
        await self._store_analytics(analytics_data)
        
        # Update real-time metrics
        await self._update_realtime_metrics(analytics_data)
    
    async def get_regional_analytics(
        self, 
        region: str = None, 
        date_from: str = None, 
        date_to: str = None
    ) -> Dict[str, Any]:
        """Get regional analytics data."""
        
        query = {}
        if region:
            query["region"] = region
        if date_from:
            query["date"] = {"$gte": date_from}
        if date_to:
            query["date"] = query.get("date", {})
            query["date"]["$lte"] = date_to
        
        pipeline = [
            {"$match": query},
            {"$group": {
                "_id": {
                    "region": "$region",
                    "date": "$date",
                    "ai_provider": "$ai_provider"
                },
                "total_queries": {"$sum": 1},
                "total_credits": {"$sum": "$credits_used"},
                "total_cost": {"$sum": "$cost_usd"},
                "avg_response_time": {"$avg": "$response_time_ms"},
                "success_rate": {"$avg": {"$cond": ["$success", 1, 0]}}
            }},
            {"$sort": {"_id.date": -1}}
        ]
        
        results = await self.analytics_collection.aggregate(pipeline).to_list(length=None)
        
        return {
            "success": True,
            "data": results,
            "summary": self._calculate_summary(results)
        }
    
    def _calculate_summary(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate summary statistics."""
        
        if not results:
            return {}
        
        total_queries = sum(r["total_queries"] for r in results)
        total_credits = sum(r["total_credits"] for r in results)
        total_cost = sum(r["total_cost"] for r in results)
        avg_response_time = sum(r["avg_response_time"] for r in results) / len(results)
        avg_success_rate = sum(r["success_rate"] for r in results) / len(results)
        
        return {
            "total_queries": total_queries,
            "total_credits": total_credits,
            "total_cost_usd": total_cost,
            "avg_response_time_ms": avg_response_time,
            "avg_success_rate": avg_success_rate
        }
```

---

## 🎯 Phase 5: Integration & Testing (Week 5-6)

### **5.1 Update Webhook Handlers**

**File:** `app/api/webhooks.py` (Update)
```python
# Update existing webhook handlers to use regional pricing

@router.post("/sms/at", response_class=PlainTextResponse)
async def africas_talking_webhook(request: Request, background_tasks: BackgroundTasks):
    # ... existing code ...
    
    # Update credit calculation to use regional pricing
    credit_calc = await credit_calculator.calculate_regional_credits(
        text=message_content,
        phone_number=phone_number,
        provider="claude-sonnet",
        language=language_analysis["detected_language"]
    )
    credits_needed = credit_calc["credits_needed"]
    final_cost = credit_calc["final_cost_usd"]
    
    # ... rest of existing code ...
```

### **5.2 Update Queue Processor**

**File:** `app/services/queue_processor.py` (Update)
```python
# Update existing queue processor to use regional routing

class QueueProcessor:
    async def process_ai_request(self, request: AIProcessingRequest):
        # ... existing code ...
        
        # Use regional AI routing
        region = self.regional_detector.detect_region(request.phone_number)
        optimal_provider = self.provider_health.get_optimal_provider_for_region(
            region, 
            request.classification_result.get("query_type", "general")
        )
        
        # Process with optimal provider
        response = await ai_router.process_with_regional_optimization(
            query=request.normalized_message,
            user_id=request.user_id,
            phone_number=request.phone_number,
            region=region,
            preferred_provider=optimal_provider
        )
        
        # Track analytics
        await analytics_service.track_regional_query(
            user_id=request.user_id,
            phone_number=request.phone_number,
            region=region,
            query_type=request.classification_result.get("query_type", "general"),
            ai_provider=response.provider,
            credits_used=response.cost,
            cost_usd=response.cost,
            success=not bool(response.error),
            response_time_ms=response.latency_ms
        )
        
        # ... rest of existing code ...
```

---

## 🎯 Phase 6: Configuration & Environment Setup (Week 6)

### **6.1 Environment Variables**

**File:** `.env.example` (Update)
```bash
# Regional Pricing Configuration
REGIONAL_PRICING_ENABLED=true
DEFAULT_REGION=global

# Payment Processing
STRIPE_SECRET_KEY=sk_test_...
STRIPE_PUBLISHABLE_KEY=pk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
STRIPE_WEBHOOK_TOLERANCE=300

# Regional Payment Methods
AFRICA_PAYMENT_METHODS=stripe,mpesa
INDIA_PAYMENT_METHODS=stripe,upi
LATAM_PAYMENT_METHODS=stripe,pix

# Analytics
ANALYTICS_ENABLED=true
ANALYTICS_RETENTION_DAYS=90

# Provider Health Monitoring
HEALTH_MONITORING_ENABLED=true
HEALTH_CHECK_INTERVAL=300
```

### **6.2 Database Migrations**

**File:** `scripts/migrations/add_regional_analytics.py`
```python
"""Database migration for regional analytics."""

async def migrate_regional_analytics():
    """Add regional analytics collections and indexes."""
    
    # Create analytics collection
    analytics_collection = db.analytics
    
    # Create indexes
    await analytics_collection.create_index([
        ("region", 1),
        ("date", -1)
    ])
    
    await analytics_collection.create_index([
        ("user_id", 1),
        ("timestamp", -1)
    ])
    
    await analytics_collection.create_index([
        ("ai_provider", 1),
        ("region", 1),
        ("date", -1)
    ])
    
    print("✅ Regional analytics indexes created")
```

---

## 🎯 Implementation Checklist

### **Week 1: Regional Pricing Foundation**
- [ ] Create `RegionalDetector` service
- [ ] Create `RegionalPricing` configuration
- [ ] Update `CreditCalculator` with regional pricing
- [ ] Add phone number parsing library (`phonenumbers`)

### **Week 2: AI Routing Optimization**
- [ ] Enhance `AIRouter` with regional optimization
- [ ] Create `ProviderHealthMonitor` service
- [ ] Update provider selection logic
- [ ] Add regional performance tracking

### **Week 3: Payment Processing**
- [ ] Create `PaymentService` with Stripe integration
- [ ] Add payment configuration to settings
- [ ] Create payment webhook handlers
- [ ] Add credit purchase functionality

### **Week 4: Analytics & Tracking**
- [ ] Enhance `AnalyticsService` with regional tracking
- [ ] Add real-time metrics collection
- [ ] Create analytics dashboard endpoints
- [ ] Add data retention policies

### **Week 5: Integration**
- [ ] Update webhook handlers with regional pricing
- [ ] Update queue processor with regional routing
- [ ] Integrate payment processing
- [ ] Add comprehensive error handling

### **Week 6: Testing & Deployment**
- [ ] Create comprehensive test suite
- [ ] Update environment configuration
- [ ] Create database migrations
- [ ] Deploy and monitor

---

## 🚨 Risk Mitigation

### **Technical Risks:**
- **Phone Number Parsing:** Use robust `phonenumbers` library with fallbacks
- **Payment Processing:** Implement comprehensive error handling and webhook verification
- **Regional Routing:** Maintain fallback to global providers if regional optimization fails

### **Business Risks:**
- **Pricing Accuracy:** Implement extensive testing with real phone numbers
- **Payment Security:** Use Stripe's secure payment processing
- **Data Privacy:** Ensure regional data compliance (GDPR, etc.)

### **Operational Risks:**
- **Provider Failures:** Maintain multiple provider fallbacks
- **Cost Overruns:** Implement real-time cost monitoring and alerts
- **Performance Issues:** Monitor response times and optimize routing

---

*This implementation plan provides a comprehensive roadmap to align the codebase with our pricing strategy, ensuring regional pricing, optimized AI routing, and robust payment processing.*

*Last Updated: December 2024*
*Next Review: January 2025* 