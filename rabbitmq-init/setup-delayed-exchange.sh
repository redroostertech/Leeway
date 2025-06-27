#!/bin/bash

# RabbitMQ Initialization Script for SMS-Based AI Chat Service
# Sets up delayed message exchange plugin and service-specific configurations

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

log_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

log_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

log_error() {
    echo -e "${RED}❌ $1${NC}"
}

# Wait for RabbitMQ to be ready
log_info "Waiting for RabbitMQ to start..."
for i in {1..30}; do
    if rabbitmq-diagnostics ping >/dev/null 2>&1; then
        log_success "RabbitMQ is ready"
        break
    fi
    if [ $i -eq 30 ]; then
        log_error "RabbitMQ failed to start within timeout"
        exit 1
    fi
    log_info "Attempt $i/30: Waiting for RabbitMQ..."
    sleep 2
done

# Wait a bit more for RabbitMQ to fully initialize
sleep 5

# Enable the delayed message exchange plugin
log_info "Enabling delayed message exchange plugin..."
if rabbitmq-plugins enable rabbitmq_delayed_message_exchange; then
    log_success "Delayed message exchange plugin enabled"
else
    log_error "Failed to enable delayed message exchange plugin"
    exit 1
fi

# Wait for the plugin to be loaded
log_info "Waiting for plugin to be loaded..."
sleep 5

# Create virtual host for SMS AI service
log_info "Creating virtual host for SMS AI service..."
if rabbitmqctl add_vhost sms_ai_service; then
    log_success "Virtual host 'sms_ai_service' created"
else
    log_warning "Virtual host 'sms_ai_service' may already exist"
fi

# Set permissions for admin user on the virtual host
log_info "Setting permissions for admin user..."
if rabbitmqctl set_permissions -p sms_ai_service admin ".*" ".*" ".*"; then
    log_success "Permissions set for admin user"
else
    log_error "Failed to set permissions for admin user"
    exit 1
fi

# Create exchanges for SMS AI service
log_info "Creating exchanges for SMS AI service..."

# Main SMS processing exchange
rabbitmqadmin declare exchange name=sms.processing type=direct durable=true

# Delayed SMS exchange for retries
rabbitmqadmin declare exchange name=sms.delayed type=x-delayed-message durable=true arguments='{"x-delayed-type": "direct"}'

# AI processing exchange
rabbitmqadmin declare exchange name=ai.processing type=direct durable=true

# Cost tracking exchange
rabbitmqadmin declare exchange name=cost.tracking type=fanout durable=true

# Memory system exchange
rabbitmqadmin declare exchange name=memory.system type=topic durable=true

log_success "Exchanges created successfully"

# Create queues for SMS AI service
log_info "Creating queues for SMS AI service..."

# SMS processing queues
rabbitmqadmin declare queue name=sms.incoming durable=true
rabbitmqadmin declare queue name=sms.outgoing durable=true
rabbitmqadmin declare queue name=sms.retry durable=true
rabbitmqadmin declare queue name=sms.failed durable=true

# AI processing queues
rabbitmqadmin declare queue name=ai.gemini-flash durable=true
rabbitmqadmin declare queue name=ai.claude-haiku durable=true
rabbitmqadmin declare queue name=ai.gpt-4o-mini durable=true

# Memory system queues
rabbitmqadmin declare queue name=memory.working durable=true
rabbitmqadmin declare queue name=memory.episodic durable=true
rabbitmqadmin declare queue name=memory.semantic durable=true
rabbitmqadmin declare queue name=memory.meta durable=true

# Cost tracking queue
rabbitmqadmin declare queue name=cost.tracking durable=true

log_success "Queues created successfully"

# Bind queues to exchanges
log_info "Binding queues to exchanges..."

# SMS processing bindings
rabbitmqadmin declare binding source=sms.processing destination=sms.incoming routing_key=sms.incoming
rabbitmqadmin declare binding source=sms.processing destination=sms.outgoing routing_key=sms.outgoing
rabbitmqadmin declare binding source=sms.delayed destination=sms.retry routing_key=sms.retry

# AI processing bindings
rabbitmqadmin declare binding source=ai.processing destination=ai.gemini-flash routing_key=gemini-flash
rabbitmqadmin declare binding source=ai.processing destination=ai.claude-haiku routing_key=claude-haiku
rabbitmqadmin declare binding source=ai.processing destination=ai.gpt-4o-mini routing_key=gpt-4o-mini

# Memory system bindings
rabbitmqadmin declare binding source=memory.system destination=memory.working routing_key=memory.working
rabbitmqadmin declare binding source=memory.system destination=memory.episodic routing_key=memory.episodic
rabbitmqadmin declare binding source=memory.system destination=memory.semantic routing_key=memory.semantic
rabbitmqadmin declare binding source=memory.system destination=memory.meta routing_key=memory.meta

# Cost tracking binding
rabbitmqadmin declare binding source=cost.tracking destination=cost.tracking

log_success "Queue bindings created successfully"

# Set up policies for message TTL and dead letter handling
log_info "Setting up message policies..."

# Policy for failed messages
rabbitmqctl set_policy -p sms_ai_service \
    "failed-message-policy" \
    ".*\.failed" \
    '{"dead-letter-exchange": "sms.delayed", "dead-letter-routing-key": "sms.retry", "message-ttl": 300000}' \
    --apply-to queues

# Policy for retry messages
rabbitmqctl set_policy -p sms_ai_service \
    "retry-message-policy" \
    ".*\.retry" \
    '{"message-ttl": 60000}' \
    --apply-to queues

log_success "Message policies configured"

# Verify setup
log_info "Verifying RabbitMQ setup..."
if rabbitmq-diagnostics ping >/dev/null 2>&1; then
    log_success "RabbitMQ is healthy"
else
    log_error "RabbitMQ health check failed"
    exit 1
fi

# List exchanges and queues for verification
log_info "RabbitMQ setup verification:"
echo "Exchanges:"
rabbitmqadmin list exchanges name type durable

echo ""
echo "Queues:"
rabbitmqadmin list queues name durable messages

log_success "RabbitMQ delayed message exchange plugin and SMS AI service setup completed successfully"
log_info "RabbitMQ Management UI: http://localhost:15672 (admin/password123)"
log_info "Virtual Host: sms_ai_service"
log_info "Delayed Message Exchange: sms.delayed"
