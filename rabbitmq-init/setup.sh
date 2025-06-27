#!/bin/bash

# RabbitMQ Initialization Script for SMS AI Service
# Sets up queues, exchanges, and bindings for SMS processing

set -e

echo "🐰 Initializing RabbitMQ for SMS AI Service..."

# Wait for RabbitMQ to be ready
echo "⏳ Waiting for RabbitMQ to be ready..."
until curl -f http://localhost:15672/api/overview -u admin:password123 >/dev/null 2>&1; do
    echo "   Waiting for RabbitMQ management interface..."
    sleep 2
done

echo "✅ RabbitMQ is ready!"

# Create exchanges
echo "📬 Creating exchanges..."

# Main SMS processing exchange
rabbitmqadmin -u admin -p password123 declare exchange name=sms.direct type=direct durable=true

# Delayed message exchange for retry logic
rabbitmqadmin -u admin -p password123 declare exchange name=sms.delayed type=x-delayed-message arguments='{"x-delayed-type":"direct"}' durable=true

# Dead letter exchange for failed messages
rabbitmqadmin -u admin -p password123 declare exchange name=sms.dlx type=direct durable=true

# Create queues
echo "📥 Creating queues..."

# Incoming SMS processing queue
rabbitmqadmin -u admin -p password123 declare queue name=sms.incoming durable=true arguments='{"x-dead-letter-exchange":"sms.dlx","x-dead-letter-routing-key":"failed","x-max-retries":3}'

# Outgoing SMS processing queue
rabbitmqadmin -u admin -p password123 declare queue name=sms.outgoing durable=true arguments='{"x-dead-letter-exchange":"sms.dlx","x-dead-letter-routing-key":"failed","x-max-retries":3}'

# AI processing queue
rabbitmqadmin -u admin -p password123 declare queue name=ai.processing durable=true arguments='{"x-dead-letter-exchange":"sms.dlx","x-dead-letter-routing-key":"failed","x-max-retries":3}'

# Memory processing queue
rabbitmqadmin -u admin -p password123 declare queue name=memory.processing durable=true arguments='{"x-dead-letter-exchange":"sms.dlx","x-dead-letter-routing-key":"failed","x-max-retries":3}'

# Payment processing queue
rabbitmqadmin -u admin -p password123 declare queue name=payment.processing durable=true arguments='{"x-dead-letter-exchange":"sms.dlx","x-dead-letter-routing-key":"failed","x-max-retries":3}'

# Retry queue for delayed processing
rabbitmqadmin -u admin -p password123 declare queue name=sms.retry durable=true

# Dead letter queue for failed messages
rabbitmqadmin -u admin -p password123 declare queue name=sms.failed durable=true

# Create bindings
echo "🔗 Creating bindings..."

# Bind queues to exchanges
rabbitmqadmin -u admin -p password123 declare binding source=sms.direct destination=sms.incoming routing_key=incoming
rabbitmqadmin -u admin -p password123 declare binding source=sms.direct destination=sms.outgoing routing_key=outgoing
rabbitmqadmin -u admin -p password123 declare binding source=sms.direct destination=ai.processing routing_key=ai.process
rabbitmqadmin -u admin -p password123 declare binding source=sms.direct destination=memory.processing routing_key=memory.process
rabbitmqadmin -u admin -p password123 declare binding source=sms.direct destination=payment.processing routing_key=payment.process

# Bind retry queue to delayed exchange
rabbitmqadmin -u admin -p password123 declare binding source=sms.delayed destination=sms.retry routing_key=retry

# Bind failed queue to dead letter exchange
rabbitmqadmin -u admin -p password123 declare binding source=sms.dlx destination=sms.failed routing_key=failed

echo "✅ RabbitMQ initialization completed!"
echo ""
echo "📊 Queue Summary:"
echo "   📥 sms.incoming      - Processes incoming SMS messages"
echo "   📤 sms.outgoing      - Processes outgoing SMS messages"
echo "   🤖 ai.processing     - Handles AI query processing"
echo "   🧠 memory.processing - Manages memory operations"
echo "   💰 payment.processing- Handles payment transactions"
echo "   🔄 sms.retry         - Retry queue for delayed processing"
echo "   ❌ sms.failed        - Dead letter queue for failed messages"
echo ""
echo "🌐 RabbitMQ Management: http://localhost:15672"
echo "   Username: admin"
echo "   Password: password123"