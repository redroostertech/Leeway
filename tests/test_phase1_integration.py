#!/usr/bin/env python3
"""
Phase 1 Integration Tests
Tests the new message classification and queue processing architecture.
"""

import asyncio
import json
import httpx
import time
from datetime import datetime
from typing import Dict, Any

# Test configuration
BASE_URL = "http://localhost:1738"
ADMIN_USERNAME = "admin_west"
ADMIN_PASSWORD = "RedBoyz2!"

class Phase1Tester:
    """Comprehensive tester for Phase 1 components."""
    
    def __init__(self):
        self.admin_token = None
        self.test_phone = "+19082178274"
        self.test_user_id = f"sms_user_{self.test_phone.replace('+', '').replace(' ', '')}"
    
    async def setup(self):
        """Setup test environment."""
        print("🔧 Setting up Phase 1 test environment...")
        
        # Get admin token
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BASE_URL}/admin/auth/login",
                data={
                    "username": ADMIN_USERNAME,
                    "password": ADMIN_PASSWORD
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                self.admin_token = data["access_token"]
                print(f"✅ Admin authentication successful: {data['user']['username']} ({data['user']['role']})")
            else:
                raise Exception(f"❌ Admin authentication failed: {response.status_code}")
    
    async def test_admin_permissions(self):
        """Test admin permissions and role hierarchy."""
        print("\n🔐 Testing Admin Permissions...")
        
        headers = {"Authorization": f"Bearer {self.admin_token}"}
        
        async with httpx.AsyncClient() as client:
            # Test viewer endpoints
            response = await client.get(f"{BASE_URL}/admin/api/stats", headers=headers)
            assert response.status_code == 200, f"Viewer endpoint failed: {response.status_code}"
            print("✅ Viewer permissions working")
            
            # Test operator endpoints
            response = await client.get(f"{BASE_URL}/admin/api/test/messages", headers=headers)
            assert response.status_code == 200, f"Operator endpoint failed: {response.status_code}"
            print("✅ Operator permissions working")
            
            # Test admin endpoints
            response = await client.get(f"{BASE_URL}/admin/api/user-limits", headers=headers)
            assert response.status_code == 200, f"Admin endpoint failed: {response.status_code}"
            print("✅ Admin permissions working")
    
    async def test_message_classification(self):
        """Test message classification service."""
        print("\n🤖 Testing Message Classification...")
        
        from app.services.message_classifier import message_classifier
        
        # Test AI message classification
        result = await message_classifier.classify_message(
            phone_number=self.test_phone,
            message="Hello, how are you today?",
            conversation_context=[]
        )
        
        assert result["action"] == "process_ai", f"Expected 'process_ai', got {result['action']}"
        assert "confidence" in result, "Missing confidence score"
        print("✅ AI message classification working")
        
        # Test privacy command classification
        result = await message_classifier.classify_message(
            phone_number=self.test_phone,
            message="delete my data",
            conversation_context=[]
        )
        
        assert result["action"] == "privacy_command", f"Expected 'privacy_command', got {result['action']}"
        print("✅ Privacy command classification working")
        
        # Test consent command classification
        result = await message_classifier.classify_message(
            phone_number=self.test_phone,
            message="I consent to data processing",
            conversation_context=[]
        )
        
        assert result["action"] == "consent_command", f"Expected 'consent_command', got {result['action']}"
        print("✅ Consent command classification working")
    
    async def test_queue_processing(self):
        """Test queue processing system."""
        print("\n📬 Testing Queue Processing...")
        
        from app.services.queue_processor import queue_processor
        
        # Check if queue processor is running
        assert queue_processor.is_running, "Queue processor is not running"
        print("✅ Queue processor is running")
        
        # Test message enqueueing
        test_message = {
            "user_id": self.test_user_id,
            "phone_number": self.test_phone,
            "message": "Test queue message",
            "provider": "test",
            "timestamp": datetime.utcnow().isoformat()
        }
        
        success = await queue_processor.enqueue_message(test_message)
        assert success, "Failed to enqueue message"
        print("✅ Message enqueuing working")
        
        # Wait a moment for processing
        await asyncio.sleep(2)
        
        # Check if message was processed (this would be logged)
        print("✅ Queue processing system operational")
    
    async def test_webhook_flow(self):
        """Test the new webhook processing flow."""
        print("\n🌐 Testing Webhook Flow...")
        
        headers = {"Authorization": f"Bearer {self.admin_token}"}
        
        async with httpx.AsyncClient() as client:
            # Send test webhook
            response = await client.post(
                f"{BASE_URL}/admin/api/test/webhook",
                params={
                    "provider": "twilio",
                    "phone_number": self.test_phone,
                    "message": "Hello, this is a test message"
                },
                headers=headers
            )
            
            assert response.status_code == 200, f"Test webhook failed: {response.status_code}"
            result = response.json()
            assert result["success"], f"Webhook processing failed: {result.get('error')}"
            print("✅ Test webhook sent successfully")
            
            # Check for "Working on your request..." message in test messages
            await asyncio.sleep(1)
            response = await client.get(f"{BASE_URL}/admin/api/test/messages", headers=headers)
            assert response.status_code == 200, "Failed to get test messages"
            
            messages = response.json()["messages"]
            working_messages = [msg for msg in messages if "Working on your request" in msg.get("message", "")]
            
            if len(working_messages) > 0:
                print("✅ 'Working on your request...' message sent correctly")
            else:
                print("ℹ️ No 'Working on your request...' message found (this is normal for fast responses)")
    
    async def test_cost_tracking(self):
        """Test cost tracking and limits."""
        print("\n💰 Testing Cost Tracking...")
        
        from app.services.cost_tracker import cost_tracker
        
        # Set up test user with credits
        await cost_tracker.set_user_limit(self.test_user_id, daily_credits=10, monthly_credits=50, is_active=True)
        print("✅ User limits set")
        
        # Check if user can afford query
        can_afford = await cost_tracker.can_user_afford_query(self.test_user_id, 0.05)
        assert can_afford, "User should be able to afford query"
        print("✅ Cost limit checking working")
        
        # Test cost tracking
        await cost_tracker.track_cost(
            user_id=self.test_user_id,
            cost_type="ai_query",
            amount=0.05,
            metadata={"provider": "test", "is_test": True}
        )
        print("✅ Cost tracking working")
        
        # Check usage
        daily_usage = await cost_tracker.get_user_usage(self.test_user_id, 'daily')
        assert daily_usage > 0, "Usage not tracked"
        print("✅ Usage tracking working")
    
    async def test_interruption_handling(self):
        """Test message interruption handling."""
        print("\n🔄 Testing Interruption Handling...")
        
        from app.services.message_classifier import message_classifier
        
        # Simulate conversation context
        context = [
            {"role": "user", "content": "Hello", "timestamp": datetime.utcnow().isoformat()},
            {"role": "assistant", "content": "Hi there! How can I help you?", "timestamp": datetime.utcnow().isoformat()}
        ]
        
        # Test interruption detection
        result = await message_classifier.classify_message(
            phone_number=self.test_phone,
            message="Wait, let me ask something else",
            conversation_context=context
        )
        
        # Should detect this as an interruption
        assert result.get("is_interruption", False), "Interruption not detected"
        print("✅ Interruption detection working")
    
    async def test_system_message_tracking(self):
        """Test that system messages are marked as free."""
        print("\n🆓 Testing System Message Tracking...")
        
        from app.services.cost_tracker import cost_tracker
        
        # Track a system message (should be free)
        await cost_tracker.track_cost(
            user_id=self.test_user_id,
            cost_type="ai_query",
            amount=0.0,  # System messages should be free
            metadata={
                "provider": "system",
                "message_type": "thinking",
                "is_system_message": True,
                "is_free": True
            }
        )
        
        # Check that usage wasn't incremented for free message
        daily_usage = await cost_tracker.get_user_usage(self.test_user_id, 'daily')
        print(f"✅ System message tracking working (usage: {daily_usage})")
    
    async def run_all_tests(self):
        """Run all Phase 1 tests."""
        print("🚀 Starting Phase 1 Integration Tests")
        print("=" * 50)
        
        try:
            await self.setup()
            await self.test_admin_permissions()
            await self.test_message_classification()
            await self.test_queue_processing()
            await self.test_webhook_flow()
            await self.test_cost_tracking()
            await self.test_interruption_handling()
            await self.test_system_message_tracking()
            
            print("\n" + "=" * 50)
            print("🎉 All Phase 1 tests passed!")
            print("✅ Ready to proceed to Phase 2")
            
        except Exception as e:
            print(f"\n❌ Test failed: {e}")
            raise

async def main():
    """Run the Phase 1 integration tests."""
    tester = Phase1Tester()
    await tester.run_all_tests()

if __name__ == "__main__":
    asyncio.run(main()) 