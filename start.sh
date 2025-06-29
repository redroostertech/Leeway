#!/bin/bash

# SMS-Based AI Chat Service - Quick Start Script
# Provides a simple way to set up and run the application with ngrok support

set -e  # Exit on any error

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Enhanced output functions
print_status() {
    echo -e "${BLUE}[START]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

print_info() {
    echo -e "${CYAN}[INFO]${NC} $1"
}

# Cleanup function to stop ngrok on exit
cleanup() {
    if [[ "$USE_NGROK" == "true" ]]; then
        echo ""
        print_status "Shutting down..."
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
    print_info "Checking port $port..."
    
    # Check if this is a database service port that should be managed by Docker
    local is_db_service_port=false
    local db_service_ports=(27017 6379 8001 5672 15672)
    for db_port in "${db_service_ports[@]}"; do
        if [ "$port" = "$db_port" ]; then
            is_db_service_port=true
            break
        fi
    done
    
    # Special handling for application ports - force kill everything
    local is_app_port=false
    local app_ports=(1738 1739)
    for app_port in "${app_ports[@]}"; do
        if [ "$port" = "$app_port" ]; then
            is_app_port=true
            break
        fi
    done
    
    if check_port $port; then
        if [ "$is_db_service_port" = true ]; then
            print_info "Port $port is a database service port. Checking if it's a Docker container..."
            
            # Check if it's a Docker container process
            local container_info=$(docker ps --format "table {{.Names}}\t{{.Ports}}" 2>/dev/null | grep ":$port->" || true)
            if [ -n "$container_info" ]; then
                print_success "Port $port is being used by Docker container (expected for database services)"
                print_info "Container info: $container_info"
                return 0
            fi
        fi
        
        if [ "$is_app_port" = true ]; then
            print_warning "Port $port is an application port. Force killing ALL processes..."
            
            # Get all process IDs using the port (including CLOSED sockets)
            local all_pids=$(lsof -i :$port -t 2>/dev/null | sort -u || true)
            local listen_pids=$(lsof -Pi :$port -sTCP:LISTEN -t 2>/dev/null || true)
            local closed_pids=$(lsof -i :$port | grep CLOSED | awk '{print $2}' 2>/dev/null | sort -u || true)
            
            # Combine all PIDs including those with CLOSED sockets
            local all_combined_pids=$(echo -e "$all_pids\n$listen_pids\n$closed_pids" | grep -v '^$' | sort -u | tr '\n' ' ')
            
            if [ -n "$all_combined_pids" ]; then
                print_info "Found processes using application port $port (including CLOSED sockets): $all_combined_pids"
                
                # Show detailed socket information for debugging
                local socket_info=$(lsof -i :$port 2>/dev/null || true)
                if [ -n "$socket_info" ]; then
                    print_info "Socket details:"
                    echo "$socket_info" | while IFS= read -r line; do
                        print_info "   $line"
                    done
                fi
                
                # Force kill immediately for application ports
                print_status "Force killing ALL processes on application port $port (SIGKILL)..."
                for pid in $all_combined_pids; do
                    if [ -n "$pid" ] && kill -0 $pid 2>/dev/null; then
                        if kill -KILL $pid 2>/dev/null; then
                            print_info "   Force killed process $pid"
                        fi
                    fi
                done
                sleep 2
                
                # Final comprehensive check including CLOSED sockets
                local remaining_pids=$(lsof -i :$port -t 2>/dev/null | sort -u || true)
                if [ -n "$remaining_pids" ]; then
                    print_warning "Port $port still has processes after force kill. Attempting additional cleanup..."
                    for pid in $remaining_pids; do
                        if [ -n "$pid" ] && kill -0 $pid 2>/dev/null; then
                            kill -KILL $pid 2>/dev/null || true
                            print_info "   Additional force kill: $pid"
                        fi
                    done
                    sleep 1
                else
                    print_success "Port $port is now free after force kill"
                    return 0
                fi
            else
                print_success "No processes found using application port $port"
                return 0
            fi
        fi
        
        print_warning "Port $port is in use. Finding and terminating processes..."
        
        # Get all process IDs using the port
        local all_pids=$(lsof -i :$port -t 2>/dev/null | sort -u || true)
        local listen_pids=$(lsof -Pi :$port -sTCP:LISTEN -t 2>/dev/null || true)
        
        if [ -n "$all_pids" ] || [ -n "$listen_pids" ]; then
            # Combine both sets of PIDs
            local combined_pids=$(echo -e "$all_pids\n$listen_pids" | sort -u | tr '\n' ' ')
            
            # Filter out Docker processes to prevent Docker Desktop from closing
            local safe_pids=""
            for pid in $combined_pids; do
                if [ -n "$pid" ]; then
                    local process_info=$(ps -p $pid -o comm= 2>/dev/null || true)
                    # Skip Docker-related processes
                    if [[ "$process_info" == *"docker"* ]] || [[ "$process_info" == *"Docker"* ]] || [[ "$process_info" == *"com.docker"* ]]; then
                        print_info "   Skipping Docker process $pid ($process_info) to prevent Docker Desktop from closing"
                    else
                        safe_pids="$safe_pids $pid"
                    fi
                fi
            done
            
            if [ -n "$safe_pids" ]; then
                print_info "Found non-Docker processes using port $port: $safe_pids"
                
                # Try graceful termination first
                print_status "Attempting graceful shutdown (SIGTERM)..."
                for pid in $safe_pids; do
                    if [ -n "$pid" ] && kill -0 $pid 2>/dev/null; then
                        if kill -TERM $pid 2>/dev/null; then
                            print_info "   Sent SIGTERM to process $pid"
                        fi
                    fi
                done
                
                # Wait a moment for graceful shutdown
                sleep 3
                
                # Check if non-Docker processes are still running and force kill if necessary
                local remaining_safe_pids=""
                local remaining_pids=$(lsof -i :$port -t 2>/dev/null | sort -u || true)
                for pid in $remaining_pids; do
                    if [ -n "$pid" ]; then
                        local process_info=$(ps -p $pid -o comm= 2>/dev/null || true)
                        # Only kill non-Docker processes
                        if [[ "$process_info" != *"docker"* ]] && [[ "$process_info" != *"Docker"* ]] && [[ "$process_info" != *"com.docker"* ]]; then
                            remaining_safe_pids="$remaining_safe_pids $pid"
                        fi
                    fi
                done
                
                if [ -n "$remaining_safe_pids" ]; then
                    print_warning "Some non-Docker processes still running. Force killing (SIGKILL)..."
                    for pid in $remaining_safe_pids; do
                        if [ -n "$pid" ] && kill -0 $pid 2>/dev/null; then
                            if kill -KILL $pid 2>/dev/null; then
                                print_info "   Force killed process $pid"
                            fi
                        fi
                    done
                    sleep 2
                fi
            else
                print_success "Port $port is only being used by Docker processes (safe to leave running)"
                return 0
            fi
            
            # Additional aggressive cleanup for the specific port
            print_info "Performing additional cleanup for port $port..."
            
            # Try killing any Python processes that might be lingering
            local python_pids=$(ps aux | grep python | grep -E "(uvicorn|fastapi|main\.py)" | grep -v grep | awk '{print $2}' || true)
            if [ -n "$python_pids" ]; then
                print_info "Found Python web server processes: $python_pids"
                for pid in $python_pids; do
                    if kill -KILL $pid 2>/dev/null; then
                        print_info "   Killed Python process $pid"
                    fi
                done
                sleep 1
            fi
            
            # Try killing any Node.js processes that might be using the port
            local node_pids=$(ps aux | grep node | grep -v grep | awk '{print $2}' || true)
            if [ -n "$node_pids" ]; then
                print_info "Found Node.js processes: $node_pids"
                for pid in $node_pids; do
                    if kill -KILL $pid 2>/dev/null; then
                        print_info "   Killed Node.js process $pid"
                    fi
                done
                sleep 1
            fi
            
            # Final check
            if check_port $port; then
                print_warning "Port $port still in use after aggressive cleanup. Will try to start anyway..."
                print_info "You may need to manually kill processes or use a different port"
            else
                print_success "Port $port is now free after aggressive cleanup"
            fi
        fi
    else
        print_success "Port $port is free"
    fi
}

# Function to check which service ports are currently in use
check_service_ports_status() {
    # Separate application ports from database service ports
    local app_ports=(
        $PORT
        1738  # Default dev port
        1739  # QA/staging port
        8000  # Common web server port
        8001  # Alternative web server port
        8002  # Alternative web server port
    )
    
    local db_ports=(
        27017 # MongoDB
        6379  # Redis
        8001  # ChromaDB
        5672  # RabbitMQ AMQP
        15672 # RabbitMQ Management UI
        4040  # ngrok web interface
    )
    
    local app_ports_in_use=()
    local db_ports_in_use=()
    local app_ports_free=()
    local db_ports_free=()
    
    print_info "Checking current port status..."
    
    # Check application ports
    for port in "${app_ports[@]}"; do
        if [[ -n "$port" ]] && [[ "$port" =~ ^[0-9]+$ ]]; then
            if check_port $port; then
                app_ports_in_use+=($port)
            else
                app_ports_free+=($port)
            fi
        fi
    done
    
    # Check database service ports
    for port in "${db_ports[@]}"; do
        if [[ -n "$port" ]] && [[ "$port" =~ ^[0-9]+$ ]]; then
            if check_port $port; then
                db_ports_in_use+=($port)
            else
                db_ports_free+=($port)
            fi
        fi
    done
    
    # Report application port conflicts (these are problematic)
    if [ ${#app_ports_in_use[@]} -gt 0 ]; then
        print_warning "Found ${#app_ports_in_use[@]} application ports in use (CONFLICTS):"
        for port in "${app_ports_in_use[@]}"; do
            local service_name=""
            case $port in
                1738|1739) service_name="SMS AI Service" ;;
                8000|8001|8002) service_name="Web Server" ;;
                *) service_name="Unknown Service" ;;
            esac
            print_info "   Port $port ($service_name)"
        done
        echo ""
    else
        print_success "All application ports are free!"
        echo ""
    fi
    
    # Report database service status (these are expected to be running)
    if [ ${#db_ports_in_use[@]} -gt 0 ]; then
        print_info "Found ${#db_ports_in_use[@]} database services running (EXPECTED):"
        for port in "${db_ports_in_use[@]}"; do
            local service_name=""
            case $port in
                27017) service_name="MongoDB" ;;
                6379) service_name="Redis" ;;
                8001) service_name="ChromaDB" ;;
                5672) service_name="RabbitMQ AMQP" ;;
                15672) service_name="RabbitMQ Management" ;;
                4040) service_name="ngrok Dashboard" ;;
                *) service_name="Unknown Service" ;;
            esac
            print_info "   Port $port ($service_name) ✅"
        done
        echo ""
    fi
    
    # Return the number of application ports in use (conflicts)
    return ${#app_ports_in_use[@]}
}

# Function to clean up common SMS AI Service ports (simplified approach)
cleanup_sms_ports() {
    echo ""
    print_status "Cleaning up SMS AI Service application ports..."
    echo "====================================================="
    
    # Always check the target port
    kill_port $PORT
    
    # Only check common APPLICATION ports, not database service ports
    # Removed 8001 from this list since it's a database service port managed by Docker
    local app_ports=(1738 1739 8000 8002)
    
    for app_port in "${app_ports[@]}"; do
        # Skip if it's the same as our target port (already checked)
        if [ "$app_port" != "$PORT" ]; then
            kill_port $app_port
        fi
    done
    
    echo ""
    print_success "SMS AI Service application port cleanup completed. Ready to start on port $PORT"
    print_info "Database service ports (27017, 6379, 8001, 5672, 15672) are managed by Docker and left running"
    echo ""
}

# Function to clean up ALL ports used by SMS AI Service
cleanup_ports() {
    echo ""
    print_status "Cleaning up ALL ports used by SMS AI Service..."
    echo "====================================================="
    
    print_warning "This will clean up ALL service ports, including database ports!"
    print_info "Database service ports will be checked but Docker containers will be preserved"
    
    # Define ALL ports used by the SMS AI Service and its dependencies
    # This includes the main app port, database ports, and ngrok dashboard
    local all_service_ports=(
        # Main application ports (configurable)
        $PORT
        1738  # Default dev port
        1739  # QA/staging port
        
        # Database and service ports (will be handled carefully)
        27017 # MongoDB
        6379  # Redis
        8001  # ChromaDB (mapped from container port 8000)
        5672  # RabbitMQ AMQP
        15672 # RabbitMQ Management UI
        
        # ngrok dashboard
        4040  # ngrok web interface
        
        # Additional common ports that might conflict
        8000  # Common web server port
        8002  # Alternative web server port
    )
    
    # Remove duplicates and sort
    local unique_ports=($(printf "%s\n" "${all_service_ports[@]}" | sort -u))
    
    print_info "Checking and cleaning up ${#unique_ports[@]} ports (Docker-safe)..."
    
    for port in "${unique_ports[@]}"; do
        # Skip empty or invalid ports
        if [[ -n "$port" ]] && [[ "$port" =~ ^[0-9]+$ ]]; then
            kill_port $port
        fi
    done
    
    echo ""
    print_success "Docker-safe port cleanup completed. Ready to start on port $PORT"
    print_info "Docker containers were preserved during cleanup"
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

# Function to check ngrok status (simplified)
check_ngrok_status() {
    if [ -f ".ngrok_url" ]; then
        local url=$(cat .ngrok_url 2>/dev/null)
        echo "✅ ngrok is running: $url"
        echo "🌐 ngrok dashboard: http://localhost:4040"
        return 0
    else
        echo "❌ ngrok is not running"
        echo "💡 Start with --dev or --ngrok to enable ngrok tunnel"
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

# Function to show all accessible URLs and endpoints
show_all_urls() {
    echo ""
    echo -e "${GREEN}🌐 All Accessible URLs & Endpoints${NC}"
    echo ""
    
    print_info "🖥️  Main Interfaces:"
    echo "  • SMS AI Service:          http://$HOST:$PORT"
    echo "  • API Documentation:       http://$HOST:$PORT/docs"
    echo "  • Interactive API:         http://$HOST:$PORT/redoc"
    echo ""
    
    print_info "🏥 Health & Monitoring:"
    echo "  • Health Check:            http://$HOST:$PORT/api/v1/health"
    echo "  • Health Monitor UI:       http://$HOST:$PORT/api/v1/health-monitor"
    echo "  • Setup Page:              http://$HOST:$PORT/api/v1/setup"
    echo ""
    
    print_info "📱 SMS & Communication:"
    echo "  • SMS Webhook (AT):        http://$HOST:$PORT/api/v1/webhooks/sms/at"
    echo "  • SMS Webhook (Twilio):    http://$HOST:$PORT/api/v1/webhooks/sms/twilio"
    echo "  • SMS Status:              http://$HOST:$PORT/api/v1/sms/status"
    echo "  • Message History:         http://$HOST:$PORT/api/v1/sms/history"
    echo ""
    
    print_info "🤖 AI & Memory:"
    echo "  • AI Router Status:        http://$HOST:$PORT/api/v1/ai/router/status"
    echo "  • Memory Manager:          http://$HOST:$PORT/api/v1/memory/status"
    echo "  • Language Service:        http://$HOST:$PORT/api/v1/language/status"
    echo "  • Cost Tracking:           http://$HOST:$PORT/api/v1/costs/tracking"
    echo ""
    
    print_info "🔧 Admin & Management:"
    echo "  • Admin Login:             http://$HOST:$PORT/admin"
    echo "  • Admin Dashboard:         http://$HOST:$PORT/admin/dashboard"
    echo "  • RabbitMQ Management:     http://localhost:15672"
    echo "  • Queue Statistics:        http://$HOST:$PORT/api/v1/admin/queue-stats"
    echo "  • Rate Limits:             http://$HOST:$PORT/api/v1/admin/rate-limits"
    echo "  • Service Status:          http://$HOST:$PORT/api/v1/admin/services"
    echo ""
    
    print_info "💬 Real-time Communication:"
    echo "  • WebSocket Endpoint:      ws://$HOST:$PORT/ws/{session_id}"
    echo "  • Example:                 ws://$HOST:$PORT/ws/sms_session_123"
    echo ""
    
    print_info "📁 File Operations:"
    echo "  • File Upload:             POST http://$HOST:$PORT/api/v1/upload"
    echo "  • Conversations:           http://$HOST:$PORT/api/v1/conversations/{session_id}"
    echo ""
    
    print_info "🐰 External Services:"
    echo "  • RabbitMQ Admin:          http://localhost:15672"
    echo "    └── Username: admin"
    echo "    └── Password: password123"
    echo "  • ChromaDB:                http://localhost:8001"
    echo "  • Redis:                   redis://:redisStrongPass2024!@localhost:6379"
    echo "  • MongoDB:                 mongodb://localhost:27017"
    echo ""
    
    if [[ "$USE_NGROK" == "true" ]] && [ -f ".webhook_url_at" ]; then
        local at_url=$(cat .webhook_url_at 2>/dev/null)
        local twilio_url=$(cat .webhook_url_twilio 2>/dev/null)
        print_info "🌐 ngrok Tunnel URLs:"
        echo "  • Public Service:        $at_url"
        echo "  • SMS Webhook (AT):      $at_url"
        echo "  • SMS Webhook (Twilio):  $twilio_url"
        echo "  • ngrok Dashboard:       http://localhost:4040"
        echo ""
    fi
    
    print_warning "💡 Tips:"
    echo "  • Use the API Documentation (http://$HOST:$PORT/docs) to test endpoints"
    echo "  • WebSocket requires a session_id parameter in the URL"
    echo "  • All POST endpoints expect JSON payloads"
    echo "  • Check service status with: ./start.sh --status"
    echo "  • Monitor costs with: ./start.sh --costs"
    echo ""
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
    
    # Start ngrok in a new terminal window
    echo "⏳ Starting ngrok in new terminal window..."
    
    case "$(uname -s)" in
        Darwin*)
            # macOS - use Terminal.app with simplified approach (like copy script)
            if [ -n "$subdomain_arg" ]; then
                osascript -e "tell application \"Terminal\" to do script \"echo '🌐 Starting ngrok tunnel for SMS AI Service (Port: $port)' && echo 'Keep this terminal open while using the app' && echo '' && ngrok http $port $subdomain_arg\""
            else
                osascript -e "tell application \"Terminal\" to do script \"echo '🌐 Starting ngrok tunnel for SMS AI Service (Port: $port)' && echo 'Keep this terminal open while using the app' && echo '' && ngrok http $port\""
            fi
            ;;
        Linux*)
            # Linux - try different terminal emulators with simplified approach
            local ngrok_cmd="ngrok http $port"
            if [ -n "$subdomain_arg" ]; then
                ngrok_cmd="$ngrok_cmd $subdomain_arg"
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
            fi
            ;;
        *)
            echo "⚠️  Unsupported OS for new terminal. Starting ngrok in background..."
            ngrok http $port $subdomain_arg &
            ;;
    esac
    
    echo "   A new terminal window should have opened with ngrok"
    echo "   Waiting for ngrok to establish tunnel..."
    sleep 8
    
    # Simplified tunnel establishment checking (like copy script)
    local ngrok_url
    local api_response
    echo "   Checking ngrok API for tunnel URL..."
    
    # Wait for the tunnel to be established by checking the API (reduced to 20 attempts like copy script)
    for i in {1..20}; do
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
                break
            fi
        fi
        
        echo "   Attempt $i/20: Waiting for tunnel..."
        sleep 2
    done
    
    if [ -n "$ngrok_url" ] && [ "$ngrok_url" != "null" ]; then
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
    $compose_cmd up -d mongodb redis chroma rabbitmq
}

# Function to wait for services to start
wait_for_services() {
    echo "⏳ Waiting for services to start..."
    sleep 8
}

# Function to check all services status
check_all_services() {
    echo ""
    print_status "Checking service status..."
    local all_services_ready=true
    
    if check_service "MongoDB" 27017; then
        print_success "MongoDB is running on port 27017"
    else
        print_error "MongoDB is not running on port 27017"
        all_services_ready=false
    fi
    
    if check_service "Redis" 6379; then
        print_success "Redis is running on port 6379"
    else
        print_error "Redis is not running on port 6379"
        all_services_ready=false
    fi
    
    if check_service "ChromaDB" 8001; then
        print_success "ChromaDB is running on port 8001"
    else
        print_error "ChromaDB is not running on port 8001"
        all_services_ready=false
    fi
    
    if check_service "RabbitMQ" 5672; then
        print_success "RabbitMQ is running on port 5672"
    else
        print_error "RabbitMQ is not running on port 5672"
        all_services_ready=false
    fi
    
    echo ""
    if [ "$all_services_ready" = true ]; then
        print_success "All database services are running successfully!"
    else
        print_warning "Some services may still be starting up. Please wait a moment."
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
            redis:7-alpine redis-server --requirepass redisStrongPass2024! --appendonly yes || echo "⚠️  Redis container may already exist"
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
    
    # Check and start Docker if needed
    if ! check_and_start_docker; then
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
    
    # Kill any ngrok processes (simple approach like copy script)
    pkill -f ngrok || true
    
    # Clean up files (simplified)
    rm -f .ngrok_url .webhook_url_at .webhook_url_twilio .ngrok_status .ngrok_pid
    
    echo "✅ ngrok tunnel stopped"
    echo "💡 You can close the ngrok terminal window now"
}

# Function to start Docker automatically (macOS only)
start_docker_macos() {
    echo "🐳 Starting Docker Desktop..."
    
    # Try to start Docker Desktop
    if command -v open &> /dev/null; then
        open -a Docker
        echo "   Docker Desktop is starting..."
        
        # Wait for Docker to be ready
        echo "   Waiting for Docker to be ready..."
        for i in {1..30}; do
            if docker info >/dev/null 2>&1; then
                echo "✅ Docker is now running!"
                return 0
            fi
            echo "   Attempt $i/30: Waiting for Docker..."
            sleep 2
        done
        
        echo "❌ Docker failed to start within 60 seconds"
        echo "   Please start Docker Desktop manually and try again"
        return 1
    else
        echo "❌ Cannot start Docker automatically"
        echo "   Please start Docker Desktop manually"
        return 1
    fi
}

# Function to check and start Docker if needed
check_and_start_docker() {
    # Check if Docker is available
    if ! command -v docker &> /dev/null; then
        echo "❌ Docker not found. Please install Docker first."
        echo "   Run ./setup.sh to install Docker automatically"
        return 1
    fi
    
    # Check if Docker is running
    if ! docker info >/dev/null 2>&1; then
        echo "❌ Docker is not running."
        
        # Try to start Docker automatically on macOS
        if [[ "$(uname -s)" == "Darwin"* ]]; then
            echo "🔄 Attempting to start Docker automatically..."
            if start_docker_macos; then
                return 0
            else
                echo "❌ Failed to start Docker automatically"
                echo "   Please start Docker Desktop manually and try again"
                return 1
            fi
        else
            echo "❌ Docker is not running. Please start Docker first."
            echo "   On macOS: Start Docker Desktop"
            echo "   On Linux: sudo systemctl start docker"
            return 1
        fi
    fi
    
    return 0
}

# Function to check if Docker is installed
check_docker_installed() {
    if ! command -v docker &> /dev/null; then
        print_error "Docker is not installed. Please install Docker Desktop (macOS) or Docker Engine (Linux) first."
        print_info "Run ./setup.sh to install dependencies, or visit https://www.docker.com/get-started/"
        exit 1
    fi
}

# Function to check if Docker is running
check_docker_running() {
    if ! docker info >/dev/null 2>&1; then
        return 1
    else
        return 0
    fi
}

# Function to start Docker Desktop on macOS and wait for it to be ready
start_docker_desktop_macos() {
    print_info "Attempting to start Docker Desktop..."
    open -a Docker || true
    print_info "Waiting for Docker Desktop to start..."
    for i in {1..30}; do
        if docker info >/dev/null 2>&1; then
            print_success "Docker is now running!"
            return 0
        fi
        echo "   Attempt $i/30: Waiting for Docker..."
        sleep 2
    done
    print_error "Docker failed to start within 60 seconds. Please start Docker Desktop manually and try again."
    return 1
}

# Main Docker check logic (runs before any service logic)
check_docker_installed
if ! check_docker_running; then
    if [[ "$(uname -s)" == "Darwin"* ]]; then
        start_docker_desktop_macos || exit 1
    else
        print_error "Docker is not running. Please start Docker and try again."
        print_info "On macOS: Start Docker Desktop from Applications."
        print_info "On Linux: sudo systemctl start docker"
        exit 1
    fi
fi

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
        --urls)
            show_all_urls
            exit 0
            ;;
        --ports)
            if command -v lsof &> /dev/null; then
                check_service_ports_status
            else
                print_error "lsof not found. Cannot check port status."
                print_info "Install lsof: brew install lsof (on macOS)"
            fi
            exit 0
            ;;
        --simple-cleanup)
            if command -v lsof &> /dev/null; then
                cleanup_sms_ports
            else
                print_error "lsof not found. Cannot perform port cleanup."
                print_info "Install lsof: brew install lsof (on macOS)"
            fi
            exit 0
            ;;
        --emergency-cleanup)
            if command -v lsof &> /dev/null; then
                print_warning "EMERGENCY CLEANUP: Force killing all processes on common ports..."
                cleanup_ports
                print_warning "Additional emergency cleanup..."
                # Kill any Python processes
                python_pids=$(ps aux | grep python | grep -E "(uvicorn|fastapi|main\.py)" | grep -v grep | awk '{print $2}' || true)
                if [ -n "$python_pids" ]; then
                    print_info "Killing Python processes: $python_pids"
                    for pid in $python_pids; do
                        kill -KILL $pid 2>/dev/null || true
                    done
                fi
                # Kill any Node.js processes
                node_pids=$(ps aux | grep node | grep -v grep | awk '{print $2}' || true)
                if [ -n "$node_pids" ]; then
                    print_info "Killing Node.js processes: $node_pids"
                    for pid in $node_pids; do
                        kill -KILL $pid 2>/dev/null || true
                    done
                fi
                print_success "Emergency cleanup completed!"
            else
                print_error "lsof not found. Cannot perform emergency cleanup."
                print_info "Install lsof: brew install lsof (on macOS)"
            fi
            exit 0
            ;;
        --start-docker)
            echo "🐳 Starting Docker..."
            if check_and_start_docker; then
                print_success "Docker is now running!"
            else
                print_error "Failed to start Docker"
                exit 1
            fi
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
            echo "  --urls             Show all accessible URLs and endpoints"
            echo "  --ports            Check status of all service ports and exit"
            echo "  --simple-cleanup   Clean up common SMS AI Service ports only"
            echo "  --emergency-cleanup Emergency cleanup of all ports"
            echo "  --start-docker     Start Docker manually (macOS only)"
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
            echo "  $0 --urls                   # Show all accessible URLs and endpoints"
            echo "  $0 --ports                  # Check port status"
            echo "  $0 --simple-cleanup         # Clean up common ports only"
            echo "  $0 --emergency-cleanup      # Emergency cleanup of all ports"
            echo "  $0 --start-docker           # Start Docker manually"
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
    print_warning "lsof not found. Skipping port cleanup."
    print_info "Install lsof to enable automatic port cleanup: brew install lsof (on macOS)"
else
    # Always check current port status first
    print_status "Checking port status before startup..."
    check_service_ports_status || true  # Don't exit on port conflicts
    
    # Always attempt to clean up the target port and common ports
    print_status "Ensuring target port $PORT is free..."
    cleanup_sms_ports
    
    # If we're in development mode, also check for any lingering processes
    if [[ "$ENVIRONMENT" == "dev" ]]; then
        print_info "Development mode: Additional cleanup for common development ports..."
        # Kill any Python processes that might be using our port
        python_pids=$(ps aux | grep python | grep -E "(uvicorn|fastapi|main\.py)" | grep -v grep | awk '{print $2}' || true)
        if [ -n "$python_pids" ]; then
            print_warning "Found Python web server processes: $python_pids"
            for pid in $python_pids; do
                if kill -KILL $pid 2>/dev/null; then
                    print_info "   Killed Python process $pid"
                fi
            done
            sleep 1
        fi
        # Kill any Node.js processes that might be using the port
        node_pids=$(ps aux | grep node | grep -v grep | awk '{print $2}' || true)
        if [ -n "$node_pids" ]; then
            print_warning "Found Node.js processes: $node_pids"
            for pid in $node_pids; do
                if kill -KILL $pid 2>/dev/null; then
                    print_info "   Killed Node.js process $pid"
                fi
            done
            sleep 1
        fi
        echo ""
    fi
    
    echo ""
fi

# Check if Python is available
if ! command -v python3 &> /dev/null; then
    print_error "Python 3 is required but not installed."
    print_info "Please run ./setup.sh first to install all dependencies."
    exit 1
fi

# Run setup if virtual environment doesn't exist
if [ ! -d "venv" ]; then
    print_status "First time setup - running setup script..."
    ./setup.sh
    
    if [ $? -ne 0 ]; then
        print_error "Setup failed. Please check the errors above."
        exit 1
    fi
    
    echo ""
    print_success "Setup completed successfully!"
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
    print_status "Checking and starting database services..."
    echo "==============================================="
    
    # Check if services are already running
    services_running=true
    print_info "Checking if services are already running..."
    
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
        print_success "All database services are already running!"
        echo ""
        print_info "Service dashboards:"
        echo "   📊 RabbitMQ Management: http://localhost:15672 (admin/password123)"
        echo "   🔍 ChromaDB: http://localhost:8001"
        echo ""
    else
        print_status "Starting missing database services..."
        if start_database_services; then
            print_success "Database services started successfully!"
        else
            print_warning "Some services may still be starting. The application will attempt to connect anyway."
            print_info "If you see connection errors, please wait a moment for services to fully start."
        fi
    fi
else
    echo ""
    print_info "Skipping database service startup (--no-services flag used)"
    print_warning "Make sure MongoDB, Redis, ChromaDB, and RabbitMQ are running manually"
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
print_status "Starting SMS-Based AI Chat Service..."
echo ""
print_info "The application will be available at:"
echo "   http://$HOST:$PORT"
echo ""

if [[ "$USE_NGROK" == "true" ]] && [ -f ".webhook_url_at" ]; then
    WEBHOOK_URL_AT=$(cat .webhook_url_at)
    WEBHOOK_URL_TWILIO=$(cat .webhook_url_twilio)
    print_info "SMS Webhook URLs (ngrok tunnel):"
    echo "   Africa's Talking: $WEBHOOK_URL_AT"
    echo "   Twilio: $WEBHOOK_URL_TWILIO"
    echo ""
    print_info "ngrok dashboard: http://localhost:4040"
else
    print_info "SMS Webhook URLs for production:"
    echo "   Africa's Talking: https://your-domain.com/api/v1/webhooks/sms/at"
    echo "   Twilio: https://your-domain.com/api/v1/webhooks/sms/twilio"
fi
echo ""
print_info "Press Ctrl+C to stop the server"
print_info "Use './start.sh --urls' to see all available endpoints"
echo ""

# Final check to ensure target port is free
if command -v lsof &> /dev/null; then
    if check_port $PORT; then
        print_error "Port $PORT is still in use! Attempting emergency cleanup..."
        kill_port $PORT
        sleep 2
        
        # Final verification
        if check_port $PORT; then
            print_error "Port $PORT is still occupied. Please manually kill processes or use a different port."
            print_info "Try: lsof -i :$PORT"
            print_info "Or use: ./start.sh --simple-cleanup"
            exit 1
        else
            print_success "Port $PORT is now free. Proceeding with startup..."
        fi
    else
        print_success "Port $PORT is confirmed free. Starting application..."
    fi
fi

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
    print_error "Application failed to start (exit code: $APP_EXIT_CODE)"
    
    # Check if it's a port conflict
    if lsof -Pi :$PORT -sTCP:LISTEN >/dev/null 2>&1; then
        print_warning "Port $PORT is still in use. Attempting additional cleanup..."
        kill_port $PORT
        echo ""
        print_status "Retrying application startup..."
        if [[ "$ENVIRONMENT" == "prod" ]]; then
            exec uvicorn app.main:app --host $HOST --port $PORT --workers $WORKERS
        else
            exec uvicorn app.main:app --host $HOST --port $PORT --reload
        fi
    else
        print_info "Check the error messages above for troubleshooting"
        print_info "Use './start.sh --status' to check service status"
        exit $APP_EXIT_CODE
    fi
fi