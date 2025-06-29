#!/usr/bin/env python3
"""
Test Free Credits System
Verifies that new users get appropriate free credits and credit purchases work correctly.
"""

import asyncio
import sys
import os
from datetime import datetime

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.cost_tracker import cost_tracker, CostType
from app.core.config import settings

async def test_free_credits_system():
    """Test the free credits system."""
    print("💰 Testing Free Credits System")
    print("=" * 50)
    
    # Test 1: Check configuration
    print("1. Checking free credits configuration...")
    initial_credits = settings.ai_provider.initial_free_credits
    print(f"   Initial free credits: ${initial_credits:.4f}")
    print(f"   This allows ~{int(initial_credits / 0.00010)} queries with Gemini Flash")
    print(f"   This allows ~{int(initial_credits / 0.00060)} queries with Claude Haiku")
    print(f"   This allows ~{int(initial_credits / 0.00078)} queries with GPT-4o-mini")
    print("✅ Free credits configuration verified")
    
    # Test 2: Test new user gets free credits
    print("\n2. Testing new user free credits...")
    new_user_id = "test_free_user_123"
    
    # Get user limit (should create new user with free credits)
    user_limit = await cost_tracker.get_user_limit(new_user_id)
    print(f"   New user daily credits: {user_limit.daily_credits}")
    print(f"   New user monthly credits: {user_limit.monthly_credits}")
    
    assert user_limit.daily_credits == initial_credits, f"Expected {initial_credits}, got {user_limit.daily_credits}"
    assert user_limit.monthly_credits == initial_credits, f"Expected {initial_credits}, got {user_limit.monthly_credits}"
    print("✅ New user gets correct free credits")
    
    # Test 3: Test credit purchase simulation
    print("\n3. Testing credit purchase...")
    purchase_amount = 0.05  # $0.05 purchase
    
    # Simulate purchase by updating limits
    new_daily_credits = user_limit.daily_credits + purchase_amount
    new_monthly_credits = user_limit.monthly_credits + purchase_amount
    
    await cost_tracker.set_user_limit(new_user_id, new_daily_credits, new_monthly_credits, True)
    
    # Verify purchase
    updated_limit = await cost_tracker.get_user_limit(new_user_id)
    print(f"   After purchase - daily credits: {updated_limit.daily_credits}")
    print(f"   After purchase - monthly credits: {updated_limit.monthly_credits}")
    
    expected_daily = initial_credits + purchase_amount
    expected_monthly = initial_credits + purchase_amount
    
    assert updated_limit.daily_credits == expected_daily, f"Expected {expected_daily}, got {updated_limit.daily_credits}"
    assert updated_limit.monthly_credits == expected_monthly, f"Expected {expected_monthly}, got {updated_limit.monthly_credits}"
    print("✅ Credit purchase works correctly")
    
    # Test 4: Test cost tracking with free credits
    print("\n4. Testing cost tracking with free credits...")
    
    # Check if user can afford a query
    can_afford = await cost_tracker.can_user_afford_query(new_user_id, 0.00010)  # Gemini Flash cost
    print(f"   Can afford Gemini Flash query: {can_afford}")
    assert can_afford, "User should be able to afford query with free credits"
    
    # Track a cost
    await cost_tracker.track_cost(
        user_id=new_user_id,
        cost_type=CostType.AI_QUERY,
        amount=0.00010,
        metadata={"provider": "gemini-flash", "test": True}
    )
    
    # Check usage
    daily_usage = await cost_tracker.get_user_usage(new_user_id, 'daily')
    monthly_usage = await cost_tracker.get_user_usage(new_user_id, 'monthly')
    print(f"   Daily usage after query: ${daily_usage:.6f}")
    print(f"   Monthly usage after query: ${monthly_usage:.6f}")
    
    assert daily_usage == 0.00010, f"Expected $0.00010, got ${daily_usage}"
    assert monthly_usage == 0.00010, f"Expected $0.00010, got ${monthly_usage}"
    print("✅ Cost tracking works correctly")
    
    # Test 5: Test limit enforcement
    print("\n5. Testing limit enforcement...")
    
    # Try to use more than free credits
    can_afford_large = await cost_tracker.can_user_afford_query(new_user_id, 0.02)  # $0.02 query
    print(f"   Can afford $0.02 query: {can_afford_large}")
    
    # This should fail because user only has $0.01 free credits + $0.05 purchased = $0.06 total
    # But they've already used $0.00010, so remaining is $0.0599, which is less than $0.02
    expected_can_afford = (updated_limit.daily_credits - daily_usage) >= 0.02
    assert can_afford_large == expected_can_afford, f"Expected {expected_can_afford}, got {can_afford_large}"
    print("✅ Limit enforcement works correctly")
    
    print("\n" + "=" * 50)
    print("🎉 All free credits tests passed!")
    print("✅ New users get appropriate free credits")
    print("✅ Credit purchases work correctly")
    print("✅ Cost tracking and limit enforcement work properly")

async def main():
    """Run the free credits tests."""
    try:
        await test_free_credits_system()
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main()) 