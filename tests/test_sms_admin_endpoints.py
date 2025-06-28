#!/usr/bin/env python3
"""
Test script for SMS Admin Endpoints
Tests SMS message listing and retrieval with authentication and filtering.
"""

import asyncio
import json
import requests
from datetime import datetime, timedelta
from typing import Dict, Any

# Configuration
BASE_URL = "http://localhost:1738"
ADMIN_LOGIN_URL = f"{BASE_URL}/admin/auth/login"
SMS_MESSAGES_URL = f"{BASE_URL}/admin/api/sms-messages"
SMS_MESSAGE_DETAIL_URL = f"{BASE_URL}/admin/api/sms-messages"

# Test credentials
ADMIN_CREDENTIALS = {
    "username": "admin_west",
    "password": "RedBoyz2!"
}

def get_auth_token() -> str:
    """Get JWT token for admin authentication."""
    try:
        response = requests.post(ADMIN_LOGIN_URL, data={
            'username': ADMIN_CREDENTIALS['username'],
            'password': ADMIN_CREDENTIALS['password']
        })
        response.raise_for_status()
        data = response.json()
        # Accept both 'access_token' and 'token' for compatibility
        token = data.get("access_token") or data.get("token")
        if data.get("success", True) and token:
            return token
        else:
            raise Exception(f"Login failed: {data.get('message', 'Unknown error')}")
    except Exception as e:
        print(f"❌ Failed to get auth token: {e}")
        return None

def make_authenticated_request(url: str, token: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
    """Make authenticated request to admin endpoint."""
    headers = {"Authorization": f"Bearer {token}"}
    try:
        response = requests.get(url, headers=headers, params=params)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"❌ Request failed: {e}")
        return {"success": False, "error": str(e)}

def test_sms_messages_listing(token: str):
    """Test SMS messages listing with various filters."""
    print("\n🔍 Testing SMS Messages Listing...")
    
    # Test 1: Basic listing with pagination
    print("\n1. Testing basic listing with pagination...")
    result = make_authenticated_request(SMS_MESSAGES_URL, token, {"skip": 0, "limit": 5})
    if result.get("success"):
        print(f"✅ Basic listing successful: {len(result.get('data', []))} messages")
        print(f"   Total: {result.get('total', 0)}, Skip: {result.get('skip', 0)}, Limit: {result.get('limit', 0)}")
    else:
        print(f"❌ Basic listing failed: {result.get('error')}")
    
    # Test 2: Filter by phone number
    print("\n2. Testing phone number filter...")
    result = make_authenticated_request(SMS_MESSAGES_URL, token, {"phone_number": "+254712345678"})
    if result.get("success"):
        print(f"✅ Phone filter successful: {len(result.get('data', []))} messages")
        for msg in result.get('data', []):
            print(f"   - {msg.get('phone_number')}: {msg.get('status')}")
    else:
        print(f"❌ Phone filter failed: {result.get('error')}")
    
    # Test 3: Filter by status
    print("\n3. Testing status filter...")
    for status in ["delivered", "pending", "failed"]:
        result = make_authenticated_request(SMS_MESSAGES_URL, token, {"status": status})
        if result.get("success"):
            count = len(result.get('data', []))
            print(f"✅ Status '{status}' filter: {count} messages")
        else:
            print(f"❌ Status '{status}' filter failed: {result.get('error')}")
    
    # Test 4: Filter by date range
    print("\n4. Testing date range filter...")
    today = datetime.now().strftime("%Y-%m-%d")
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    result = make_authenticated_request(SMS_MESSAGES_URL, token, {
        "start_date": yesterday,
        "end_date": today
    })
    if result.get("success"):
        print(f"✅ Date range filter successful: {len(result.get('data', []))} messages")
    else:
        print(f"❌ Date range filter failed: {result.get('error')}")
    
    # Test 5: Combined filters
    print("\n5. Testing combined filters...")
    result = make_authenticated_request(SMS_MESSAGES_URL, token, {
        "phone_number": "+254712345678",
        "status": "delivered",
        "limit": 10
    })
    if result.get("success"):
        print(f"✅ Combined filters successful: {len(result.get('data', []))} messages")
    else:
        print(f"❌ Combined filters failed: {result.get('error')}")

def test_sms_message_detail(token: str):
    """Test individual SMS message retrieval."""
    print("\n🔍 Testing SMS Message Detail Retrieval...")
    
    # First, get a list of messages to find a valid provider_message_id
    result = make_authenticated_request(SMS_MESSAGES_URL, token, {"limit": 1})
    if not result.get("success") or not result.get("data"):
        print("❌ No messages available for detail testing")
        return
    
    # Test with valid provider_message_id
    message = result["data"][0]
    provider_message_id = message.get("provider_message_id")
    
    if provider_message_id:
        print(f"\n1. Testing detail retrieval for message: {provider_message_id}")
        detail_url = f"{SMS_MESSAGE_DETAIL_URL}/{provider_message_id}"
        result = make_authenticated_request(detail_url, token)
        if result.get("success"):
            msg_data = result.get("data", {})
            print(f"✅ Detail retrieval successful")
            print(f"   Phone: {msg_data.get('phone_number')}")
            print(f"   Status: {msg_data.get('status')}")
            print(f"   Provider: {msg_data.get('provider')}")
            print(f"   Direction: {msg_data.get('direction')}")
            print(f"   Cost: {msg_data.get('cost')}")
        else:
            print(f"❌ Detail retrieval failed: {result.get('error')}")
    else:
        print("❌ No provider_message_id found in test message")
    
    # Test with invalid provider_message_id
    print("\n2. Testing detail retrieval with invalid ID...")
    detail_url = f"{SMS_MESSAGE_DETAIL_URL}/invalid_id_12345"
    result = make_authenticated_request(detail_url, token)
    if not result.get("success"):
        print(f"✅ Invalid ID correctly rejected: {result.get('error')}")
    else:
        print(f"❌ Invalid ID should have been rejected")

def test_authentication():
    """Test authentication requirements."""
    print("\n🔐 Testing Authentication Requirements...")
    
    # Test without token
    print("\n1. Testing without authentication token...")
    try:
        response = requests.get(SMS_MESSAGES_URL)
        if response.status_code == 401:
            print("✅ Correctly requires authentication")
        else:
            print(f"❌ Should require authentication, got status: {response.status_code}")
    except Exception as e:
        print(f"❌ Request failed: {e}")
    
    # Test with invalid token
    print("\n2. Testing with invalid token...")
    headers = {"Authorization": "Bearer invalid_token_12345"}
    try:
        response = requests.get(SMS_MESSAGES_URL, headers=headers)
        if response.status_code == 401:
            print("✅ Correctly rejects invalid token")
        else:
            print(f"❌ Should reject invalid token, got status: {response.status_code}")
    except Exception as e:
        print(f"❌ Request failed: {e}")

def main():
    """Run all SMS admin endpoint tests."""
    print("🚀 Starting SMS Admin Endpoints Tests")
    print("=" * 50)
    
    # Get authentication token
    token = get_auth_token()
    if not token:
        print("❌ Cannot proceed without authentication token")
        return
    
    print(f"✅ Authentication successful")
    
    # Run tests
    test_authentication()
    test_sms_messages_listing(token)
    test_sms_message_detail(token)
    
    print("\n" + "=" * 50)
    print("🏁 SMS Admin Endpoints Tests Complete")

if __name__ == "__main__":
    main() 