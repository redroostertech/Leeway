#!/bin/bash

# SMS-Based AI Chat Service - Quick Start Script
# Provides a simple way to set up and run the application with ngrok support

set -e  # Exit on any error

# Cleanup function to stop ngrok on exit
cleanup() {
    if [[ "$USE_NGROK" == "true" ]]; then
        echo ""
        echo "🛑 Shutting down..."
        stop_ngrok
    fi
    
    # Note: We don't auto-stop database services on exit since they may be used by other processes
    # Users can manually run: ./start.sh --stop-services
}

# Set trap to call cleanup function on script exit
trap cleanup EXIT INT TERM

# Default values
ENVIRONMENT="dev"
PORT=1738
HOST="127.0.0.1"
WORKERS=1
USE_NGROK=false
NGROK_SUBDOMAIN=""
SKIP_SERVICES=false

# Function to check if a port is in use
check_port() {
    local port=$1
    if lsof -Pi :$port -sTCP:LISTEN -t >/dev/null 2>&1; then
        return 0  # Port is in use
    else
        return 1  # Port is free
    fi
}

# Function to kill processes using a specific port
kill_port() {
    local port=$1
    echo "🔍 Checking port $port..."
    
    if check_port $port; then
        echo "⚠️  Port $port is in use. Finding and terminating processes..."
        
        # Get all process IDs using the port
        local all_pids=$(lsof -i :$port -t 2>/dev/null | sort -u || true)
        local listen_pids=$(lsof -Pi :$port -sTCP:LISTEN -t 2>/dev/null || true)
        
        if [ -n "$all_pids" ] || [ -n "$listen_pids" ]; then
            # Combine both sets of PIDs
            local combined_pids=$(echo -e "$all_pids\n$listen_pids" | sort -u | tr '\n' ' ')
            echo "📋 Found processes using port $port: $combined_pids"
            
            # Try graceful termination first
            echo "🛑 Attempting graceful shutdown (SIGTERM)..."
            for pid in $combined_pids; do
                if [ -n "$pid" ] && kill -0 $pid 2>/dev/null; then
                    if kill -TERM $pid 2>/dev/null; then
                        echo "   Sent SIGTERM to process $pid"
                    fi
                fi
            done
            
            # Wait a moment for graceful shutdown
            sleep 3
            
            # Check if processes are still running and force kill if necessary
            local remaining_pids=$(lsof -i :$port -t 2>/dev/null | sort -u || true)
            if [ -n "$remaining_pids" ]; then
                echo "💀 Some processes still running. Force killing (SIGKILL)..."
                for pid in $remaining_pids; do
                    if [ -n "$pid" ] && kill -0 $pid 2>/dev/null; then
                        if kill -KILL $pid 2>/dev/null; then
                            echo "   Force killed process $pid"
                        fi
                    fi
                done
                sleep 2
            fi
            
            # Final check
            if check_port $port; then
                echo "❌ Warning: Port $port may still be in use. Trying additional cleanup..."
                
                # Try killing any Python processes that might be lingering
                local python_pids=$(ps aux | grep python | grep -E "(uvicorn|fastapi|main\.py)" | grep -v grep | awk '{print $2}' || true)
                if [ -n "$python_pids" ]; then
                    echo "🐍 Found Python web server processes: $python_pids"
                    for pid in $python_pids; do
                        if kill -KILL $pid 2>/dev/null; then
                            echo "   Killed Python process $pid"
                        fi
                    done
                    sleep 1
                fi
                
                # Final final check
                if check_port $port; then
                    echo "⚠️  Port $port still in use. Will try to start anyway..."
                else
                    echo "✅ Port $port is now free after additional cleanup"
                fi
            else
                echo "✅ Port $port is now free"
            fi
        fi
    else
        echo "✅ Port $port is free"
    fi
}

# Function to clean up common application ports
cleanup_ports() {
    echo ""
    echo "🧹 Cleaning up ports..."
    echo "======================"
    
    # Always check the target port
    kill_port $PORT
    
    # Also check common SMS AI service ports to prevent conflicts
    local common_ports=(1738 8000 8001 8002)
    
    for common_port in "${common_ports[@]}"; do
        # Skip if it's the same as our target port (already checked)
        if [ "$common_port" != "$PORT" ]; then
            kill_port $common_port
        fi
    done
    
    echo ""
    echo "🎯 Port cleanup completed. Ready to start on port $PORT"
    echo ""
}

# Function to check if ngrok is installed
check_ngrok() {
    if command -v ngrok &> /dev/null; then
        return 0
    else
        return 1
    fi
}

# Function to check ngrok status
check_ngrok_status() {
    if [ -f ".ngrok_status" ]; then
        local status=$(cat .ngrok_status 2>/dev/null)
        case "$status" in
            "starting")
                echo "🔄 ngrok is starting..."
                return 0
                ;;
            "ready")
                if [ -f ".ngrok_url" ]; then
                    local url=$(cat .ngrok_url 2>/dev/null)
                    echo "✅ ngrok is ready: $url"
                    return 0
                else
                    echo "⚠️  ngrok status is ready but URL file missing"
                    return 1
                fi
                ;;
            "failed")
                echo "❌ ngrok failed to start"
                return 1
                ;;
            "stopped")
                echo "🛑 ngrok is stopped"
                return 1
                ;;
            *)
                echo "❓ ngrok status unknown: $status"
                return 1
                ;;
        esac
    else
        echo "❓ ngrok status file not found"
        return 1
    fi
}

# Function to show webhook URLs
show_webhook_urls() {
    if [ -f ".webhook_url_at" ] && [ -f ".webhook_url_twilio" ]; then
        local at_url=$(cat .webhook_url_at 2>/dev/null)
        local twilio_url=$(cat .webhook_url_twilio 2>/dev/null)
        echo "📞 SMS Webhook URLs:"
        echo "   Africa's Talking: $at_url"
        echo "   Twilio: $twilio_url"
        echo "🌐 ngrok dashboard: http://localhost:4040"
        return 0
    else
        echo "📞 SMS Webhook URLs for production:"
        echo "   Africa's Talking: https://your-domain.com/api/v1/webhooks/sms/at"
        echo "   Twilio: https://your-domain.com/api/v1/webhooks/sms/twilio"
        echo ""
        echo "💡 Start with --dev or --ngrok to get live webhook URLs"
        return 1
    fi
}

# Function to install ngrok
install_ngrok() {
    echo "🔧 Installing ngrok..."
    
    case "$(uname -s)" in
        Darwin*)
            if command -v brew &> /dev/null; then
                brew install ngrok/ngrok/ngrok
            else
                echo "❌ Homebrew not found. Please install ngrok manually:"
                echo "   Visit: https://ngrok.com/download"
                return 1
            fi
            ;;
        Linux*)
            # Download and install ngrok for Linux
            curl -s https://ngrok-agent.s3.amazonaws.com/ngrok.asc | sudo tee /etc/apt/trusted.gpg.d/ngrok.asc >/dev/null
            echo "deb https://ngrok-agent.s3.amazonaws.com buster main" | sudo tee /etc/apt/sources.list.d/ngrok.list
            sudo apt update && sudo apt install ngrok
            ;;
        *)
            echo "❌ Unsupported OS. Please install ngrok manually:"
            echo "   Visit: https://ngrok.com/download"
            return 1
            ;;
    esac
    
    echo "✅ ngrok installed successfully"
    return 0
}

# Function to start ngrok tunnel in new terminal
start_ngrok() {
    local port=$1
    local subdomain_arg=""
    
    if [ -n "$NGROK_SUBDOMAIN" ]; then
        subdomain_arg="--subdomain=$NGROK_SUBDOMAIN"
        echo "🌐 Starting ngrok tunnel with subdomain: $NGROK_SUBDOMAIN"
    else
        echo "🌐 Starting ngrok tunnel for port $port..."
    fi
    
    # Kill any existing ngrok processes and clean up files
    pkill -f ngrok || true
    rm -f .ngrok_url .webhook_url_at .webhook_url_twilio .ngrok_status .ngrok_pid
    sleep 2
    
    # Create status file to indicate ngrok is starting
    echo "starting" > .ngrok_status
    
    # Start ngrok in a new terminal window
    echo "⏳ Starting ngrok in new terminal window..."
    
    case "$(uname -s)" in
        Darwin*)
            # macOS - use Terminal.app with enhanced status tracking
            if [ -n "$subdomain_arg" ]; then
                osascript -e "tell application \"Terminal\" to do script \"echo '🌐 Starting ngrok tunnel for SMS AI Service (Port: $port)' && echo 'Keep this terminal open while using the app' && echo '' && echo 'starting' > .ngrok_status && ngrok http $port $subdomain_arg & NGROK_PID=\\\$! && echo \\\$NGROK_PID > .ngrok_pid && wait \\\$NGROK_PID && echo 'ngrok stopped' > .ngrok_status\""
            else
                osascript -e "tell application \"Terminal\" to do script \"echo '🌐 Starting ngrok tunnel for SMS AI Service (Port: $port)' && echo 'Keep this terminal open while using the app' && echo '' && echo 'starting' > .ngrok_status && ngrok http $port & NGROK_PID=\\\$! && echo \\\$NGROK_PID > .ngrok_pid && wait \\\$NGROK_PID && echo 'ngrok stopped' > .ngrok_status\""
            fi
            ;;
        Linux*)
            # Linux - try different terminal emulators with enhanced status tracking
            local ngrok_cmd="echo 'starting' > .ngrok_status && ngrok http $port & NGROK_PID=\\\$! && echo \\\$NGROK_PID > .ngrok_pid && wait \\\$NGROK_PID && echo 'ngrok stopped' > .ngrok_status"
            if [ -n "$subdomain_arg" ]; then
                ngrok_cmd="echo 'starting' > .ngrok_status && ngrok http $port $subdomain_arg & NGROK_PID=\\\$! && echo \\\$NGROK_PID > .ngrok_pid && wait \\\$NGROK_PID && echo 'ngrok stopped' > .ngrok_status"
            fi
            
            if command -v gnome-terminal &> /dev/null; then
                gnome-terminal -- bash -c "echo '🌐 Starting ngrok tunnel for SMS AI Service (Port: $port)'; echo 'Keep this terminal open while using the app'; echo ''; $ngrok_cmd"
            elif command -v xterm &> /dev/null; then
                xterm -e "bash -c \"echo '🌐 Starting ngrok tunnel for SMS AI Service (Port: $port)'; echo 'Keep this terminal open while using the app'; echo ''; $ngrok_cmd; exec bash\"" &
            elif command -v konsole &> /dev/null; then
                konsole -e bash -c "echo '🌐 Starting ngrok tunnel for SMS AI Service (Port: $port)'; echo 'Keep this terminal open while using the app'; echo ''; $ngrok_cmd; exec bash"
            else
                echo "⚠️  No suitable terminal emulator found. Starting ngrok in background..."
                ngrok http $port $subdomain_arg &
                echo $! > .ngrok_pid
            fi
            ;;
        *)
            echo "⚠️  Unsupported OS for new terminal. Starting ngrok in background..."
            ngrok http $port $subdomain_arg &
            echo $! > .ngrok_pid
            ;;
    esac
    
    echo "   A new terminal window should have opened with ngrok"
    echo "   Waiting for ngrok to establish tunnel..."
    sleep 8
    
    # Enhanced tunnel establishment checking with status tracking
    local ngrok_url
    local api_response
    local tunnel_ready=false
    echo "   Checking ngrok API for tunnel URL..."
    
    # Wait for the tunnel to be established by checking the API
    for i in {1..30}; do
        # Check if ngrok process is still running
        if [ -f ".ngrok_pid" ]; then
            local ngrok_pid=$(cat .ngrok_pid 2>/dev/null)
            if [ -n "$ngrok_pid" ] && ! kill -0 $ngrok_pid 2>/dev/null; then
                echo "❌ ngrok process died unexpectedly"
                echo "failed" > .ngrok_status
                return 1
            fi
        fi
        
        api_response=$(curl -s http://localhost:4040/api/tunnels 2>/dev/null)
        if [ $? -eq 0 ] && [ -n "$api_response" ]; then
            # Try different methods to extract URL
            if command -v jq &> /dev/null; then
                ngrok_url=$(echo "$api_response" | jq -r '.tunnels[]?.public_url' 2>/dev/null | grep https | head -1)
            fi
            
            if [ -z "$ngrok_url" ] || [ "$ngrok_url" = "null" ]; then
                ngrok_url=$(echo "$api_response" | grep -o 'https://[^"]*\.ngrok[^"]*' | head -1)
            fi
            
            if [ -n "$ngrok_url" ] && [ "$ngrok_url" != "null" ]; then
                tunnel_ready=true
                break
            fi
        fi
        
        echo "   Attempt $i/30: Waiting for tunnel..."
        sleep 2
    done
    
    if [ "$tunnel_ready" = "true" ]; then
        echo "ready" > .ngrok_status
        echo "✅ ngrok tunnel established!"
        echo "📡 Public URL: $ngrok_url"
        echo "📞 SMS Webhook URLs:"
        echo "   Africa's Talking: $ngrok_url/api/v1/webhooks/sms/at"
        echo "   Twilio: $ngrok_url/api/v1/webhooks/sms/twilio"
        echo "🌐 ngrok dashboard: http://localhost:4040"
        echo ""
        echo "💡 Keep the ngrok terminal window open while using the app"
        echo ""
        
        # Store the URLs in files
        echo "$ngrok_url" > .ngrok_url
        echo "$ngrok_url/api/v1/webhooks/sms/at" > .webhook_url_at
        echo "$ngrok_url/api/v1/webhooks/sms/twilio" > .webhook_url_twilio
        
        return 0
    else
        echo "failed" > .ngrok_status
        echo "❌ Could not retrieve ngrok URL automatically"
        echo ""
        echo "🌐 Please check the ngrok terminal window or dashboard at:"
        echo "   http://localhost:4040"
        echo ""
        echo "📋 Look for the 'Forwarding' URL (https://....ngrok.io)"
        echo "   Your webhook URLs will be:"
        echo "   Africa's Talking: https://your-url.ngrok.io/api/v1/webhooks/sms/at"
        echo "   Twilio: https://your-url.ngrok.io/api/v1/webhooks/sms/twilio"
        echo ""
        
        # Debug info
        if [ -n "$api_response" ]; then
            echo "🔍 Debug - API Response received:"
            echo "$api_response" | head -3
            echo ""
        fi
        
        read -p "Continue with app startup anyway? [Y/n]: " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Nn]$ ]]; then
            return 1
        else
            echo "✅ Continuing with app startup..."
            return 0
        fi
    fi
}

# Function to check if a service is running
check_service() {
    local service_name=$1
    local port=$2
    
    if nc -z localhost $port 2>/dev/null; then
        echo "✅ $service_name is running on port $port"
        return 0
    else
        echo "❌ $service_name is not running on port $port"
        return 1
    fi
}

# Function to detect docker-compose command
detect_compose_command() {
    if command -v docker-compose &> /dev/null; then
        echo "docker-compose"
    elif command -v docker &> /dev/null && docker compose version &> /dev/null; then
        echo "docker compose"
    else
        echo ""
    fi
}

# Function to start services with docker-compose
start_compose_services() {
    local compose_cmd="$1"
    echo "🚀 Starting services with: $compose_cmd up -d"
    $compose_cmd up -d mongodb redis chromadb rabbitmq
}

# Function to wait for services to start
wait_for_services() {
    echo "⏳ Waiting for services to start..."
    sleep 8
}

# Function to check all services status
check_all_services() {
    echo ""
    echo "🔍 Checking service status..."
    local all_services_ready=true
    
    if check_service "MongoDB" 27017; then
        true
    else
        all_services_ready=false
    fi
    
    if check_service "Redis" 6379; then
        true
    else
        all_services_ready=false
    fi
    
    if check_service "ChromaDB" 8001; then
        true
    else
        all_services_ready=false
    fi
    
    if check_service "RabbitMQ" 5672; then
        true
    else
        all_services_ready=false
    fi
    
    echo ""
    if [ "$all_services_ready" = true ]; then
        echo "✅ All database services are running successfully!"
    else
        echo "⚠️  Some services may still be starting up. Please wait a moment."
    fi
    
    return $([[ "$all_services_ready" == "true" ]] && echo 0 || echo 1)
}

# Function to display service dashboards
show_service_dashboards() {
    echo ""
    echo "🌐 Service dashboards:"
    echo "   📊 RabbitMQ Management: http://localhost:15672 (admin/password123)"
    echo "   🔍 ChromaDB: http://localhost:8001"
    echo ""
}

# Function to start Docker containers using docker-compose
start_docker() {
    echo "📋 Using docker-compose to start services..."
    
    local compose_cmd=$(detect_compose_command)
    if [ -z "$compose_cmd" ]; then
        echo "❌ docker-compose not found. Falling back to individual containers..."
        return 1
    fi
    
    start_compose_services "$compose_cmd"
    wait_for_services
    check_all_services
    show_service_dashboards
    
    return 0
}

# Function to start MongoDB container
start_mongodb_container() {
    if ! check_service "MongoDB" 27017 >/dev/null 2>&1; then
        echo "🍃 Starting MongoDB..."
        docker run -d \
            --name sms-ai-mongo \
            --restart unless-stopped \
            -p 27017:27017 \
            -e MONGO_INITDB_ROOT_USERNAME=admin \
            -e MONGO_INITDB_ROOT_PASSWORD=password123 \
            -e MONGO_INITDB_DATABASE=sms_ai_service \
            -v sms_ai_mongodb_data:/data/db \
            mongo:7 || echo "⚠️  MongoDB container may already exist"
    fi
}

# Function to start Redis container
start_redis_container() {
    if ! check_service "Redis" 6379 >/dev/null 2>&1; then
        echo "🔴 Starting Redis..."
        docker run -d \
            --name sms-ai-redis \
            --restart unless-stopped \
            -p 6379:6379 \
            -v sms_ai_redis_data:/data \
            redis:7-alpine redis-server --appendonly yes || echo "⚠️  Redis container may already exist"
    fi
}

# Function to start ChromaDB container
start_chromadb_container() {
    if ! check_service "ChromaDB" 8001 >/dev/null 2>&1; then
        echo "🎨 Starting ChromaDB..."
        docker run -d \
            --name sms-ai-chroma \
            --restart unless-stopped \
            -p 8001:8000 \
            -e CHROMA_HOST=0.0.0.0 \
            -e CHROMA_PORT=8000 \
            -e ALLOW_RESET=TRUE \
            -v sms_ai_chroma_data:/chroma/chroma \
            chromadb/chroma:latest || echo "⚠️  ChromaDB container may already exist"
    fi
}

# Function to start RabbitMQ container
start_rabbitmq_container() {
    if ! check_service "RabbitMQ" 5672 >/dev/null 2>&1; then
        echo "🐰 Starting RabbitMQ..."
        docker run -d \
            --name sms-ai-rabbitmq \
            --restart unless-stopped \
            -p 5672:5672 \
            -p 15672:15672 \
            -e RABBITMQ_DEFAULT_USER=admin \
            -e RABBITMQ_DEFAULT_PASS=password123 \
            -e RABBITMQ_DEFAULT_VHOST=sms_ai_service \
            -v sms_ai_rabbitmq_data:/var/lib/rabbitmq \
            rabbitmq:3-management || echo "⚠️  RabbitMQ container may already exist"
    fi
}

# Function to start all individual containers
start_individual_containers() {
    echo "📦 Starting services individually..."
    
    start_mongodb_container
    start_redis_container
    start_chromadb_container
    start_rabbitmq_container
    
    wait_for_services
    
    if check_all_services; then
        show_service_dashboards
        return 0
    else
        echo ""
        echo "⚠️  Some services may still be starting up. Please wait a moment and check manually."
        echo ""
        return 1
    fi
}

# Function to start database services
start_database_services() {
    echo ""
    echo "🗄️  Starting database services..."
    echo "=================================="
    
    # Check if Docker is available
    if ! command -v docker &> /dev/null; then
        echo "❌ Docker not found. Please install Docker first."
        echo "   Run ./setup.sh to install Docker automatically"
        return 1
    fi
    
    # Check if Docker is running
    if ! docker info >/dev/null 2>&1; then
        echo "❌ Docker is not running. Please start Docker first."
        return 1
    fi
    
    echo "🐳 Starting database containers..."
    
    # Try docker-compose first if available
    if [ -f "docker-compose.yml" ] && start_docker; then
        return 0
    fi
    
    # Fallback: start services individually
    start_individual_containers
}

# Function to stop database services
stop_database_services() {
    echo ""
    echo "🛑 Stopping database services..."
    echo "================================"
    
    if [ -f "docker-compose.yml" ]; then
        # Check if docker-compose command exists
        if command -v docker-compose &> /dev/null; then
            COMPOSE_CMD="docker-compose"
        elif command -v docker &> /dev/null && docker compose version &> /dev/null; then
            COMPOSE_CMD="docker compose"
        else
            COMPOSE_CMD=""
        fi
        
        if [ -n "$COMPOSE_CMD" ]; then
            echo "📋 Using $COMPOSE_CMD to stop services..."
            $COMPOSE_CMD stop mongodb redis chromadb rabbitmq
            echo "🗑️  Removing stopped containers..."
            $COMPOSE_CMD rm -f mongodb redis chromadb rabbitmq
        else
            echo "❌ docker-compose not found. Stopping individual containers..."
            docker stop sms-ai-mongo sms-ai-redis sms-ai-chroma sms-ai-rabbitmq 2>/dev/null || true
            docker rm sms-ai-mongo sms-ai-redis sms-ai-chroma sms-ai-rabbitmq 2>/dev/null || true
        fi
    else
        echo "🐳 Stopping individual containers..."
        docker stop sms-ai-mongo sms-ai-redis sms-ai-chroma sms-ai-rabbitmq 2>/dev/null || true
        docker rm sms-ai-mongo sms-ai-redis sms-ai-chroma sms-ai-rabbitmq 2>/dev/null || true
    fi
    
    echo "✅ Database services stopped"
}

# Function to stop ngrok
stop_ngrok() {
    echo "🛑 Stopping ngrok tunnel..."
    
    # Check if we have a PID file and kill the process gracefully
    if [ -f ".ngrok_pid" ]; then
        local ngrok_pid=$(cat .ngrok_pid 2>/dev/null)
        if [ -n "$ngrok_pid" ] && kill -0 $ngrok_pid 2>/dev/null; then
            echo "   Sending SIGTERM to ngrok process $ngrok_pid..."
            kill -TERM $ngrok_pid
            
            # Wait for graceful shutdown
            for i in {1..5}; do
                if ! kill -0 $ngrok_pid 2>/dev/null; then
                    echo "   ngrok process stopped gracefully"
                    break
                fi
                sleep 1
            done
            
            # Force kill if still running
            if kill -0 $ngrok_pid 2>/dev/null; then
                echo "   Force killing ngrok process..."
                kill -KILL $ngrok_pid
            fi
        fi
    fi
    
    # Kill any remaining ngrok processes
    pkill -f ngrok || true
    
    # Update status and clean up files
    echo "stopped" > .ngrok_status
    rm -f .ngrok_url .webhook_url_at .webhook_url_twilio .ngrok_pid
    
    echo "✅ ngrok tunnel stopped"
    echo "💡 You can close the ngrok terminal window now"
}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --dev)
            ENVIRONMENT="dev"
            PORT=1738
            USE_NGROK=true
            shift
            ;;
        --qa|--staging)
            ENVIRONMENT="qa"
            PORT=1739
            USE_NGROK=true
            shift
            ;;
        --prod|--production)
            ENVIRONMENT="prod"
            PORT=1738
            HOST="0.0.0.0"
            WORKERS=4
            USE_NGROK=false
            shift
            ;;
        --ngrok)
            USE_NGROK=true
            shift
            ;;
        --no-ngrok)
            USE_NGROK=false
            shift
            ;;
        --subdomain)
            NGROK_SUBDOMAIN="$2"
            shift 2
            ;;
        --port)
            PORT="$2"
            shift 2
            ;;
        --host)
            HOST="$2"
            shift 2
            ;;
        --workers)
            WORKERS="$2"
            shift 2
            ;;
        --status)
            check_ngrok_status
            exit 0
            ;;
        --webhooks)
            show_webhook_urls
            exit 0
            ;;
        --services-only)
            echo "🚀 Starting database services only..."
            start_database_services
            exit 0
            ;;
        --no-services)
            SKIP_SERVICES=true
            shift
            ;;
        --stop-services)
            echo "🛑 Stopping database services..."
            stop_database_services
            exit 0
            ;;
        -h|--help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Environment Options:"
            echo "  --dev              Development mode (port 1738, auto-starts ngrok)"
            echo "  --qa, --staging    QA/Staging mode (port 1739, auto-starts ngrok)"
            echo "  --prod, --production  Production mode (port 1738, all interfaces, no ngrok)"
            echo ""
            echo "Configuration Options:"
            echo "  --port PORT        Override port number"
            echo "  --host HOST        Override host (default: 127.0.0.1 for dev, 0.0.0.0 for prod)"
            echo "  --workers NUM      Number of workers (production mode only)"
            echo "  --ngrok            Force enable ngrok tunnel"
            echo "  --no-ngrok         Disable ngrok tunnel"
            echo "  --subdomain NAME   Use specific ngrok subdomain (requires paid plan)"
            echo "  --status           Check ngrok tunnel status and exit"
            echo "  --webhooks         Show SMS webhook URLs and exit"
            echo ""
            echo "Service Management:"
            echo "  --services-only    Start database services only (no app)"
            echo "  --no-services      Skip starting database services"
            echo "  --stop-services    Stop all database services"
            echo ""
            echo "Examples:"
            echo "  $0 --dev                    # Development with ngrok tunnel"
            echo "  $0 --prod                   # Production on port 1738"
            echo "  $0 --dev --port 9000        # Development on custom port with ngrok"
            echo "  $0 --qa --subdomain sms-ai  # QA with custom ngrok subdomain"
            echo "  $0 --dev --no-ngrok         # Development without ngrok (localhost only)"
            echo "  $0 --services-only          # Start only database services"
            echo "  $0 --dev --no-services      # Start app without starting services"
            echo "  $0 --stop-services          # Stop all database services"
            echo "  $0 --status                 # Check ngrok status"
            echo "  $0 --webhooks               # Show webhook URLs"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

echo "📱 SMS-Based AI Chat Service - Quick Start"
echo "=========================================="
echo "Environment: $ENVIRONMENT"
echo "Port: $PORT"
echo "Host: $HOST"
if [[ "$ENVIRONMENT" == "prod" ]]; then
    echo "Workers: $WORKERS"
fi
if [[ "$USE_NGROK" == "true" ]]; then
    echo "Ngrok: Enabled"
    if [ -n "$NGROK_SUBDOMAIN" ]; then
        echo "Subdomain: $NGROK_SUBDOMAIN"
    fi
else
    echo "Ngrok: Disabled"
fi
echo

# Check if lsof is available for port checking
if ! command -v lsof &> /dev/null; then
    echo "⚠️  lsof not found. Skipping port cleanup."
    echo "   Install lsof to enable automatic port cleanup: brew install lsof (on macOS)"
else
    # Clean up ports before starting
    cleanup_ports
fi

# Check if Python is available
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is required but not installed."
    echo "   Please run ./setup.sh first to install all dependencies."
    exit 1
fi

# Run setup if virtual environment doesn't exist
if [ ! -d "venv" ]; then
    echo "🔧 First time setup - running setup script..."
    ./setup.sh
    
    if [ $? -ne 0 ]; then
        echo "❌ Setup failed. Please check the errors above."
        exit 1
    fi
    
    echo ""
    echo "✅ Setup completed successfully!"
    echo ""
fi

# Environment file management
ENV_FILE=".env"

# Handle environment-specific .env files
case $ENVIRONMENT in
    dev)
        if [ -f ".env.dev" ]; then
            ENV_FILE=".env.dev"
            echo "📄 Using development environment file: .env.dev"
        elif [ -f ".env" ]; then
            ENV_FILE=".env"
            echo "📄 Using default environment file: .env"
        fi
        ;;
    qa)
        if [ -f ".env.qa" ] || [ -f ".env.staging" ]; then
            ENV_FILE=$([ -f ".env.qa" ] && echo ".env.qa" || echo ".env.staging")
            echo "📄 Using QA/staging environment file: $ENV_FILE"
        elif [ -f ".env" ]; then
            ENV_FILE=".env"
            echo "📄 Using default environment file: .env - consider creating .env.qa"
        fi
        ;;
    prod)
        if [ -f ".env.prod" ] || [ -f ".env.production" ]; then
            ENV_FILE=$([ -f ".env.prod" ] && echo ".env.prod" || echo ".env.production")
            echo "📄 Using production environment file: $ENV_FILE"
        elif [ -f ".env" ]; then
            ENV_FILE=".env"
            echo "⚠️  Using default environment file: .env - recommend creating .env.prod for production"
        fi
        ;;
esac

# Check if environment file exists
if [ ! -f "$ENV_FILE" ]; then
    echo "❌ Environment file not found: $ENV_FILE"
    if [ "$ENV_FILE" != ".env" ]; then
        echo "💡 You can:"
        echo "   1. Create $ENV_FILE by copying .env.example"
        echo "   2. Use default .env file if it exists"
        echo "   3. Run ./setup.sh to create .env"
    else
        echo "   Running setup..."
        ./setup.sh
    fi
    exit 1
fi

# Set environment file for the application
if [[ "$ENV_FILE" != ".env" ]]; then
    export DOTENV_PATH="$ENV_FILE"
fi

# Start database services unless explicitly skipped
if [[ "$SKIP_SERVICES" != "true" ]]; then
    echo ""
    echo "🗄️  Checking and starting database services..."
    echo "==============================================="
    
    # Check if services are already running
    services_running=true
    echo "🔍 Checking if services are already running..."
    
    if ! check_service "MongoDB" 27017 >/dev/null 2>&1; then
        services_running=false
    fi
    if ! check_service "Redis" 6379 >/dev/null 2>&1; then
        services_running=false
    fi
    if ! check_service "ChromaDB" 8001 >/dev/null 2>&1; then
        services_running=false
    fi
    if ! check_service "RabbitMQ" 5672 >/dev/null 2>&1; then
        services_running=false
    fi
    
    if [ "$services_running" = true ]; then
        echo "✅ All database services are already running!"
        echo ""
        echo "🌐 Service dashboards:"
        echo "   📊 RabbitMQ Management: http://localhost:15672 (admin/password123)"
        echo "   🔍 ChromaDB: http://localhost:8001"
        echo ""
    else
        echo "🚀 Starting missing database services..."
        if start_database_services; then
            echo "✅ Database services started successfully!"
        else
            echo "⚠️  Some services may still be starting. The application will attempt to connect anyway."
            echo "   If you see connection errors, please wait a moment for services to fully start."
        fi
    fi
else
    echo ""
    echo "⏭️  Skipping database service startup (--no-services flag used)"
    echo "   Make sure MongoDB, Redis, ChromaDB, and RabbitMQ are running manually"
    echo ""
fi

# Handle ngrok tunnel for non-production environments
if [[ "$USE_NGROK" == "true" ]]; then
    echo "🌐 Setting up ngrok tunnel for SMS webhook access..."
    
    # Check if ngrok is installed
    if ! check_ngrok; then
        echo "❌ ngrok not found. Installing ngrok..."
        if ! install_ngrok; then
            echo "❌ Failed to install ngrok. Please install manually and restart."
            exit 1
        fi
    fi
    
    # Start ngrok tunnel
    if ! start_ngrok $PORT; then
        echo "❌ Failed to start ngrok tunnel. Continuing with localhost only..."
        USE_NGROK=false
    fi
fi

echo ""
echo "🚀 Starting SMS-Based AI Chat Service..."
echo ""
echo "The application will be available at:"
echo "   http://$HOST:$PORT"
echo ""

if [[ "$USE_NGROK" == "true" ]] && [ -f ".webhook_url_at" ]; then
    WEBHOOK_URL_AT=$(cat .webhook_url_at)
    WEBHOOK_URL_TWILIO=$(cat .webhook_url_twilio)
    echo "📞 SMS Webhook URLs (ngrok tunnel):"
    echo "   Africa's Talking: $WEBHOOK_URL_AT"
    echo "   Twilio: $WEBHOOK_URL_TWILIO"
    echo ""
    echo "🌐 ngrok dashboard: http://localhost:4040"
else
    echo "📞 SMS Webhook URLs for production:"
    echo "   Africa's Talking: https://your-domain.com/api/v1/webhooks/sms/at"
    echo "   Twilio: https://your-domain.com/api/v1/webhooks/sms/twilio"
fi
echo ""
echo "Press Ctrl+C to stop the server"
echo ""

# Activate virtual environment
source venv/bin/activate

# Build run command based on environment and parameters
if [[ "$ENVIRONMENT" == "prod" ]]; then
    echo "Running: uvicorn app.main:app --host $HOST --port $PORT --workers $WORKERS"
    echo
    echo "🚀 Starting the application in production mode..."
    uvicorn app.main:app --host $HOST --port $PORT --workers $WORKERS
else
    echo "Running: uvicorn app.main:app --host $HOST --port $PORT --reload"
    echo
    echo "🚀 Starting the application in development mode..."
    uvicorn app.main:app --host $HOST --port $PORT --reload
fi

APP_EXIT_CODE=$?

if [ $APP_EXIT_CODE -ne 0 ]; then
    echo ""
    echo "❌ Application failed to start (exit code: $APP_EXIT_CODE)"
    
    # Check if it's a port conflict
    if lsof -Pi :$PORT -sTCP:LISTEN >/dev/null 2>&1; then
        echo "🔍 Port $PORT is still in use. Attempting additional cleanup..."
        kill_port $PORT
        echo ""
        echo "🔄 Retrying application startup..."
        if [[ "$ENVIRONMENT" == "prod" ]]; then
            exec uvicorn app.main:app --host $HOST --port $PORT --workers $WORKERS
        else
            exec uvicorn app.main:app --host $HOST --port $PORT --reload
        fi
    else
        echo "💡 Check the error messages above for troubleshooting"
        exit $APP_EXIT_CODE
    fi
fi