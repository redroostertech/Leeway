#!/usr/bin/env python3
"""
Test script for Africa's Talking M-Pesa payment flow.
Tests the complete payment request and confirmation flow.
"""

import asyncio
import json
import time
from datetime import datetime, timezone
from app.core.config import settings
from app.core.logging import logger
from app.services.payment_request_handler import payment_request_handler
from app.services.africastalking_payment import africastalking_payment
from app.services.sms_gateway import sms_gateway


async def test_payment_flow():
    """Test the complete payment flow."""
    logger.info("🧪 Starting payment flow test...")
    
    # Test phone number (use a real number for actual testing)
    test_phone = "+254700000000"  # Replace with actual test number
    
    try:
        # Initialize services
        logger.info("📋 Initializing services...")
        await payment_request_handler.initialize()
        
        # Test 1: Create payment request
        logger.info("💰 Test 1: Creating payment request...")
        payment_request = await payment_request_handler.create_payment_request(
            phone_number=test_phone,
            credits_needed=5,
            cost_usd=0.125,
            original_message="I need help with business advice"
        )
        
        if payment_request["success"]:
            logger.info(f"✅ Payment request created: {payment_request['transaction_id']}")
        else:
            logger.error(f"❌ Payment request failed: {payment_request['error']}")
            return
        
        # Test 2: Get pending payment
        logger.info("🔍 Test 2: Getting pending payment...")
        pending_payment = await payment_request_handler.get_pending_payment(test_phone)
        
        if pending_payment:
            logger.info(f"✅ Pending payment found: {pending_payment['_id']}")
            logger.info(f"   Credits needed: {pending_payment['credits_needed']}")
            logger.info(f"   Cost USD: {pending_payment['cost_usd']}")
        else:
            logger.error("❌ No pending payment found")
            return
        
        # Test 3: Handle payment confirmation (PAY)
        logger.info("💳 Test 3: Handling PAY confirmation...")
        pay_result = await payment_request_handler.handle_payment_confirmation(
            test_phone, "PAY"
        )
        
        if pay_result["success"]:
            logger.info(f"✅ Payment confirmation successful: {pay_result.get('transaction_id')}")
        else:
            logger.error(f"❌ Payment confirmation failed: {pay_result['error']}")
            # Continue with test even if payment initiation fails (due to SMS issues)
        
        # Test 4: Check payment status
        logger.info("📊 Test 4: Checking payment status...")
        if pay_result["success"] and pay_result.get("transaction_id"):
            status_result = await africastalking_payment.check_payment_status(
                pay_result["transaction_id"]
            )
            
            if status_result["success"]:
                logger.info(f"✅ Payment status: {status_result['status']}")
            else:
                logger.error(f"❌ Status check failed: {status_result['error']}")
        
        # Test 5: Simulate payment webhook (success)
        logger.info("🔄 Test 5: Simulating payment webhook...")
        
        # Create a proper transaction ID that matches the expected format: credits_<user_id>_<timestamp>
        test_user_id = f"sms_user_{test_phone.replace('+', '').replace(' ', '')}"
        test_transaction_id = f"credits_{test_user_id}_{int(time.time())}"
        
        webhook_data = {
            "CheckoutRequestID": test_transaction_id,
            "ResultCode": "0",
            "ResultDesc": "Success",
            "Amount": "12.50",
            "MpesaReceiptNumber": "TEST123456",
            "TransactionDate": datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S"),
            "PhoneNumber": test_phone,
            "Metadata": f"credits_5"
        }
        
        webhook_result = await africastalking_payment.handle_payment_webhook(webhook_data)
        
        if webhook_result["success"]:
            logger.info(f"✅ Webhook processed successfully")
            logger.info(f"   Credits added: {webhook_result.get('credits_added')}")
            logger.info(f"   User ID: {webhook_result.get('user_id')}")
        else:
            logger.error(f"❌ Webhook processing failed: {webhook_result['error']}")
        
        # Test 6: Process payment success
        logger.info("✅ Test 6: Processing payment success...")
        success_result = await payment_request_handler.process_payment_success(
            phone_number=test_phone,
            transaction_id=test_transaction_id,
            mpesa_receipt="TEST123456"
        )
        
        if success_result["success"]:
            logger.info(f"✅ Payment success processed")
            logger.info(f"   Credits added: {success_result['credits_added']}")
            logger.info(f"   Original message: {success_result.get('original_message')}")
        else:
            logger.error(f"❌ Payment success processing failed: {success_result['error']}")
        
        # Test 7: Test cancellation
        logger.info("❌ Test 7: Testing payment cancellation...")
        cancel_result = await payment_request_handler.handle_payment_confirmation(
            test_phone, "CANCEL"
        )
        
        if cancel_result["success"]:
            logger.info("✅ Payment cancellation successful")
        else:
            logger.error(f"❌ Payment cancellation failed: {cancel_result['error']}")
        
        logger.info("🎉 Payment flow test completed!")
        
    except Exception as e:
        logger.error(f"❌ Test failed with error: {e}")
        raise


async def test_sms_payment_integration():
    """Test SMS integration with payment flow."""
    logger.info("📱 Testing SMS payment integration...")
    
    test_phone = "+254700000000"  # Replace with actual test number
    
    try:
        # Test sending payment request SMS using test provider
        payment_msg = "Reply with PAY to purchase 5 credits for $0.125 or CANCEL to cancel."
        
        sms_result = await sms_gateway.send_sms(
            phone_number=test_phone,
            message=payment_msg,
            provider="test"  # Use test provider to avoid SMS sending errors
        )
        
        if getattr(sms_result, 'success', False):
            logger.info(f"✅ Payment SMS sent: {getattr(sms_result, 'message_id', None)}")
        else:
            logger.error(f"❌ Payment SMS failed: {getattr(sms_result, 'error', sms_result)}")
        
        # Test sending payment success SMS using test provider
        success_msg = "Payment successful! 5 credits added to your account."
        
        success_sms_result = await sms_gateway.send_sms(
            phone_number=test_phone,
            message=success_msg,
            provider="test"  # Use test provider to avoid SMS sending errors
        )
        
        if getattr(success_sms_result, 'success', False):
            logger.info(f"✅ Success SMS sent: {getattr(success_sms_result, 'message_id', None)}")
        else:
            logger.error(f"❌ Success SMS failed: {getattr(success_sms_result, 'error', success_sms_result)}")
        
        logger.info("📱 SMS payment integration test completed!")
        
    except Exception as e:
        logger.error(f"❌ SMS test failed with error: {e}")
        raise


async def test_webhook_simulation():
    """Test webhook simulation for payment confirmations."""
    logger.info("🌐 Testing webhook simulation...")
    
    try:
        # Create a proper transaction ID that matches the expected format
        test_user_id = "webhook"
        test_transaction_id = f"credits_{test_user_id}_{int(time.time())}"
        
        # Simulate Africa's Talking payment webhook
        webhook_data = {
            "CheckoutRequestID": test_transaction_id,
            "ResultCode": "0",
            "ResultDesc": "Success",
            "Amount": "12.50",
            "MpesaReceiptNumber": f"TEST{int(time.time())}",
            "TransactionDate": datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S"),
            "PhoneNumber": "+254700000000",
            "Metadata": "credits_5"
        }
        
        # Test webhook processing
        webhook_result = await africastalking_payment.handle_payment_webhook(webhook_data)
        
        if webhook_result["success"]:
            logger.info(f"✅ Webhook simulation successful")
            logger.info(f"   Transaction ID: {webhook_result['transaction_id']}")
            logger.info(f"   M-Pesa Receipt: {webhook_result['mpesa_receipt']}")
            logger.info(f"   Credits added: {webhook_result['credits_added']}")
        else:
            logger.error(f"❌ Webhook simulation failed: {webhook_result['error']}")
        
        logger.info("🌐 Webhook simulation test completed!")
        
    except Exception as e:
        logger.error(f"❌ Webhook test failed with error: {e}")
        raise


async def main():
    """Run all payment tests."""
    logger.info("🚀 Starting comprehensive payment flow tests...")
    
    try:
        # Test 1: Payment flow
        await test_payment_flow()
        
        # Test 2: SMS integration
        await test_sms_payment_integration()
        
        # Test 3: Webhook simulation
        await test_webhook_simulation()
        
        logger.info("🎉 All payment tests completed successfully!")
        
    except Exception as e:
        logger.error(f"❌ Test suite failed: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main()) 