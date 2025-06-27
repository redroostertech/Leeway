#!/bin/bash

# 🔍 SMS-Based AI Chat Service Health Check Script
# Monitors SMS gateway, AI providers, and system health
# 
# For a visual web interface, visit: http://localhost:1738/api/v1/health-monitor

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
BASE_URL="${SMS_AI_BASE_URL:-http://localhost:1738}"
ALERT_EMAIL="${ALERT_EMAIL:-}"
LOG_FILE="${LOG_FILE:-/tmp/sms_ai_health_check.log}"
CHECK_NGROK="${CHECK_NGROK:-false}"

# Functions
log() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') - $1" | tee -a "$LOG_FILE"
}

check_service() {
    local service_name="$1"
    local endpoint="$2"
    local expected_field="$3"
    
    echo -e "${BLUE}Checking $service_name...${NC}"
    
    local response=$(curl -s --connect-timeout 10 "$BASE_URL$endpoint" 2>/dev/null || echo '{"error": "connection_failed"}')
    local status=$(echo "$response" | jq -r ".$expected_field // false" 2>/dev/null || echo "false")
    
    if [ "$status" = "true" ]; then
        echo -e "${GREEN}✅ $service_name: Healthy${NC}"
        return 0
    else
        echo -e "${RED}❌ $service_name: Failed${NC}"
        echo "   Response: $response"
        return 1
    fi
}

send_alert() {
    local message="$1"
    log "ALERT: $message"
    
    if [ -n "$ALERT_EMAIL" ]; then
        echo "$message" | mail -s "SMS AI Service Health Alert" "$ALERT_EMAIL" 2>/dev/null || true
    fi
    
    # You can add other notification methods here:
    # - Slack webhook
    # - Discord webhook  
    # - SMS via Africa's Talking/Twilio
    # - etc.
}

check_ngrok_status() {
    echo -e "${BLUE}Checking ngrok tunnel...${NC}"
    
    # Check if ngrok is running
    if ! pgrep -f ngrok >/dev/null; then
        echo -e "${YELLOW}⚠️  ngrok is not running${NC}"
        log "WARNING: ngrok tunnel is not active"
        return 1
    fi
    
    # Check ngrok API
    local ngrok_response=$(curl -s http://localhost:4040/api/tunnels 2>/dev/null || echo '{"error": "connection_failed"}')
    local tunnel_url=$(echo "$ngrok_response" | jq -r '.tunnels[]?.public_url // "null"' 2>/dev/null || echo "null")
    
    if [ "$tunnel_url" != "null" ] && [ -n "$tunnel_url" ]; then
        echo -e "${GREEN}✅ ngrok tunnel: Active${NC}"
        echo "   URL: $tunnel_url"
        
        # Test webhook endpoints
        local at_webhook="$tunnel_url/api/v1/webhooks/sms/at"
        local twilio_webhook="$tunnel_url/api/v1/webhooks/sms/twilio"
        
        # Test Africa's Talking webhook
        local at_response=$(curl -s --connect-timeout 5 "$at_webhook" 2>/dev/null || echo '{"error": "connection_failed"}')
        if echo "$at_response" | jq -e . >/dev/null 2>&1; then
            echo -e "${GREEN}✅ Africa's Talking webhook: Accessible${NC}"
        else
            echo -e "${RED}❌ Africa's Talking webhook: Failed${NC}"
            send_alert "Africa's Talking webhook is not accessible"
            return 1
        fi
        
        # Test Twilio webhook
        local twilio_response=$(curl -s --connect-timeout 5 "$twilio_webhook" 2>/dev/null || echo '{"error": "connection_failed"}')
        if echo "$twilio_response" | jq -e . >/dev/null 2>&1; then
            echo -e "${GREEN}✅ Twilio webhook: Accessible${NC}"
        else
            echo -e "${RED}❌ Twilio webhook: Failed${NC}"
            send_alert "Twilio webhook is not accessible"
            return 1
        fi
        
        return 0
    else
        echo -e "${RED}❌ ngrok tunnel: Not established${NC}"
        send_alert "ngrok tunnel is not established"
        return 1
    fi
}

# Main health checks
main() {
    echo -e "${BLUE}🔍 SMS-Based AI Chat Service Health Check${NC}"
    echo "Time: $(date)"
    echo "Base URL: $BASE_URL"
    echo "----------------------------------------"
    
    local failed_checks=0
    
    # Basic service health
    local health_response=$(curl -s --connect-timeout 10 "$BASE_URL/api/v1/health" 2>/dev/null || echo '{"error": "connection_failed"}')
    local health_status=$(echo "$health_response" | jq -r '.status // "unknown"' 2>/dev/null || echo "unknown")
    
    if [ "$health_status" = "healthy" ]; then
        echo -e "${GREEN}✅ Backend Service: Healthy${NC}"
    else
        echo -e "${RED}❌ Backend Service: Failed${NC}"
        echo "   Response: $health_response"
        send_alert "Backend service is not responding"
        ((failed_checks++))
    fi
    
    # ngrok tunnel status (for development/testing)
    if [ "$CHECK_NGROK" = "true" ]; then
        if ! check_ngrok_status; then
            echo -e "${YELLOW}⚠️  ngrok tunnel check failed${NC}"
            # Don't count ngrok failures as critical
        fi
    else
        echo -e "${BLUE}Skipping ngrok check (use --ngrok to enable)${NC}"
    fi
    
    # SMS Gateway Status
    if ! check_service "SMS Gateway" "/api/v1/admin/sms-gateway-status" "data.service_available"; then
        send_alert "SMS gateway is not responding - Africa's Talking/Twilio may be down"
        ((failed_checks++))
    fi
    
    # AI Providers Status
    echo -e "${BLUE}Checking AI providers...${NC}"
    local ai_providers=$(curl -s "$BASE_URL/api/v1/admin/ai-providers" 2>/dev/null | jq -r '.data // {}' 2>/dev/null || echo '{}')
    
    # Check individual AI providers
    for provider in gemini-flash claude-haiku gpt-4o-mini; do
        local provider_status=$(echo "$ai_providers" | jq -r ".$provider // false" 2>/dev/null || echo "false")
        if [ "$provider_status" = "true" ]; then
            echo -e "${GREEN}✅ $provider: Healthy${NC}"
        else
            echo -e "${RED}❌ $provider: Failed${NC}"
            send_alert "AI provider '$provider' is not responding"
            ((failed_checks++))
        fi
    done
    
    # System health components
    echo -e "${BLUE}Checking system components...${NC}"
    local system_health=$(curl -s "$BASE_URL/api/v1/admin/dashboard" 2>/dev/null | jq -r '.data.system_health // {}' 2>/dev/null || echo '{}')
    
    # Check individual components
    for component in mongodb redis chromadb rabbitmq; do
        local component_status=$(echo "$system_health" | jq -r ".$component // false" 2>/dev/null || echo "false")
        if [ "$component_status" = "true" ]; then
            echo -e "${GREEN}✅ $component: Healthy${NC}"
        else
            echo -e "${RED}❌ $component: Failed${NC}"
            send_alert "System component '$component' is not healthy"
            ((failed_checks++))
        fi
    done
    
    # Memory System Status
    echo -e "${BLUE}Checking memory system...${NC}"
    local memory_status=$(curl -s "$BASE_URL/api/v1/admin/memory-status" 2>/dev/null | jq -r '.data // {}' 2>/dev/null || echo '{}')
    
    for memory_layer in working episodic semantic meta; do
        local layer_status=$(echo "$memory_status" | jq -r ".$memory_layer // false" 2>/dev/null || echo "false")
        if [ "$layer_status" = "true" ]; then
            echo -e "${GREEN}✅ $memory_layer memory: Healthy${NC}"
        else
            echo -e "${RED}❌ $memory_layer memory: Failed${NC}"
            send_alert "Memory layer '$memory_layer' is not healthy"
            ((failed_checks++))
        fi
    done
    
    # Rate limit check
    echo -e "${BLUE}Checking rate limits...${NC}"
    local rate_limits=$(curl -s "$BASE_URL/api/v1/admin/rate-limits" 2>/dev/null | jq -r '.data // {}' 2>/dev/null || echo '{}')
    local sms_limited=$(echo "$rate_limits" | jq -r '.sms.limited // false' 2>/dev/null || echo "false")
    local ai_limited=$(echo "$rate_limits" | jq -r '.ai.limited // false' 2>/dev/null || echo "false")
    
    if [ "$sms_limited" = "true" ]; then
        echo -e "${YELLOW}⚠️  SMS rate limit active${NC}"
        log "WARNING: SMS rate limit is active"
    else
        echo -e "${GREEN}✅ SMS rate limits: Normal${NC}"
    fi
    
    if [ "$ai_limited" = "true" ]; then
        echo -e "${YELLOW}⚠️  AI rate limit active${NC}"
        log "WARNING: AI rate limit is active"
    else
        echo -e "${GREEN}✅ AI rate limits: Normal${NC}"
    fi
    
    # SMS Queue status
    echo -e "${BLUE}Checking SMS queues...${NC}"
    local queue_stats=$(curl -s "$BASE_URL/api/v1/admin/queue-stats" 2>/dev/null | jq -r '.data // {}' 2>/dev/null || echo '{}')
    local total_messages=$(echo "$queue_stats" | jq -r '.total_messages // 0' 2>/dev/null || echo "0")
    local failed_messages=$(echo "$queue_stats" | jq -r '.failed_messages // 0' 2>/dev/null || echo "0")
    
    echo -e "${GREEN}✅ Total queued messages: $total_messages${NC}"
    if [ "$failed_messages" -gt 0 ]; then
        echo -e "${YELLOW}⚠️  Failed messages: $failed_messages${NC}"
        log "WARNING: $failed_messages failed SMS messages in queue"
    fi
    
    # Cost tracking
    echo -e "${BLUE}Checking cost tracking...${NC}"
    local cost_stats=$(curl -s "$BASE_URL/api/v1/admin/cost-stats" 2>/dev/null | jq -r '.data // {}' 2>/dev/null || echo '{}')
    local daily_cost=$(echo "$cost_stats" | jq -r '.daily_cost // 0' 2>/dev/null || echo "0")
    local monthly_cost=$(echo "$cost_stats" | jq -r '.monthly_cost // 0' 2>/dev/null || echo "0")
    
    echo -e "${GREEN}✅ Daily cost: \$$daily_cost${NC}"
    echo -e "${GREEN}✅ Monthly cost: \$$monthly_cost${NC}"
    
    # Summary
    echo "----------------------------------------"
    if [ $failed_checks -eq 0 ]; then
        echo -e "${GREEN}🎉 All systems healthy!${NC}"
        log "Health check passed: All systems healthy"
    else
        echo -e "${RED}❌ $failed_checks checks failed${NC}"
        log "Health check failed: $failed_checks issues detected"
        exit 1
    fi
}

# Usage information
usage() {
    echo "Usage: $0 [options]"
    echo ""
    echo "Options:"
    echo "  -h, --help     Show this help message"
    echo "  -v, --verbose  Verbose output"
    echo "  -q, --quiet    Quiet mode (errors only)"
    echo "  --ngrok         Enable ngrok check"
    echo ""
    echo "Environment Variables:"
    echo "  SMS_AI_BASE_URL    Base URL for the SMS-Based AI Chat Service (default: http://localhost:1738)"
    echo "  ALERT_EMAIL    Email address for alerts"
    echo "  LOG_FILE       Log file path (default: /tmp/sms_ai_health_check.log)"
    echo ""
    echo "Examples:"
    echo "  $0                                    # Basic health check"
    echo "  SMS_AI_BASE_URL=https://sms.example.com $0 # Check remote instance"
    echo "  ALERT_EMAIL=admin@example.com $0      # Enable email alerts"
    echo "  $0 --ngrok                           # Include ngrok tunnel check"
    echo "  $0 --verbose                         # Verbose output"
    echo ""
    echo "Web Interface:"
    echo "  http://localhost:1738/api/v1/health-monitor  # Visual health dashboard"
}

# Command line argument parsing
while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            usage
            exit 0
            ;;
        -v|--verbose)
            set -x
            shift
            ;;
        -q|--quiet)
            exec 2>/dev/null
            shift
            ;;
        --ngrok)
            CHECK_NGROK="true"
            shift
            ;;
        *)
            echo "Unknown option: $1"
            usage
            exit 1
            ;;
    esac
done

# Check dependencies
if ! command -v curl &> /dev/null; then
    echo "Error: curl is required but not installed."
    exit 1
fi

if ! command -v jq &> /dev/null; then
    echo "Error: jq is required but not installed."
    echo "Install with: brew install jq (macOS) or apt-get install jq (Ubuntu)"
    exit 1
fi

# Run main function
main 