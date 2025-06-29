#!/usr/bin/env python3
"""
Test script for user API endpoints.
Tests user-facing endpoints for SMS and cost history.
"""

import asyncio
import aiohttp
import json
from datetime import datetime, timedelta

# Configuration
BASE_URL = "http://localhost:1738"  # Development server port
TEST_USER_ID = "+254712345678"  # Test phone number as user ID

# Test data
test_sms_data = {
    "user_id": TEST_USER_ID,
    "phone_number": TEST_USER_ID,
    "message": "Test message from user endpoint test",
    "direction": "outbound",
    "status": "sent",
    "provider": "africas_talking",
    "provider_message_id": f"test_msg_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
    "created_at": datetime.now().isoformat()
}

test_cost_data = {
    "user_id": TEST_USER_ID,
    "event_type": "ai_query",
    "amount": 0.05,
    "provider": "gemini-flash",
    "metadata": {"tokens": 100, "query_type": "test"},
    "timestamp": datetime.now().isoformat()
}

async def test_user_authentication():
    """Test user authentication with different methods."""
    print("\n=== Testing User Authentication ===")
    
    async with aiohttp.ClientSession() as session:
        # Test 1: No authentication (should fail)
        print("1. Testing no authentication...")
        try:
            async with session.get(f"{BASE_URL}/user/api/sms-messages") as response:
                if response.status == 401:
                    print("✅ Correctly rejected request without authentication")
                else:
                    print(f"❌ Expected 401, got {response.status}")
        except Exception as e:
            print(f"❌ Request failed: {e}")
        
        # Test 2: Phone number header authentication
        print("2. Testing phone number header authentication...")
        headers = {"X-Phone-Number": TEST_USER_ID}
        try:
            async with session.get(f"{BASE_URL}/user/api/sms-messages", headers=headers) as response:
                if response.status == 200:
                    print("✅ Phone number authentication successful")
                else:
                    print(f"❌ Phone number auth failed: {response.status}")
                    text = await response.text()
                    print(f"Response: {text}")
        except Exception as e:
            print(f"❌ Request failed: {e}")
        
        # Test 3: User ID header authentication
        print("3. Testing user ID header authentication...")
        headers = {"X-User-ID": TEST_USER_ID}
        try:
            async with session.get(f"{BASE_URL}/user/api/sms-messages", headers=headers) as response:
                if response.status == 200:
                    print("✅ User ID authentication successful")
                else:
                    print(f"❌ User ID auth failed: {response.status}")
                    text = await response.text()
                    print(f"Response: {text}")
        except Exception as e:
            print(f"❌ Request failed: {e}")

async def test_sms_messages_endpoints():
    """Test SMS messages endpoints."""
    print("\n=== Testing SMS Messages Endpoints ===")
    
    headers = {"X-User-ID": TEST_USER_ID}
    
    async with aiohttp.ClientSession() as session:
        # Test 1: List SMS messages
        print("1. Testing list SMS messages...")
        try:
            async with session.get(f"{BASE_URL}/user/api/sms-messages", headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    print(f"✅ List SMS messages successful")
                    print(f"   Total messages: {data.get('total', 0)}")
                    print(f"   Returned: {len(data.get('data', []))}")
                else:
                    print(f"❌ List SMS messages failed: {response.status}")
                    text = await response.text()
                    print(f"Response: {text}")
        except Exception as e:
            print(f"❌ Request failed: {e}")
        
        # Test 2: List SMS messages with filters
        print("2. Testing list SMS messages with filters...")
        params = {
            "limit": 5,
            "direction": "outbound",
            "status": "sent"
        }
        try:
            async with session.get(f"{BASE_URL}/user/api/sms-messages", headers=headers, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    print(f"✅ Filtered SMS messages successful")
                    print(f"   Total: {data.get('total', 0)}")
                    print(f"   Returned: {len(data.get('data', []))}")
                else:
                    print(f"❌ Filtered SMS messages failed: {response.status}")
        except Exception as e:
            print(f"❌ Request failed: {e}")
        
        # Test 3: Get specific SMS message (will likely fail if no messages exist)
        print("3. Testing get specific SMS message...")
        try:
            async with session.get(f"{BASE_URL}/user/api/sms-messages/test_message_123", headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    print(f"✅ Get SMS message successful")
                    print(f"   Message ID: {data.get('data', {}).get('provider_message_id')}")
                elif response.status == 404:
                    print("✅ Correctly returned 404 for non-existent message")
                else:
                    print(f"❌ Get SMS message failed: {response.status}")
        except Exception as e:
            print(f"❌ Request failed: {e}")

async def test_cost_events_endpoints():
    """Test cost events endpoints."""
    print("\n=== Testing Cost Events Endpoints ===")
    
    headers = {"X-User-ID": TEST_USER_ID}
    
    async with aiohttp.ClientSession() as session:
        # Test 1: List cost events
        print("1. Testing list cost events...")
        try:
            async with session.get(f"{BASE_URL}/user/api/cost-events", headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    print(f"✅ List cost events successful")
                    print(f"   Total events: {data.get('total', 0)}")
                    print(f"   Returned: {len(data.get('data', []))}")
                else:
                    print(f"❌ List cost events failed: {response.status}")
                    text = await response.text()
                    print(f"Response: {text}")
        except Exception as e:
            print(f"❌ Request failed: {e}")
        
        # Test 2: List cost events with filters
        print("2. Testing list cost events with filters...")
        params = {
            "limit": 10,
            "event_type": "ai_query"
        }
        try:
            async with session.get(f"{BASE_URL}/user/api/cost-events", headers=headers, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    print(f"✅ Filtered cost events successful")
                    print(f"   Total: {data.get('total', 0)}")
                    print(f"   Returned: {len(data.get('data', []))}")
                else:
                    print(f"❌ Filtered cost events failed: {response.status}")
        except Exception as e:
            print(f"❌ Request failed: {e}")

async def test_cost_summary_endpoint():
    """Test cost summary endpoint."""
    print("\n=== Testing Cost Summary Endpoint ===")
    
    headers = {"X-User-ID": TEST_USER_ID}
    
    async with aiohttp.ClientSession() as session:
        # Test 1: Get daily cost summary
        print("1. Testing daily cost summary...")
        try:
            async with session.get(f"{BASE_URL}/user/api/cost-summary?period=daily", headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    print(f"✅ Daily cost summary successful")
                    summary = data.get('data', {})
                    print(f"   Period: {summary.get('period')}")
                    print(f"   Total usage: ${summary.get('total_usage', 0):.4f}")
                    print(f"   Daily limit: ${summary.get('daily_limit', 0):.2f}")
                    print(f"   Monthly limit: ${summary.get('monthly_limit', 0):.2f}")
                    print(f"   Daily credits: {summary.get('daily_credits', 0)}")
                    print(f"   Monthly credits: {summary.get('monthly_credits', 0)}")
                    print(f"   Breakdown items: {len(summary.get('breakdown', []))}")
                else:
                    print(f"❌ Daily cost summary failed: {response.status}")
                    text = await response.text()
                    print(f"Response: {text}")
        except Exception as e:
            print(f"❌ Request failed: {e}")
        
        # Test 2: Get monthly cost summary
        print("2. Testing monthly cost summary...")
        try:
            async with session.get(f"{BASE_URL}/user/api/cost-summary?period=monthly", headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    print(f"✅ Monthly cost summary successful")
                    summary = data.get('data', {})
                    print(f"   Period: {summary.get('period')}")
                    print(f"   Total usage: ${summary.get('total_usage', 0):.4f}")
                else:
                    print(f"❌ Monthly cost summary failed: {response.status}")
        except Exception as e:
            print(f"❌ Request failed: {e}")

async def test_pagination():
    """Test pagination functionality."""
    print("\n=== Testing Pagination ===")
    
    headers = {"X-User-ID": TEST_USER_ID}
    
    async with aiohttp.ClientSession() as session:
        # Test pagination for SMS messages
        print("1. Testing SMS messages pagination...")
        params = {"skip": 0, "limit": 5}
        try:
            async with session.get(f"{BASE_URL}/user/api/sms-messages", headers=headers, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    print(f"✅ SMS pagination successful")
                    print(f"   Skip: {data.get('skip')}")
                    print(f"   Limit: {data.get('limit')}")
                    print(f"   Total: {data.get('total')}")
                    print(f"   Returned: {len(data.get('data', []))}")
                else:
                    print(f"❌ SMS pagination failed: {response.status}")
        except Exception as e:
            print(f"❌ Request failed: {e}")
        
        # Test pagination for cost events
        print("2. Testing cost events pagination...")
        params = {"skip": 0, "limit": 3}
        try:
            async with session.get(f"{BASE_URL}/user/api/cost-events", headers=headers, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    print(f"✅ Cost events pagination successful")
                    print(f"   Skip: {data.get('skip')}")
                    print(f"   Limit: {data.get('limit')}")
                    print(f"   Total: {data.get('total')}")
                    print(f"   Returned: {len(data.get('data', []))}")
                else:
                    print(f"❌ Cost events pagination failed: {response.status}")
        except Exception as e:
            print(f"❌ Request failed: {e}")

async def test_error_handling():
    """Test error handling."""
    print("\n=== Testing Error Handling ===")
    
    async with aiohttp.ClientSession() as session:
        # Test 1: Invalid user ID
        print("1. Testing invalid user ID...")
        headers = {"X-User-ID": ""}
        try:
            async with session.get(f"{BASE_URL}/user/api/sms-messages", headers=headers) as response:
                if response.status == 403:
                    print("✅ Correctly rejected empty user ID")
                else:
                    print(f"❌ Expected 403, got {response.status}")
        except Exception as e:
            print(f"❌ Request failed: {e}")
        
        # Test 2: Invalid date format
        print("2. Testing invalid date format...")
        headers = {"X-User-ID": TEST_USER_ID}
        params = {"start_date": "invalid-date"}
        try:
            async with session.get(f"{BASE_URL}/user/api/sms-messages", headers=headers, params=params) as response:
                if response.status == 422:
                    print("✅ Correctly rejected invalid date format")
                else:
                    print(f"❌ Expected 422, got {response.status}")
        except Exception as e:
            print(f"❌ Request failed: {e}")

async def main():
    """Run all tests."""
    print("🚀 Starting User API Endpoints Tests")
    print(f"Base URL: {BASE_URL}")
    print(f"Test User ID: {TEST_USER_ID}")
    
    # Run tests
    await test_user_authentication()
    await test_sms_messages_endpoints()
    await test_cost_events_endpoints()
    await test_cost_summary_endpoint()
    await test_pagination()
    await test_error_handling()
    
    print("\n✅ All tests completed!")

if __name__ == "__main__":
    asyncio.run(main()) 