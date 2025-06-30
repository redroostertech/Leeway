#!/usr/bin/env python3
"""
Test script for regional pricing implementation.
Tests the regional detector, pricing, and credit calculation.
"""

import asyncio
import sys
import os

# Add the app directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

from app.services.regional_detector import regional_detector, Region
from app.core.regional_config import RegionalPricing
from app.services.credit_calculator import credit_calculator


async def test_regional_detection():
    """Test regional detection from phone numbers."""
    print("🌍 Testing Regional Detection...")
    
    test_cases = [
        ("+254700123456", "africa"),      # Kenya
        ("+919876543210", "india"),       # India
        ("+5511987654321", "latam"),      # Brazil
        ("+1234567890", "global"),        # US
        ("+442071234567", "global"),      # UK
        ("+254", "africa"),               # Kenya (partial)
        ("", "global"),                   # Empty
        ("invalid", "global"),            # Invalid
    ]
    
    for phone_number, expected_region in test_cases:
        region = regional_detector.detect_region(phone_number)
        region_name = region.value if isinstance(region, Region) else region
        status = "✅" if region_name == expected_region else "❌"
        print(f"  {status} {phone_number} -> {region_name} (expected: {expected_region})")


def test_regional_pricing():
    """Test regional pricing configuration."""
    print("\n💰 Testing Regional Pricing...")
    
    regions = ["africa", "india", "latam", "global"]
    tiers = ["basic", "premium"]
    
    for region in regions:
        print(f"\n  📍 {region.upper()}:")
        for tier in tiers:
            price = RegionalPricing.get_pricing(region, tier)
            currency = RegionalPricing.get_currency(region)
            timezone = RegionalPricing.get_timezone(region)
            sms_provider = RegionalPricing.get_sms_provider(region)
            
            print(f"    {tier}: ${price:.3f} {currency} | {timezone} | {sms_provider}")


async def test_regional_credit_calculation():
    """Test regional credit calculation."""
    print("\n🧮 Testing Regional Credit Calculation...")
    
    test_cases = [
        ("+254700123456", "Hello, how are you?", "claude-sonnet"),  # Africa
        ("+919876543210", "What is the weather?", "gpt-4o"),        # India
        ("+5511987654321", "Tell me a joke", "gemini-flash"),       # LATAM
        ("+1234567890", "Complex analysis needed", "claude-sonnet"), # Global
    ]
    
    for phone_number, message, provider in test_cases:
        try:
            calculation = await credit_calculator.calculate_regional_credits(
                text=message,
                phone_number=phone_number,
                provider=provider,
                language="en"
            )
            
            region = calculation.get("region", "unknown")
            credits = calculation.get("credits_needed", 0)
            cost = calculation.get("final_cost_usd", 0.0)
            tier = calculation.get("user_tier", "unknown")
            
            print(f"  📱 {phone_number} ({region}):")
            print(f"    Message: '{message[:30]}...'")
            print(f"    Provider: {provider}")
            print(f"    Credits: {credits}")
            print(f"    Cost: ${cost:.4f}")
            print(f"    Tier: {tier}")
            print()
            
        except Exception as e:
            print(f"  ❌ Error testing {phone_number}: {e}")


def test_regional_config_methods():
    """Test regional configuration utility methods."""
    print("\n⚙️ Testing Regional Configuration Methods...")
    
    # Test supported regions
    supported_regions = RegionalPricing.get_supported_regions()
    print(f"  Supported regions: {supported_regions}")
    
    # Test cost calculation
    test_costs = [
        ("africa", "basic", 2),
        ("india", "premium", 3),
        ("latam", "basic", 1),
        ("global", "premium", 4),
    ]
    
    for region, tier, credits in test_costs:
        total_cost = RegionalPricing.calculate_cost(region, tier, credits)
        print(f"  {region} {tier} {credits} credits: ${total_cost:.4f}")
    
    # Test tier discount calculation
    for region in ["africa", "india", "latam", "global"]:
        discount = RegionalPricing.get_tier_discount(region, "premium")
        print(f"  {region} premium markup: {discount:.1f}%")


async def main():
    """Run all tests."""
    print("🚀 Regional Pricing Implementation Test")
    print("=" * 50)
    
    # Test regional detection
    await test_regional_detection()
    
    # Test regional pricing
    test_regional_pricing()
    
    # Test regional credit calculation
    await test_regional_credit_calculation()
    
    # Test regional config methods
    test_regional_config_methods()
    
    print("\n✅ Regional pricing implementation test completed!")


if __name__ == "__main__":
    asyncio.run(main()) 