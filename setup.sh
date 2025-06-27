#!/bin/bash

# SMS-Based AI Chat Service - Setup Script
# Sets up the complete environment including Docker, Python, and all dependencies

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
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

log_step() {
    echo -e "${BLUE}🔄 $1...${NC}"
}

# Detect operating system
detect_os() {
    if [[ "$OSTYPE" == "linux-gnu"* ]]; then
        if [ -f /etc/os-release ]; then
            . /etc/os-release
            OS=$ID
            VER=$VERSION_ID
        else
            OS="unknown"
        fi
    elif [[ "$OSTYPE" == "darwin"* ]]; then
        OS="macos"
    elif [[ "$OSTYPE" == "msys" ]] || [[ "$OSTYPE" == "cygwin" ]]; then
        OS="windows"
    else
        OS="unknown"
    fi
    
    log_info "Detected OS: $OS"
}

# Check if command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Check Python version
check_python() {
    log_step "Checking Python installation"
    
    if command_exists python3; then
        PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
        PYTHON_MAJOR=$(echo $PYTHON_VERSION | cut -d. -f1)
        PYTHON_MINOR=$(echo $PYTHON_VERSION | cut -d. -f2)
        
        if [ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -ge 11 ]; then
            log_success "Python $PYTHON_VERSION found"
            return 0
        else
            log_error "Python 3.11+ required. Found Python $PYTHON_VERSION"
            return 1
        fi
    else
        log_error "Python 3 not found"
        return 1
    fi
}

# Install Python
install_python() {
    log_step "Installing Python 3.11+"
    
    case $OS in
        "ubuntu"|"debian")
            sudo apt update
            sudo apt install -y python3.11 python3.11-venv python3.11-pip python3.11-dev
            # Make python3.11 the default python3
            sudo update-alternatives --install /usr/bin/python3 python3 /usr/bin/python3.11 1
            ;;
        "centos"|"rhel"|"fedora")
            if command_exists dnf; then
                sudo dnf install -y python3.11 python3.11-pip python3.11-devel
            else
                sudo yum install -y python3.11 python3.11-pip python3.11-devel
            fi
            ;;
        "macos")
            if command_exists brew; then
                brew install python@3.11
                brew link python@3.11
            else
                log_error "Homebrew not found. Please install Homebrew first:"
                log_info "/bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
                return 1
            fi
            ;;
        *)
            log_error "Automatic Python installation not supported for $OS"
            log_info "Please install Python 3.11+ manually and run this script again"
            return 1
            ;;
    esac
    
    log_success "Python installation completed"
}

# Check Docker
check_docker() {
    log_step "Checking Docker installation"
    
    if command_exists docker; then
        if docker --version >/dev/null 2>&1; then
            log_success "Docker found: $(docker --version)"
            return 0
        else
            log_warning "Docker found but not accessible"
            return 1
        fi
    else
        log_warning "Docker not found"
        return 1
    fi
}

# Install Docker
install_docker() {
    log_step "Installing Docker"
    
    case $OS in
        "ubuntu"|"debian")
            # Remove old versions
            sudo apt-get remove -y docker docker-engine docker.io containerd runc || true
            
            # Install dependencies
            sudo apt-get update
            sudo apt-get install -y \
                apt-transport-https \
                ca-certificates \
                curl \
                gnupg \
                lsb-release
            
            # Add Docker's official GPG key
            curl -fsSL https://download.docker.com/linux/$OS/gpg | sudo gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg
            
            # Set up the stable repository
            echo \
                "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://download.docker.com/linux/$OS \
                $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
            
            # Install Docker Engine
            sudo apt-get update
            sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
            
            # Add user to docker group
            sudo usermod -aG docker $USER
            ;;
        "centos"|"rhel"|"fedora")
            # Remove old versions
            sudo yum remove -y docker docker-client docker-client-latest docker-common docker-latest || true
            
            # Install dependencies
            if command_exists dnf; then
                sudo dnf install -y yum-utils
                sudo yum-config-manager --add-repo https://download.docker.com/linux/centos/docker-ce.repo
                sudo dnf install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
            else
                sudo yum install -y yum-utils
                sudo yum-config-manager --add-repo https://download.docker.com/linux/centos/docker-ce.repo
                sudo yum install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
            fi
            
            # Add user to docker group
            sudo usermod -aG docker $USER
            ;;
        "macos")
            if command_exists brew; then
                brew install --cask docker
                log_info "Please start Docker Desktop manually after installation"
            else
                log_error "Homebrew not found. Please install Docker Desktop manually:"
                log_info "https://docs.docker.com/desktop/mac/install/"
                return 1
            fi
            ;;
        *)
            log_error "Automatic Docker installation not supported for $OS"
            log_info "Please install Docker manually and run this script again"
            return 1
            ;;
    esac
    
    log_success "Docker installation completed"
    log_warning "You may need to log out and back in for Docker group permissions to take effect"
}

# Start Docker service
start_docker() {
    log_step "Starting Docker service"
    
    case $OS in
        "ubuntu"|"debian"|"centos"|"rhel"|"fedora")
            sudo systemctl enable docker
            sudo systemctl start docker
            ;;
        "macos")
            # Check if Docker Desktop is running
            if docker info >/dev/null 2>&1; then
                log_success "Docker Desktop is already running"
            elif pgrep -f "Docker Desktop" > /dev/null; then
                log_info "Docker Desktop is starting up..."
                # Wait for Docker to be ready
                for i in {1..12}; do
                    if docker info >/dev/null 2>&1; then
                        log_success "Docker Desktop is now ready"
                        break
                    fi
                    sleep 5
                done
            else
                log_warning "Docker Desktop is not running"
                log_info "Attempting to start Docker Desktop..."
                open -a Docker
                
                # Wait for Docker Desktop to start
                log_info "Waiting for Docker Desktop to start (up to 60 seconds)..."
                for i in {1..12}; do
                    if docker info >/dev/null 2>&1; then
                        log_success "Docker Desktop started successfully"
                        break
                    fi
                    log_info "Waiting... ($((i*5)) seconds)"
                    sleep 5
                done
                
                # Final check
                if ! docker info >/dev/null 2>&1; then
                    log_warning "Docker Desktop failed to start automatically"
                    log_info "Please start Docker Desktop manually from Applications"
                    return 1
                fi
            fi
            ;;
    esac
    
    # Test Docker
    if docker info >/dev/null 2>&1; then
        if docker run --rm hello-world >/dev/null 2>&1; then
            log_success "Docker is working correctly"
        else
            log_warning "Docker test failed - you may need to restart your session"
        fi
    else
        log_warning "Docker is not accessible"
        return 1
    fi
}

# Install system dependencies
install_system_deps() {
    log_step "Installing system dependencies"
    
    case $OS in
        "ubuntu"|"debian")
            sudo apt-get update
            sudo apt-get install -y curl git build-essential netcat
            ;;
        "centos"|"rhel"|"fedora")
            if command_exists dnf; then
                sudo dnf install -y curl git gcc gcc-c++ make nmap-ncat
            else
                sudo yum install -y curl git gcc gcc-c++ make nc
            fi
            ;;
        "macos")
            if command_exists brew; then
                brew install curl git netcat
            else
                log_warning "Homebrew recommended for macOS dependencies"
            fi
            ;;
    esac
    
    log_success "System dependencies installed"
}

# Create virtual environment
create_venv() {
    log_step "Creating Python virtual environment"
    
    if [ -d "venv" ]; then
        log_info "Virtual environment already exists"
        return 0
    fi
    
    python3 -m venv venv
    log_success "Virtual environment created"
}

# Install Python dependencies
install_python_deps() {
    log_step "Installing Python dependencies"
    
    # Activate virtual environment
    source venv/bin/activate
    
    # Upgrade pip
    pip install --upgrade pip
    
    # Install requirements
    if [ -f "requirements.txt" ]; then
        pip install -r requirements.txt
        log_success "Python dependencies installed"
    else
        log_error "requirements.txt not found"
        return 1
    fi
}

# Create environment file
create_env_file() {
    log_step "Creating environment configuration"
    
    if [ -f ".env" ]; then
        log_info ".env file already exists"
        return 0
    fi
    
    if [ -f ".env.example" ]; then
        cp .env.example .env
        log_success ".env file created from template"
        log_warning "Please edit .env file with your API keys and configuration"
    else
        # Create a basic .env file with required variables
        cat > .env << 'EOF'
# SMS-Based AI Chat Service Environment Configuration

# Database Configuration
MONGODB_URL=mongodb://admin:password123@localhost:27017/sms_ai_service?authSource=admin
REDIS_URL=redis://localhost:6379/0
RABBITMQ_URL=amqp://admin:password123@localhost:5672/sms_ai_service

# SMS Gateway Configuration
AFRICAS_TALKING_API_KEY=your_at_api_key_here
AFRICAS_TALKING_USERNAME=your_at_username_here
TWILIO_ACCOUNT_SID=your_twilio_sid_here
TWILIO_AUTH_TOKEN=your_twilio_token_here
SMS_PROVIDER_PRIMARY=africas_talking
SMS_PROVIDER_FALLBACK=twilio

# AI Provider Configuration
GEMINI_API_KEY=your_gemini_key_here
CLAUDE_API_KEY=your_claude_key_here
OPENAI_API_KEY=your_openai_key_here
CHROMA_HOST=localhost
CHROMA_PORT=8001

# Cost Optimization
AI_ROUTING_ENABLED=true
MAX_COST_PER_QUERY=0.0035
COST_TRACKING_ENABLED=true

# Language & RAG Configuration
RAG_ENABLED=true
EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
CHUNK_SIZE=256
RETRIEVAL_K=3
SIMILARITY_THRESHOLD=0.75
SUPPORTED_LANGUAGES=sw,en,yo,ha,lg
FASTTEXT_MODEL_PATH=data/languages/lid.176.bin

# Memory System for SMS
MEMORY_ENABLED=true
REFLECTION_ENABLED=true
LEARNING_ENABLED=true
WORKING_MEMORY_TTL=1800
EPISODIC_MEMORY_RETENTION_DAYS=180

# Payment Integration
MPESA_CONSUMER_KEY=your_mpesa_consumer_key_here
MPESA_CONSUMER_SECRET=your_mpesa_consumer_secret_here
MPESA_SHORTCODE=your_shortcode_here

# Application Configuration
DEBUG=true
LOG_LEVEL=INFO
HOST=0.0.0.0
PORT=1738
EOF
        log_success ".env file created with default configuration"
        log_warning "Please edit .env file with your actual API keys and configuration"
    fi
}

# Create necessary directories
create_directories() {
    log_step "Creating necessary directories"
    
    mkdir -p logs data/knowledge data/languages data/pricing credentials
    log_success "Directories created"
}

# Start database services
start_services() {
    log_step "Starting database services with Docker"
    
    # Check if services are already running
    if docker ps | grep -q sms-ai-mongo; then
        log_info "MongoDB already running"
    else
        log_info "Starting MongoDB..."
        docker run -d \
            --name sms-ai-mongo \
            -p 27017:27017 \
            -e MONGO_INITDB_ROOT_USERNAME=admin \
            -e MONGO_INITDB_ROOT_PASSWORD=password123 \
            -v sms_ai_mongodb_data:/data/db \
            mongo:7
    fi
    
    if docker ps | grep -q sms-ai-redis; then
        log_info "Redis already running"
    else
        log_info "Starting Redis..."
        docker run -d \
            --name sms-ai-redis \
            -p 6379:6379 \
            -v sms_ai_redis_data:/data \
            redis:7-alpine redis-server --appendonly yes
    fi
    
    if docker ps | grep -q sms-ai-chroma; then
        log_info "ChromaDB already running"
    else
        log_info "Starting ChromaDB..."
        docker run -d \
            --name sms-ai-chroma \
            -p 8001:8000 \
            -v sms_ai_chroma_data:/chroma/chroma \
            chromadb/chroma:latest
    fi
    
    if docker ps | grep -q sms-ai-rabbitmq; then
        log_info "RabbitMQ already running"
    else
        log_info "Starting RabbitMQ with delayed message exchange plugin..."
        
        # Build custom RabbitMQ image if it doesn't exist
        if ! docker images | grep -q sms-ai-rabbitmq; then
            log_info "Building custom RabbitMQ image..."
            docker build -f Dockerfile.rabbitmq -t sms-ai-rabbitmq .
        fi
        
        docker run -d \
            --name sms-ai-rabbitmq \
            -p 5672:5672 \
            -p 15672:15672 \
            -e RABBITMQ_DEFAULT_USER=admin \
            -e RABBITMQ_DEFAULT_PASS=password123 \
            -e RABBITMQ_DEFAULT_VHOST=sms_ai_service \
            -v sms_ai_rabbitmq_data:/var/lib/rabbitmq \
            -v sms_ai_rabbitmq_logs:/var/log/rabbitmq \
            sms-ai-rabbitmq
    fi
    
    log_success "Database services started"
    
    # Wait for services to be ready
    log_step "Waiting for services to be ready"
    sleep 5
    
    # Test connections
    if nc -z localhost 27017 2>/dev/null; then
        log_success "MongoDB is accessible"
    else
        log_warning "MongoDB not accessible yet"
    fi
    
    if nc -z localhost 6379 2>/dev/null; then
        log_success "Redis is accessible"
    else
        log_warning "Redis not accessible yet"
    fi
    
    if nc -z localhost 8001 2>/dev/null; then
        log_success "ChromaDB is accessible"
    else
        log_warning "ChromaDB not accessible yet"
    fi
    
    if nc -z localhost 5672 2>/dev/null; then
        log_success "RabbitMQ is accessible"
        log_info "RabbitMQ Management: http://localhost:15672 (admin/password123)"
    else
        log_warning "RabbitMQ not accessible yet"
    fi
}

# Test installation
test_installation() {
    log_step "Testing installation"
    
    # Activate virtual environment
    source venv/bin/activate
    
    # Test key imports
    python3 -c "import fastapi, uvicorn, motor, redis, anthropic, google.generativeai, openai, twilio" 2>/dev/null
    if [ $? -eq 0 ]; then
        log_success "All Python modules imported successfully"
    else
        log_error "Some Python modules failed to import"
        return 1
    fi
    
    log_success "Installation test passed"
}

# Main setup function
main() {
    echo "📱 SMS-Based AI Chat Service - Complete Setup"
    echo "============================================="
    echo
    
    # Change to script directory
    cd "$(dirname "$0")"
    
    # Detect OS
    detect_os
    echo
    
    # Check and install Python
    if ! check_python; then
        read -p "Install Python 3.11+? (y/n): " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            install_python
        else
            log_error "Python 3.11+ is required"
            exit 1
        fi
    fi
    echo
    
    # Install system dependencies
    install_system_deps
    echo
    
    # Check and install Docker
    if ! check_docker; then
        read -p "Install Docker? (y/n): " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            install_docker
            
            if [[ $OS != "macos" ]]; then
                start_docker
            fi
        else
            log_warning "Docker is recommended for easy database setup"
        fi
    else
        # Docker exists, make sure it's running
        if [[ $OS != "macos" ]]; then
            start_docker
        fi
    fi
    echo
    
    # Python setup
    create_venv
    install_python_deps
    echo
    
    # Configuration
    create_env_file
    create_directories
    echo
    
    # Start services if Docker is available
    if command_exists docker && docker info >/dev/null 2>&1; then
        read -p "Start MongoDB, Redis, and ChromaDB with Docker? (y/n): " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            start_services
        fi
    fi
    echo
    
    # Test installation
    test_installation
    echo
    
    # Final instructions
    echo "🎉 Setup completed successfully!"
    echo "================================"
    echo
    echo "Next steps:"
    echo "1. Edit .env file with your API keys:"
    echo "   - AFRICAS_TALKING_API_KEY (required for SMS)"
    echo "   - TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN (fallback SMS)"
    echo "   - GEMINI_API_KEY, CLAUDE_API_KEY, OPENAI_API_KEY (required for AI)"
    echo "   - MPESA_CONSUMER_KEY (required for payments)"
    echo
    echo "2. Start the application:"
    echo "   ./start.sh                   # Quick start with development mode"
    echo "   ./start.sh --ngrok           # Start with ngrok tunnel for webhooks"
    echo "   python3 -m uvicorn app.main:app --host 0.0.0.0 --port 1738 --reload"
    echo
    echo "3. Access the service:"
    echo "   http://localhost:1738        # Main service"
    echo "   http://localhost:1738/docs   # API documentation"
    echo "   http://localhost:1738/health # Health check"
    echo
    echo "4. Set up SMS webhooks:"
    echo "   Africa's Talking: http://your-domain.com/api/v1/webhooks/sms/at"
    echo "   Twilio: http://your-domain.com/api/v1/webhooks/sms/twilio"
    echo "   (Use ngrok for development webhook URLs)"
    echo
    
    if [[ $OS != "macos" ]] && groups $USER | grep -q docker; then
        log_warning "You may need to log out and back in for Docker group permissions"
    fi
}

# Run main function
main "$@"