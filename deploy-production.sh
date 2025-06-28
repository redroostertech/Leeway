#!/bin/bash

# Production Deployment Script for SMS-Based AI Chat Service
# This script handles the complete production deployment process

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
SERVICE_NAME="sms-ai-service"
DOCKER_IMAGE="leeway-ai/sms-ai-service:latest"
ENVIRONMENT="production"

echo -e "${BLUE}🚀 Starting Production Deployment for SMS AI Service${NC}"

# Function to print colored output
print_status() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

# Check if running as root
if [[ $EUID -eq 0 ]]; then
   print_error "This script should not be run as root"
   exit 1
fi

# Check if .env.production exists
if [ ! -f ".env.production" ]; then
    print_error "Production environment file (.env.production) not found!"
    echo "Please copy env.production.template to .env.production and configure it."
    exit 1
fi

# Validate environment file
print_status "Validating production environment configuration..."

# Check for required environment variables
required_vars=(
    "MONGODB_URL"
    "REDIS_URL"
    "AFRICAS_TALKING_API_KEY"
    "AFRICAS_TALKING_USERNAME"
    "SMS_WEBHOOK_SECRET"
    "SECRET_KEY"
    "JWT_SECRET_KEY"
    "ADMIN_PASSWORD"
    "SUPER_ADMIN_PASSWORD"
)

for var in "${required_vars[@]}"; do
    if ! grep -q "^${var}=" .env.production; then
        print_error "Missing required environment variable: $var"
        exit 1
    fi
    
    # Check for placeholder values
    if grep -q "^${var}=.*your_.*_here" .env.production; then
        print_error "Please configure $var in .env.production"
        exit 1
    fi
done

print_status "Environment configuration validated"

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    print_error "Docker is not running. Please start Docker and try again."
    exit 1
fi

# Check if Docker Compose is available
if ! command -v docker-compose &> /dev/null; then
    print_error "Docker Compose is not installed. Please install it and try again."
    exit 1
fi

# Stop existing services
print_status "Stopping existing services..."
docker-compose down --remove-orphans || true

# Pull latest images
print_status "Pulling latest Docker images..."
docker-compose pull

# Build production image
print_status "Building production Docker image..."
docker-compose -f docker-compose.yml build --no-cache

# Run database migrations (if any)
print_status "Running database migrations..."
# TODO: Add database migration commands here

# Start services
print_status "Starting production services..."
docker-compose -f docker-compose.yml up -d

# Wait for services to be ready
print_status "Waiting for services to be ready..."
sleep 30

# Health check
print_status "Performing health checks..."

# Check if the main service is responding
for i in {1..10}; do
    if curl -f http://localhost:1738/health > /dev/null 2>&1; then
        print_status "Main service is healthy"
        break
    else
        if [ $i -eq 10 ]; then
            print_error "Main service health check failed after 10 attempts"
            docker-compose logs --tail=50
            exit 1
        fi
        print_warning "Health check attempt $i failed, retrying..."
        sleep 10
    fi
done

# Check detailed health
print_status "Performing detailed health check..."
if curl -f http://localhost:1738/health/detailed > /dev/null 2>&1; then
    print_status "Detailed health check passed"
else
    print_warning "Detailed health check failed, but service is running"
fi

# Check readiness
print_status "Checking service readiness..."
if curl -f http://localhost:1738/health/ready > /dev/null 2>&1; then
    print_status "Service is ready to receive traffic"
else
    print_error "Service is not ready"
    docker-compose logs --tail=50
    exit 1
fi

# Display service information
print_status "Deployment completed successfully!"
echo ""
echo -e "${BLUE}Service Information:${NC}"
echo "  Service URL: http://localhost:1738"
echo "  Health Check: http://localhost:1738/health"
echo "  API Documentation: http://localhost:1738/docs"
echo "  Admin Dashboard: http://localhost:1738/static/admin"
echo ""
echo -e "${BLUE}Useful Commands:${NC}"
echo "  View logs: docker-compose logs -f"
echo "  Stop services: docker-compose down"
echo "  Restart services: docker-compose restart"
echo "  Update services: ./deploy-production.sh"
echo ""

# Check for any warnings in logs
print_status "Checking for deployment warnings..."
if docker-compose logs | grep -i "warning\|error" | head -5; then
    print_warning "Some warnings/errors detected in logs. Check with: docker-compose logs"
else
    print_status "No immediate warnings detected"
fi

echo -e "${GREEN}🎉 Production deployment completed successfully!${NC}" 