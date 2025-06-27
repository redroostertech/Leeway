#!/bin/bash

# Install rabbitmqadmin for RabbitMQ management
# This script installs rabbitmqadmin for use in RabbitMQ initialization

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

# Check if rabbitmqadmin is already installed
if command -v rabbitmqadmin >/dev/null 2>&1; then
    log_info "rabbitmqadmin is already installed"
    exit 0
fi

log_info "Installing rabbitmqadmin..."

# Download rabbitmqadmin
if curl -o /usr/local/bin/rabbitmqadmin https://raw.githubusercontent.com/rabbitmq/rabbitmq-management/v3.12.0/bin/rabbitmqadmin; then
    log_success "Downloaded rabbitmqadmin"
else
    log_error "Failed to download rabbitmqadmin"
    exit 1
fi

# Make it executable
if chmod +x /usr/local/bin/rabbitmqadmin; then
    log_success "Made rabbitmqadmin executable"
else
    log_error "Failed to make rabbitmqadmin executable"
    exit 1
fi

# Test installation
if rabbitmqadmin --help >/dev/null 2>&1; then
    log_success "rabbitmqadmin installed successfully"
else
    log_error "rabbitmqadmin installation test failed"
    exit 1
fi

log_info "rabbitmqadmin is ready for use" 