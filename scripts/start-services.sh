#!/bin/bash

# Start Services Script for SMS-Based AI Chat Service
# Uses docker-compose to start all required services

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

# Check if docker-compose is available
if ! command -v docker-compose >/dev/null 2>&1; then
    log_error "docker-compose is not installed"
    log_info "Please install docker-compose and try again"
    exit 1
fi

# Check if .env file exists
if [ ! -f ".env" ]; then
    log_warning ".env file not found"
    log_info "Creating .env file from template..."
    if [ -f ".env.example" ]; then
        cp .env.example .env
        log_success ".env file created from template"
        log_warning "Please edit .env file with your API keys"
    else
        log_error ".env.example not found"
        log_info "Please run ./setup.sh first to create .env file"
        exit 1
    fi
fi

# Function to check service health
check_service_health() {
    local service=$1
    local port=$2
    local max_attempts=30
    
    log_info "Checking $service health..."
    
    for i in $(seq 1 $max_attempts); do
        if nc -z localhost $port 2>/dev/null; then
            log_success "$service is healthy (port $port)"
            return 0
        fi
        
        if [ $i -eq $max_attempts ]; then
            log_error "$service failed to start within timeout"
            return 1
        fi
        
        log_info "Attempt $i/$max_attempts: Waiting for $service..."
        sleep 2
    done
}

# Main function
main() {
    echo "📱 SMS-Based AI Chat Service - Starting Services"
    echo "================================================"
    echo
    
    # Change to script directory
    cd "$(dirname "$0")/.."
    
    # Stop any existing services
    log_info "Stopping any existing services..."
    docker-compose down 2>/dev/null || true
    
    # Start services
    log_info "Starting services with docker-compose..."
    docker-compose up -d
    
    if [ $? -ne 0 ]; then
        log_error "Failed to start services"
        exit 1
    fi
    
    log_success "Services started successfully"
    echo
    
    # Wait for services to be ready
    log_info "Waiting for services to be ready..."
    sleep 10
    
    # Check service health
    local failed_checks=0
    
    if ! check_service_health "MongoDB" 27017; then
        ((failed_checks++))
    fi
    
    if ! check_service_health "Redis" 6379; then
        ((failed_checks++))
    fi
    
    if ! check_service_health "ChromaDB" 8001; then
        ((failed_checks++))
    fi
    
    if ! check_service_health "RabbitMQ" 5672; then
        ((failed_checks++))
    fi
    
    # Check RabbitMQ Management UI
    if ! check_service_health "RabbitMQ Management" 15672; then
        ((failed_checks++))
    fi
    
    echo
    echo "🎉 Service Status Summary"
    echo "========================"
    
    if [ $failed_checks -eq 0 ]; then
        log_success "All services are healthy!"
        echo
        echo "📊 Service URLs:"
        echo "   MongoDB: mongodb://admin:password123@localhost:27017/sms_ai_service"
        echo "   Redis: redis://localhost:6379/0"
        echo "   ChromaDB: http://localhost:8001"
        echo "   RabbitMQ: amqp://admin:password123@localhost:5672/sms_ai_service"
        echo "   RabbitMQ Management: http://localhost:15672 (admin/password123)"
        echo
        echo "🚀 Next steps:"
        echo "   1. Start the application: ./start.sh"
        echo "   2. Check health: ./scripts/health_check.sh"
        echo "   3. Monitor logs: docker-compose logs -f"
    else
        log_error "$failed_checks services failed to start properly"
        echo
        echo "🔍 Troubleshooting:"
        echo "   1. Check logs: docker-compose logs"
        echo "   2. Restart services: docker-compose restart"
        echo "   3. Rebuild: docker-compose up --build -d"
        exit 1
    fi
}

# Parse command line arguments
case "${1:-}" in
    -h|--help)
        echo "Usage: $0 [options]"
        echo ""
        echo "Options:"
        echo "  -h, --help     Show this help message"
        echo "  --rebuild      Rebuild all containers"
        echo "  --logs         Show logs after starting"
        echo ""
        echo "Examples:"
        echo "  $0              # Start services normally"
        echo "  $0 --rebuild    # Rebuild and start services"
        echo "  $0 --logs       # Start services and show logs"
        exit 0
        ;;
    --rebuild)
        log_info "Rebuilding services..."
        docker-compose down
        docker-compose build --no-cache
        ;;
    --logs)
        main
        echo
        log_info "Showing service logs (Ctrl+C to exit)..."
        docker-compose logs -f
        exit 0
        ;;
    "")
        ;;
    *)
        log_error "Unknown option: $1"
        echo "Use --help for usage information"
        exit 1
        ;;
esac

# Run main function
main 