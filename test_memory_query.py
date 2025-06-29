#!/usr/bin/env python3
"""
Test script for memory query functionality.
Tests the new memory query detection and retrieval system.
"""

import asyncio
import sys
import os

# Add the app directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

from app.api.webhooks import SMSProcessor
from app.services.memory_manager import memory_manager
from app.services.message_classifier import message_classifier, NextAction
from app.core.config import settings
from app.core.logging import logger


async def test_memory_query_functionality():
    """Test the memory query functionality."""
    print("🧪 Testing Memory Query Functionality")
    print("=" * 50)
    
    # Test phone number
    phone_number = "+19082178274"
    user_id = f"sms_user_{phone_number.replace('+', '').replace(' ', '')}"
    
    try:
        # Initialize services
        print("🔧 Initializing services...")
        await memory_manager.initialize()
        print("✅ Memory manager initialized")
        
        # Step 1: Send some regular messages to build conversation history
        print("\n📝 Step 1: Building conversation history...")
        
        test_messages = [
            "Hello, how are you?",
            "What's the weather like today?",
            "Can you help me with farming advice?",
            "What crops grow well in Africa?"
        ]
        
        for i, message in enumerate(test_messages, 1):
            print(f"  {i}. Sending: '{message}'")
            
            # Process the message through the webhook processor
            result = await SMSProcessor.process_sms_message(
                phone_number=phone_number,
                message_content=message,
                provider="twilio",
                provider_data={"is_test_mode": True}
            )
            
            print(f"     Result: {result.get('message_type', 'unknown')}")
            
            # Wait a bit between messages
            await asyncio.sleep(1)
        
        # Step 2: Test memory query detection
        print("\n🔍 Step 2: Testing memory query detection...")
        
        memory_query = "What was the last question I asked?"
        print(f"  Testing: '{memory_query}'")
        
        # Test message classification
        classification = await message_classifier.classify_message(memory_query, phone_number)
        print(f"  Classification: {classification.next_action}")
        print(f"  Confidence: {classification.confidence}")
        print(f"  Summary: {classification.summary}")
        
        # Step 3: Test memory query processing
        print("\n💾 Step 3: Testing memory query processing...")
        
        result = await SMSProcessor.process_sms_message(
            phone_number=phone_number,
            message_content=memory_query,
            provider="twilio",
            provider_data={"is_test_mode": True}
        )
        
        print(f"  Result: {result.get('message_type', 'unknown')}")
        print(f"  Success: {result.get('success', False)}")
        
        if result.get('message_type') == 'memory_query_processed':
            print(f"  History items found: {result.get('history_items_found', 0)}")
            print(f"  Memory response: {result.get('memory_response_sent', 'N/A')}")
        elif result.get('message_type') == 'memory_query_no_history':
            print("  No history found (expected for new user)")
        else:
            print(f"  Unexpected result: {result}")
        
        # Step 4: Test another memory query
        print("\n🔍 Step 4: Testing another memory query...")
        
        another_query = "What did you tell me before?"
        print(f"  Testing: '{another_query}'")
        
        result = await SMSProcessor.process_sms_message(
            phone_number=phone_number,
            message_content=another_query,
            provider="twilio",
            provider_data={"is_test_mode": True}
        )
        
        print(f"  Result: {result.get('message_type', 'unknown')}")
        print(f"  Success: {result.get('success', False)}")
        
        # Step 5: Test regular query to ensure it still works
        print("\n🤖 Step 5: Testing regular query...")
        
        regular_query = "What is the capital of Kenya?"
        print(f"  Testing: '{regular_query}'")
        
        result = await SMSProcessor.process_sms_message(
            phone_number=phone_number,
            message_content=regular_query,
            provider="twilio",
            provider_data={"is_test_mode": True}
        )
        
        print(f"  Result: {result.get('message_type', 'unknown')}")
        print(f"  Success: {result.get('success', False)}")
        
        print("\n✅ Memory query functionality test completed!")
        
    except Exception as e:
        print(f"❌ Error during testing: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(test_memory_query_functionality()) 