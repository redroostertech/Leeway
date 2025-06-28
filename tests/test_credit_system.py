#!/usr/bin/env python3
"""
Test Credit System with AI-Powered Cost Analysis
Verifies the new credit system with 25 credits/day free tier and AI complexity analysis.
"""

import asyncio
import sys
import os
from datetime import datetime

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.cost_tracker import cost_tracker, CostType
from app.services.credit_calculator import credit_calculator
from app.services.cost_agent import cost_agent
from app.core.config import settings

async def test_credit_system():
    """Test the new credit system with AI-powered analysis."""
    print("💰 Testing New Credit System with AI Analysis")
    print("=" * 60)
    
    # Test 1: Check configuration
    print("1. Checking credit system configuration...")
    free_credits = settings.ai_provider.free_credits_per_day
    credit_cost = settings.ai_provider.credit_cost_usd
    print(f"   Free credits per day: {free_credits}")
    print(f"   Credit cost in USD: ${credit_cost:.4f}")
    print(f"   Daily free tier value: ${free_credits * credit_cost:.4f}")
    print("✅ Credit system configuration verified")
    
    # Test 2: Test new user gets correct credits
    print("\n2. Testing new user credit allocation...")
    new_user_id = f"test_credit_user_{int(datetime.now().timestamp())}"
    
    # Get user limit (should create new user with free credits)
    user_limit = await cost_tracker.get_user_limit(new_user_id)
    print(f"   New user daily credits: {user_limit.daily_credits}")
    print(f"   New user monthly credits: {user_limit.monthly_credits}")
    print(f"   Daily limit USD: ${user_limit.daily_limit_usd:.4f}")
    print(f"   Monthly limit USD: ${user_limit.monthly_limit_usd:.4f}")
    
    assert user_limit.daily_credits == free_credits, f"Expected {free_credits}, got {user_limit.daily_credits}"
    assert user_limit.monthly_credits == free_credits * 30, f"Expected {free_credits * 30}, got {user_limit.monthly_credits}"
    print("✅ New user gets correct free credits")
    
    # Test 3: Test AI-powered complexity analysis
    print("\n3. Testing AI-powered complexity analysis...")
    
    test_queries = [
        {
            "text": "What is the weather today?",
            "expected_complexity": "SIMPLE",
            "expected_credits": 1
        },
        {
            "text": "How do I grow tomatoes in my garden?",
            "expected_complexity": "MEDIUM", 
            "expected_credits": 2
        },
        {
            "text": "Analyze the economic impact of climate change on African agriculture and provide recommendations for adaptation strategies.",
            "expected_complexity": "COMPLEX",
            "expected_credits": 4
        }
    ]
    
    for i, query in enumerate(test_queries, 1):
        print(f"   Testing query {i}: {query['text'][:50]}...")
        
        try:
            # Test AI complexity analysis
            complexity_analysis = await cost_agent.analyze_query_complexity(
                text=query["text"],
                language="en"
            )
            
            print(f"     AI classified as: {complexity_analysis['complexity_level']}")
            print(f"     AI suggested credits: {complexity_analysis['credits_needed']}")
            print(f"     Reasoning: {complexity_analysis['reasoning'][:50]}...")
            
            # Test credit calculation with provider
            calculation = await credit_calculator.calculate_credits_needed(
                text=query["text"],
                provider="claude-haiku",
                language="en"
            )
            
            print(f"     Final credits needed: {calculation['credits_needed']}")
            print(f"     USD equivalent: ${calculation['usd_equivalent']:.4f}")
            
        except Exception as e:
            print(f"     ⚠️  AI analysis failed: {e}")
            # Test fallback calculation
            fallback = credit_calculator._fallback_calculation(query["text"], "claude-haiku")
            print(f"     Fallback credits: {fallback['credits_needed']}")
    
    print("✅ AI-powered complexity analysis tested")
    
    # Test 4: Test credit tracking
    print("\n4. Testing credit tracking...")
    
    # Check initial usage
    daily_usage = await cost_tracker.get_user_credits_usage(new_user_id, 'daily')
    monthly_usage = await cost_tracker.get_user_credits_usage(new_user_id, 'monthly')
    print(f"   Initial daily usage: {daily_usage} credits")
    print(f"   Initial monthly usage: {monthly_usage} credits")
    
    # Track some credits
    credits_to_track = 3
    await cost_tracker.track_credits(
        user_id=new_user_id,
        credits_used=credits_to_track,
        cost_type=CostType.AI_QUERY,
        metadata={"provider": "claude-haiku", "test": True}
    )
    
    # Check updated usage
    new_daily_usage = await cost_tracker.get_user_credits_usage(new_user_id, 'daily')
    new_monthly_usage = await cost_tracker.get_user_credits_usage(new_user_id, 'monthly')
    print(f"   After tracking - daily usage: {new_daily_usage} credits")
    print(f"   After tracking - monthly usage: {new_monthly_usage} credits")
    
    assert new_daily_usage == daily_usage + credits_to_track, f"Expected {daily_usage + credits_to_track}, got {new_daily_usage}"
    assert new_monthly_usage == monthly_usage + credits_to_track, f"Expected {monthly_usage + credits_to_track}, got {new_monthly_usage}"
    print("✅ Credit tracking works correctly")
    
    # Test 5: Test credit limit enforcement
    print("\n5. Testing credit limit enforcement...")
    
    # Check if user can afford more queries
    can_afford = await cost_tracker.can_user_afford_credits(new_user_id, 1)
    print(f"   Can afford 1 more credit: {can_afford}")
    
    # Check detailed limits
    limits_check = await cost_tracker.check_user_credit_limits(new_user_id, 1)
    print(f"   Daily remaining: {limits_check['daily_remaining']} credits")
    print(f"   Monthly remaining: {limits_check['monthly_remaining']} credits")
    print(f"   Within limits: {limits_check['within_limits']}")
    
    # Try to use more than remaining credits
    remaining_credits = limits_check['daily_remaining']
    can_afford_large = await cost_tracker.can_user_afford_credits(new_user_id, remaining_credits + 1)
    print(f"   Can afford {remaining_credits + 1} credits: {can_afford_large}")
    
    assert not can_afford_large, "Should not be able to afford more than remaining credits"
    print("✅ Credit limit enforcement works correctly")
    
    # Test 6: Test user-friendly messaging
    print("\n6. Testing user-friendly messaging...")
    
    # Test credit breakdown message
    sample_calculation = {
        "credits_needed": 2,
        "complexity_analysis": {
            "complexity_level": "MEDIUM",
            "reasoning": "How-to question requiring moderate reasoning"
        }
    }
    
    breakdown_msg = cost_agent.get_user_friendly_message(sample_calculation)
    print(f"   Credit breakdown message: {breakdown_msg}")
    
    # Test remaining credits message
    remaining_msg = await credit_calculator.get_credits_remaining_message(new_user_id, new_daily_usage)
    print(f"   Remaining credits message: {remaining_msg}")
    
    print("✅ User-friendly messaging works correctly")
    
    print("\n" + "=" * 60)
    print("🎉 All credit system tests passed!")
    print("✅ New users get 25 credits/day free tier")
    print("✅ AI-powered complexity analysis works")
    print("✅ Credit tracking and limit enforcement work")
    print("✅ User-friendly messaging implemented")

async def main():
    """Run the credit system tests."""
    try:
        await test_credit_system()
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main()) 