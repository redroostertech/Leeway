#!/bin/bash

# Chirp AI Restaurant Assistant - Setup Script
# This script sets up the complete environment including Docker, Python, and all dependencies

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
        log_error ".env.example not found"
        return 1
    fi
}

# Create necessary directories
create_directories() {
    log_step "Creating necessary directories"
    
    mkdir -p logs ssl backups uploads
    log_success "Directories created"
}

# Start database services
start_services() {
    log_step "Starting database services with Docker"
    
    # Check if services are already running
    if docker ps | grep -q chirp-mongo; then
        log_info "MongoDB already running"
    else
        log_info "Starting MongoDB..."
        docker run -d \
            --name chirp-mongo \
            -p 27017:27017 \
            -v chirp_mongodb_data:/data/db \
            mongo:7
    fi
    
    if docker ps | grep -q chirp-redis; then
        log_info "Redis already running"
    else
        log_info "Starting Redis..."
        docker run -d \
            --name chirp-redis \
            -p 6379:6379 \
            -v chirp_redis_data:/data \
            redis:7-alpine redis-server --appendonly yes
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
}

# Test installation
test_installation() {
    log_step "Testing installation"
    
    # Activate virtual environment
    source venv/bin/activate
    
    # Test key imports
    python3 -c "import fastapi, uvicorn, motor, redis, twilio, langchain, openai" 2>/dev/null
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
    echo "🐦 Chirp AI Restaurant Assistant - Complete Setup"
    echo "================================================="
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
        read -p "Start MongoDB and Redis with Docker? (y/n): " -n 1 -r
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
    echo "   - OPENAI_API_KEY (required)"
    echo "   - TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_PHONE_NUMBER (required)"
    echo "   - CLOVER_ACCESS_TOKEN (optional)"
    echo
    echo "2. Start the application:"
    echo "   ./start.sh               # One-click start"
    echo "   python3 run.py dev       # Development mode"
    echo "   python3 run.py prod      # Production mode"
    echo
    echo "3. Access the web interface:"
    echo "   http://localhost:8000"
    echo
    
    if [[ $OS != "macos" ]] && groups $USER | grep -q docker; then
        log_warning "You may need to log out and back in for Docker group permissions"
    fi
}

# Run main function
main "$@"