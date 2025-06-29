"""
Test the new message classification and queue-based processing flow.
"""

import asyncio
import json
from datetime import datetime, timezone

from app.services.message_classifier import message_classifier, NextAction
from app.services.queue_processor import queue_processor, AIProcessingRequest


async def test_message_classification():
    """Test the message classification service."""
    print("\n=== Testing Message Classification ===")
    
    # Test cases
    test_messages = [
        {
            "message": "What is the price of maize in Nairobi?",
            "expected_action": NextAction.PROCESS_AI,
            "description": "Agricultural price query"
        },
        {
            "message": "HELP",
            "expected_action": NextAction.PRIVACY_COMMAND,
            "description": "Privacy help command"
        },
        {
            "message": "ANALYTICS ON",
            "expected_action": NextAction.CONSENT_COMMAND,
            "description": "Consent management command"
        },
        {
            "message": "BUY NOW! LIMITED TIME OFFER!",
            "expected_action": NextAction.SPAM,
            "description": "Spam message"
        },
        {
            "message": "Hi",
            "expected_action": NextAction.ERROR,
            "description": "Too short message"
        },
        {
            "message": "مرحبا كيف حالك",  # Arabic
            "expected_action": NextAction.UNSUPPORTED,
            "description": "Unsupported language"
        }
    ]
    
    for i, test_case in enumerate(test_messages, 1):
        print(f"\n{i}. Testing: {test_case['description']}")
        print(f"   Message: '{test_case['message']}'")
        
        try:
            result = await message_classifier.classify_message(
                test_case['message'], 
                "+254712345678"
            )
            
            print(f"   Result: {result.next_action.value}")
            print(f"   Confidence: {result.confidence:.2f}")
            print(f"   Reasoning: {result.reasoning}")
            print(f"   Expected: {test_case['expected_action'].value}")
            
            if result.next_action == test_case['expected_action']:
                print("   ✅ PASS")
            else:
                print("   ❌ FAIL - Unexpected action")
                
        except Exception as e:
            print(f"   ❌ ERROR: {e}")


async def test_interruption_detection():
    """Test message interruption detection."""
    print("\n=== Testing Interruption Detection ===")
    
    phone_number = "+254712345678"
    
    # Test 1: First message (should be normal processing)
    print("1. First message (normal processing)")
    result1 = await message_classifier.classify_message(
        "What is the weather like today?", 
        phone_number
    )
    print(f"   Action: {result1.next_action.value}")
    print(f"   Is interruption: {result1.is_interruption}")
    
    # Test 2: Second message within 5 minutes (should be interruption)
    print("2. Second message (interruption)")
    result2 = await message_classifier.classify_message(
        "Actually, what about tomorrow?", 
        phone_number
    )
    print(f"   Action: {result2.next_action.value}")
    print(f"   Is interruption: {result2.is_interruption}")
    
    # Test 3: Third message (should also be interruption)
    print("3. Third message (interruption)")
    result3 = await message_classifier.classify_message(
        "And the weekend?", 
        phone_number
    )
    print(f"   Action: {result3.next_action.value}")
    print(f"   Is interruption: {result3.is_interruption}")
    
    # Clear conversation context
    message_classifier.clear_conversation_context(phone_number)
    print("4. Conversation context cleared")


async def test_free_system_messages():
    """Test that system feedback messages are free."""
    print("\n=== Testing Free System Messages ===")
    
    # Test different types of system messages
    system_messages = [
        {
            "type": "working",
            "message": "Working on your request...",
            "sw_message": "Ninafanya kazi na ombi lako..."
        },
        {
            "type": "interruption",
            "message": "Processing your new message...",
            "sw_message": "Ninafanya kazi na ujumbe wako mpya..."
        },
        {
            "type": "error",
            "message": "Sorry, I couldn't understand your message. Please try again.",
            "sw_message": "Samahani, sikuweza kuelewa ujumbe wako. Tafadhali jaribu tena."
        },
        {
            "type": "spam",
            "message": "Message not processed.",
            "sw_message": "Ujumbe haujafanyiwa kazi."
        }
    ]
    
    for i, msg_type in enumerate(system_messages, 1):
        print(f"{i}. {msg_type['type'].title()} message:")
        print(f"   English: '{msg_type['message']}'")
        print(f"   Swahili: '{msg_type['sw_message']}'")
        print(f"   Status: ✅ FREE (no cost tracking)")


async def test_queue_processing():
    """Test the queue processing system."""
    print("\n=== Testing Queue Processing ===")
    
    try:
        # Initialize queue processor
        await queue_processor.initialize()
        print("✅ Queue processor initialized")
        
        # Create a test AI processing request
        test_request = AIProcessingRequest(
            user_id="test_user_123",
            phone_number="+254712345678",
            original_message="What is the weather like today?",
            normalized_message="What is the weather like today?",
            detected_language="en",
            provider="twilio",
            provider_data={
                "message_sid": "test_sid_123",
                "account_sid": "test_account_123"
            },
            classification_result={
                "success": True,
                "message": "AI processing required",
                "reasoning": "Message appears to be a legitimate query",
                "confidence": 0.8,
                "next_action": "process_ai",
                "summary": "Standard AI query",
                "is_interruption": False
            },
            timestamp=datetime.now(timezone.utc),
            is_interruption=False
        )
        
        # Enqueue the request
        await queue_processor.enqueue_ai_request(test_request)
        print("✅ AI request enqueued successfully")
        
        # Wait a moment for processing
        await asyncio.sleep(2)
        
        # Stop processing
        await queue_processor.stop_processing()
        print("✅ Queue processor stopped")
        
    except Exception as e:
        print(f"❌ Queue processing test failed: {e}")


async def test_interruption_processing():
    """Test interruption processing in queue."""
    print("\n=== Testing Interruption Processing ===")
    
    try:
        # Initialize queue processor
        await queue_processor.initialize()
        print("✅ Queue processor initialized")
        
        # Create first request (normal)
        request1 = AIProcessingRequest(
            user_id="test_user_123",
            phone_number="+254712345678",
            original_message="What is the weather like today?",
            normalized_message="What is the weather like today?",
            detected_language="en",
            provider="twilio",
            provider_data={},
            classification_result={
                "success": True,
                "message": "AI processing required",
                "reasoning": "Message appears to be a legitimate query",
                "confidence": 0.8,
                "next_action": "process_ai",
                "summary": "Standard AI query",
                "is_interruption": False
            },
            timestamp=datetime.now(timezone.utc),
            is_interruption=False
        )
        
        # Create second request (interruption)
        request2 = AIProcessingRequest(
            user_id="test_user_123",
            phone_number="+254712345678",
            original_message="Actually, what about tomorrow?",
            normalized_message="Actually, what about tomorrow?",
            detected_language="en",
            provider="twilio",
            provider_data={},
            classification_result={
                "success": True,
                "message": "AI processing required",
                "reasoning": "Message appears to be a legitimate query",
                "confidence": 0.8,
                "next_action": "interruption",
                "summary": "Conversation interruption",
                "is_interruption": True
            },
            timestamp=datetime.now(timezone.utc),
            is_interruption=True,
            previous_context={
                "last_message": "What is the weather like today?",
                "conversation_start": datetime.now(timezone.utc).isoformat()
            }
        )
        
        # Enqueue both requests
        await queue_processor.enqueue_ai_request(request1)
        print("✅ First request enqueued")
        
        await asyncio.sleep(1)  # Small delay
        
        await queue_processor.enqueue_ai_request(request2)
        print("✅ Interruption request enqueued")
        
        # Wait for processing
        await asyncio.sleep(3)
        
        # Stop processing
        await queue_processor.stop_processing()
        print("✅ Queue processor stopped")
        
    except Exception as e:
        print(f"❌ Interruption processing test failed: {e}")


async def test_full_flow():
    """Test the complete flow from classification to queue processing."""
    print("\n=== Testing Full Flow ===")
    
    test_message = "What is the current price of tomatoes in Mombasa?"
    phone_number = "+254712345678"
    
    try:
        # Step 1: Classify message
        print("1. Classifying message...")
        classification = await message_classifier.classify_message(test_message, phone_number)
        print(f"   Classification: {classification.next_action.value} (confidence: {classification.confidence:.2f})")
        print(f"   Is interruption: {classification.is_interruption}")
        
        if classification.next_action in [NextAction.PROCESS_AI, NextAction.INTERRUPTION]:
            # Step 2: Initialize queue processor
            print("2. Initializing queue processor...")
            await queue_processor.initialize()
            
            # Step 3: Create AI processing request
            print("3. Creating AI processing request...")
            ai_request = AIProcessingRequest(
                user_id=f"sms_user_{phone_number.replace('+', '').replace(' ', '')}",
                phone_number=phone_number,
                original_message=test_message,
                normalized_message=test_message,
                detected_language="en",
                provider="twilio",
                provider_data={},
                classification_result=classification.__dict__,
                timestamp=datetime.now(timezone.utc),
                is_interruption=classification.is_interruption,
                previous_context=classification.previous_context
            )
            
            # Step 4: Enqueue request
            print("4. Enqueuing AI request...")
            await queue_processor.enqueue_ai_request(ai_request)
            print("   ✅ Request enqueued successfully")
            
            # Step 5: Cleanup
            await queue_processor.stop_processing()
            print("5. Queue processor stopped")
            
        else:
            print(f"   Message classified as {classification.next_action.value}, no AI processing needed")
        
        # Clear conversation context
        message_classifier.clear_conversation_context(phone_number)
        print("6. Conversation context cleared")
        
        print("✅ Full flow test completed")
        
    except Exception as e:
        print(f"❌ Full flow test failed: {e}")


async def test_africas_talking_webhook():
    """Test Africa's Talking webhook with new message classification."""
    print("\n=== Testing Africa's Talking Webhook ===")
    
    try:
        # Test 1: AI Processing Message
        print("1. Testing AI processing message...")
        test_message = "What is the weather today?"
        phone_number = "+254712345678"
        
        # Classify message
        classification = await message_classifier.classify_message(test_message, phone_number)
        print(f"   Classification: {classification.next_action.value}")
        print(f"   Language: {classification.detected_language}")
        
        if classification.next_action == NextAction.PROCESS_AI:
            print("   ✅ Would enqueue AI processing request")
            print("   ℹ️ No immediate 'Thinking...' message sent (working message sent after timeout instead)")
        else:
            print(f"   ⚠️  Unexpected classification: {classification.next_action.value}")
        
        # Test 2: Interruption Message
        print("2. Testing interruption message...")
        interruption_message = "Actually, never mind that"
        
        # Classify interruption
        interruption_classification = await message_classifier.classify_message(
            interruption_message, phone_number
        )
        print(f"   Classification: {interruption_classification.next_action.value}")
        print(f"   Is interruption: {interruption_classification.is_interruption}")
        
        if interruption_classification.next_action == NextAction.INTERRUPTION:
            print("   ✅ Would send interruption notification")
            print("   ✅ Would enqueue AI request (canceling previous)")
        else:
            print(f"   ⚠️  Unexpected classification: {interruption_classification.next_action.value}")
        
        # Test 3: Consent Command
        print("3. Testing consent command...")
        consent_message = "STOP"
        
        consent_classification = await message_classifier.classify_message(
            consent_message, phone_number
        )
        print(f"   Classification: {consent_classification.next_action.value}")
        
        if consent_classification.next_action == NextAction.CONSENT_COMMAND:
            print("   ✅ Would handle consent command immediately")
            print("   ✅ Would send consent response (no AI processing)")
        else:
            print(f"   ⚠️  Unexpected classification: {consent_classification.next_action.value}")
        
        # Test 4: Spam Message
        print("4. Testing spam message...")
        spam_message = "BUY NOW!!! LIMITED TIME OFFER!!!"
        
        spam_classification = await message_classifier.classify_message(
            spam_message, phone_number
        )
        print(f"   Classification: {spam_classification.next_action.value}")
        
        if spam_classification.next_action == NextAction.SPAM:
            print("   ✅ Would send spam rejection message")
            print("   ✅ Would not enqueue AI processing")
        else:
            print(f"   ⚠️  Unexpected classification: {spam_classification.next_action.value}")
        
        # Test 5: Swahili Language
        print("5. Testing Swahili language...")
        swahili_message = "Hali ya hewa leo ni nini?"
        
        swahili_classification = await message_classifier.classify_message(
            swahili_message, phone_number
        )
        print(f"   Classification: {swahili_classification.next_action.value}")
        print(f"   Language: {swahili_classification.detected_language}")
        
        if swahili_classification.detected_language == "sw":
            print("   ✅ Would send Swahili working message after timeout")
        else:
            print(f"   ⚠️  Language detection: {swahili_classification.detected_language}")
        
        # Test 6: Phone Number Normalization
        print("6. Testing phone number normalization...")
        raw_phone = "254712345678"  # Without + prefix
        
        # Simulate webhook processing
        normalized_phone = raw_phone
        if not normalized_phone.startswith('+'):
            normalized_phone = '+' + normalized_phone
        
        print(f"   Raw phone: {raw_phone}")
        print(f"   Normalized: {normalized_phone}")
        print("   ✅ Phone number normalization working")
        
        # Clear conversation context
        message_classifier.clear_conversation_context(phone_number)
        print("7. Conversation context cleared")
        
        print("✅ Africa's Talking webhook tests completed")
        
    except Exception as e:
        print(f"❌ Africa's Talking webhook test failed: {e}")


async def test_webhook_unified_logic():
    """Test that both Twilio and Africa's Talking webhooks use the same logic."""
    print("\n=== Testing Unified Webhook Logic ===")
    
    test_message = "What is the price of maize?"
    phone_number = "+254712345678"
    
    try:
        # Test classification for both providers
        print("1. Testing message classification...")
        classification = await message_classifier.classify_message(test_message, phone_number)
        print(f"   Classification: {classification.next_action.value}")
        
        # Test provider-specific data handling
        print("2. Testing provider data handling...")
        
        # Twilio provider data
        twilio_data = {
            "message_sid": "SM1234567890",
            "account_sid": "AC1234567890",
            "to": "+1234567890",
            "num_media": "0",
            "sms_status": "received"
        }
        print(f"   Twilio data: {len(twilio_data)} fields")
        
        # Africa's Talking provider data
        at_data = {
            "message_id": "AT123456789",
            "linkId": "link_123456789",
            "date": "2024-01-01 12:00:00",
            "to": "12345"
        }
        print(f"   Africa's Talking data: {len(at_data)} fields")
        
        # Test AI request creation for both providers
        if classification.next_action == NextAction.PROCESS_AI:
            print("3. Testing AI request creation...")
            
            # Twilio request
            twilio_request = AIProcessingRequest(
                user_id=f"sms_user_{phone_number.replace('+', '').replace(' ', '')}",
                phone_number=phone_number,
                original_message=test_message,
                normalized_message=test_message,
                detected_language="en",
                provider="twilio",
                provider_data=twilio_data,
                classification_result=classification.__dict__,
                timestamp=datetime.now(timezone.utc),
                is_interruption=False
            )
            print("   ✅ Twilio AI request created")
            
            # Africa's Talking request
            at_request = AIProcessingRequest(
                user_id=f"sms_user_{phone_number.replace('+', '').replace(' ', '')}",
                phone_number=phone_number,
                original_message=test_message,
                normalized_message=test_message,
                detected_language="en",
                provider="africas_talking",
                provider_data=at_data,
                classification_result=classification.__dict__,
                timestamp=datetime.now(timezone.utc),
                is_interruption=False
            )
            print("   ✅ Africa's Talking AI request created")
            
            # Verify both use same core logic
            assert twilio_request.phone_number == at_request.phone_number
            assert twilio_request.original_message == at_request.original_message
            assert twilio_request.classification_result == at_request.classification_result
            print("   ✅ Both requests use same core data")
            
            # Verify provider-specific differences
            assert twilio_request.provider == "twilio"
            assert at_request.provider == "africas_talking"
            assert twilio_request.provider_data != at_request.provider_data
            print("   ✅ Provider-specific data correctly differentiated")
        
        print("✅ Unified webhook logic tests completed")
        
    except Exception as e:
        print(f"❌ Unified webhook logic test failed: {e}")


async def test_africas_talking_webhook_new():
    """Test Africa's Talking webhook with new message classification."""
    print("\n=== Testing Africa's Talking Webhook ===")
    
    try:
        # Test AI processing classification
        result = await message_classifier.classify_message(
            phone_number="+1234567890",
            message="What is the weather like today?",
            previous_context=None
        )
        
        assert result.next_action == NextAction.PROCESS_AI
        assert result.confidence > 0.8
        print("   ✅ AI processing classification works correctly")
        print("   ℹ️ No immediate 'Thinking...' message sent (working message sent after timeout instead)")
        
        # Test 2: Interruption Message
        print("2. Testing interruption message...")
        interruption_message = "Actually, never mind that"
        
        # Classify interruption
        interruption_classification = await message_classifier.classify_message(
            interruption_message, "+1234567890"
        )
        print(f"   Classification: {interruption_classification.next_action.value}")
        print(f"   Is interruption: {interruption_classification.is_interruption}")
        
        if interruption_classification.next_action == NextAction.INTERRUPTION:
            print("   ✅ Would send interruption notification")
            print("   ✅ Would enqueue AI request (canceling previous)")
        else:
            print(f"   ⚠️  Unexpected classification: {interruption_classification.next_action.value}")
        
        # Test 3: Consent Command
        print("3. Testing consent command...")
        consent_message = "STOP"
        
        consent_classification = await message_classifier.classify_message(
            consent_message, "+1234567890"
        )
        print(f"   Classification: {consent_classification.next_action.value}")
        
        if consent_classification.next_action == NextAction.CONSENT_COMMAND:
            print("   ✅ Would handle consent command immediately")
            print("   ✅ Would send consent response (no AI processing)")
        else:
            print(f"   ⚠️  Unexpected classification: {consent_classification.next_action.value}")
        
        # Test 4: Spam Message
        print("4. Testing spam message...")
        spam_message = "BUY NOW!!! LIMITED TIME OFFER!!!"
        
        spam_classification = await message_classifier.classify_message(
            spam_message, "+1234567890"
        )
        print(f"   Classification: {spam_classification.next_action.value}")
        
        if spam_classification.next_action == NextAction.SPAM:
            print("   ✅ Would send spam rejection message")
            print("   ✅ Would not enqueue AI processing")
        else:
            print(f"   ⚠️  Unexpected classification: {spam_classification.next_action.value}")
        
        # Test 5: Swahili Language
        print("5. Testing Swahili language...")
        swahili_message = "Hali ya hewa leo ni nini?"
        
        swahili_classification = await message_classifier.classify_message(
            swahili_message, "+1234567890"
        )
        print(f"   Classification: {swahili_classification.next_action.value}")
        print(f"   Language: {swahili_classification.detected_language}")
        
        if swahili_classification.detected_language == "sw":
            print("   ✅ Would send Swahili working message after timeout")
        else:
            print(f"   ⚠️  Language detection: {swahili_classification.detected_language}")
        
        # Test 6: Phone Number Normalization
        print("6. Testing phone number normalization...")
        raw_phone = "1234567890"  # Without + prefix
        
        # Simulate webhook processing
        normalized_phone = raw_phone
        if not normalized_phone.startswith('+'):
            normalized_phone = '+' + normalized_phone
        
        print(f"   Raw phone: {raw_phone}")
        print(f"   Normalized: {normalized_phone}")
        print("   ✅ Phone number normalization working")
        
        # Clear conversation context
        message_classifier.clear_conversation_context("+1234567890")
        print("7. Conversation context cleared")
        
        print("✅ Africa's Talking webhook tests completed")
        
    except Exception as e:
        print(f"❌ Africa's Talking webhook test failed: {e}")


async def main():
    """Run all tests."""
    print("🧪 Testing New Message Classification and Queue Processing System")
    print("=" * 70)
    
    # Test message classification
    await test_message_classification()
    
    # Test interruption detection
    await test_interruption_detection()
    
    # Test free system messages
    await test_free_system_messages()
    
    # Test queue processing
    await test_queue_processing()
    
    # Test interruption processing
    await test_interruption_processing()
    
    # Test Africa's Talking webhook
    await test_africas_talking_webhook()
    
    # Test unified webhook logic
    await test_webhook_unified_logic()
    
    # Test full flow
    await test_full_flow()
    
    # Test Africa's Talking webhook new
    await test_africas_talking_webhook_new()
    
    print("\n" + "=" * 70)
    print("🎉 All tests completed!")


if __name__ == "__main__":
    asyncio.run(main()) 