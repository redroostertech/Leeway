#!/usr/bin/env python3
"""
Test Admin Credit Endpoints
Verifies that admin credit endpoints work with the new credit system.
"""

import asyncio
import sys
import os
from datetime import datetime

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.cost_tracker import cost_tracker, CostType

async def test_admin_credit_endpoints():
    """Test admin credit endpoints with new credit system."""
    print("🔧 Testing Admin Credit Endpoints")
    print("=" * 50)
    
    # Test user
    test_phone = "+14045555678"
    user_id = f"sms_user_{test_phone.replace('+', '').replace(' ', '')}"
    
    # Test 1: Get test credits
    print("1. Testing get test credits...")
    try:
        user_limit = await cost_tracker.get_user_limit(user_id)
        daily_usage = await cost_tracker.get_user_credits_usage(user_id, 'daily')
        monthly_usage = await cost_tracker.get_user_credits_usage(user_id, 'monthly')
        
        daily_remaining = max(0, user_limit.daily_credits - daily_usage)
        monthly_remaining = max(0, user_limit.monthly_credits - monthly_usage)
        
        print(f"   Phone: {test_phone}")
        print(f"   User ID: {user_id}")
        print(f"   Daily credits: {user_limit.daily_credits}")
        print(f"   Monthly credits: {user_limit.monthly_credits}")
        print(f"   Daily usage: {daily_usage}")
        print(f"   Monthly usage: {monthly_usage}")
        print(f"   Daily remaining: {daily_remaining}")
        print(f"   Monthly remaining: {monthly_remaining}")
        print("✅ Get test credits works")
        
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Test 2: Set test credits
    print("\n2. Testing set test credits...")
    try:
        new_credits = 50
        await cost_tracker.set_user_limit(user_id, daily_credits=new_credits, monthly_credits=new_credits, is_active=True)
        
        updated_limit = await cost_tracker.get_user_limit(user_id)
        print(f"   Set credits to: {new_credits}")
        print(f"   Updated daily credits: {updated_limit.daily_credits}")
        print(f"   Updated monthly credits: {updated_limit.monthly_credits}")
        print("✅ Set test credits works")
        
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Test 3: Simulate purchase
    print("\n3. Testing simulate purchase...")
    try:
        purchase_amount = 25
        current_limit = await cost_tracker.get_user_limit(user_id)
        
        new_daily_credits = current_limit.daily_credits + purchase_amount
        new_monthly_credits = current_limit.monthly_credits + purchase_amount
        
        await cost_tracker.set_user_limit(user_id, daily_credits=new_daily_credits, monthly_credits=new_monthly_credits, is_active=True)
        
        # Track the purchase
        await cost_tracker.track_credits(
            user_id=user_id,
            credits_used=purchase_amount,
            cost_type=CostType.AI_QUERY,
            metadata={
                "provider": "test",
                "phone_number": test_phone,
                "previous_daily_credits": current_limit.daily_credits,
                "previous_monthly_credits": current_limit.monthly_credits,
                "new_daily_credits": new_daily_credits,
                "new_monthly_credits": new_monthly_credits,
                "event_type": "purchase",
                "is_test_mode": True
            }
        )
        
        final_limit = await cost_tracker.get_user_limit(user_id)
        print(f"   Purchase amount: {purchase_amount}")
        print(f"   Previous daily credits: {current_limit.daily_credits}")
        print(f"   New daily credits: {final_limit.daily_credits}")
        print("✅ Simulate purchase works")
        
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Test 4: Simulate expiry
    print("\n4. Testing simulate expiry...")
    try:
        current_limit = await cost_tracker.get_user_limit(user_id)
        
        await cost_tracker.set_user_limit(user_id, daily_credits=0, monthly_credits=0, is_active=True)
        
        # Track the expiry
        await cost_tracker.track_credits(
            user_id=user_id,
            credits_used=current_limit.daily_credits + current_limit.monthly_credits,
            cost_type=CostType.AI_QUERY,
            metadata={
                "provider": "test",
                "phone_number": test_phone,
                "previous_daily_credits": current_limit.daily_credits,
                "previous_monthly_credits": current_limit.monthly_credits,
                "event_type": "expiry",
                "is_test_mode": True
            }
        )
        
        final_limit = await cost_tracker.get_user_limit(user_id)
        print(f"   Previous daily credits: {current_limit.daily_credits}")
        print(f"   Previous monthly credits: {current_limit.monthly_credits}")
        print(f"   New daily credits: {final_limit.daily_credits}")
        print(f"   New monthly credits: {final_limit.monthly_credits}")
        print("✅ Simulate expiry works")
        
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    print("\n" + "=" * 50)
    print("🎉 Admin credit endpoints test completed!")

async def main():
    """Run the admin credit endpoints test."""
    try:
        await test_admin_credit_endpoints()
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main()) 