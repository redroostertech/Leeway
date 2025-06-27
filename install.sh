#!/bin/bash

# Chirp AI Restaurant Assistant - One-Click Installer
# This script handles the complete installation and setup process

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
NC='\033[0m' # No Color

echo -e "${PURPLE}"
cat << "EOF"
   ______ __    __   ______   _______   _______ 
  /      \  \  /  | /      \ /       \ /       \
 /$$$$$$  \$$\/  | /$$$$$$  |$$$$$$$  |$$$$$$$  |
 $$ |  $$/ >$$  <  $$ |  $$/ $$ |__$$ |$$ |__$$ |
 $$ |     /$$$$  \ $$ |      $$    $$< $$    $$/ 
 $$ |   \_$$/ $$  |$$ |   __ $$$$$$$  |$$$$$$$/  
 $$ |__/  |  /$$  |$$ \__/  |$$ |  $$ |$$ |      
 $$    $$/   $$/    $$    $$/ $$ |  $$ |$$ |      
  $$$$$$/     $/      $$$$$$/  $$/   $$/ $$/       
                                                  
    AI Restaurant Assistant - Complete Installer
EOF
echo -e "${NC}"

echo "This script will install and configure everything needed to run Chirp."
echo "=================================================="
echo

# Prompt for user confirmation
read -p "Continue with installation? (y/n): " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Installation cancelled."
    exit 0
fi

echo

# Check if running as root
if [ "$EUID" -eq 0 ]; then
    echo -e "${RED}❌ Please do not run this script as root/sudo${NC}"
    echo "The script will prompt for sudo when needed."
    exit 1
fi

# Check internet connection
echo -e "${BLUE}🌐 Checking internet connection...${NC}"
if ! ping -c 1 google.com >/dev/null 2>&1; then
    echo -e "${RED}❌ No internet connection detected${NC}"
    echo "Please check your internet connection and try again."
    exit 1
fi
echo -e "${GREEN}✅ Internet connection OK${NC}"
echo

# Run the main setup script
echo -e "${BLUE}🚀 Starting complete setup process...${NC}"
echo

# Make sure we're in the right directory
cd "$(dirname "$0")"

# Run setup script
./setup.sh

# Check if setup was successful
if [ $? -eq 0 ]; then
    echo
    echo -e "${GREEN}🎉 Installation completed successfully!${NC}"
    echo "=================================================="
    echo
    
    # Ask if user wants to configure API keys now
    read -p "Would you like to configure API keys now? (y/n): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo
        echo -e "${YELLOW}📝 API Key Configuration${NC}"
        echo "You'll need the following API keys:"
        echo
        echo "1. OpenAI API Key (required for AI functionality)"
        echo "   Get it from: https://platform.openai.com/api-keys"
        echo
        echo "2. Twilio Credentials (required for phone calls)"
        echo "   Get them from: https://console.twilio.com/"
        echo "   - Account SID"
        echo "   - Auth Token" 
        echo "   - Phone Number"
        echo
        echo "3. Clover API Credentials (optional for POS integration)"
        echo "   Get them from: https://www.clover.com/developers"
        echo "   - API Key"
        echo "   - Merchant ID"
        echo "   - Access Token or Sandbox URL"
        echo
        echo "4. ElevenLabs API Key (optional for enhanced voice)"
        echo "   Get it from: https://elevenlabs.io/"
        echo "   - API Key"
        echo "   - Voice ID"
        echo "   - Agent ID (for conversational AI)"
        echo
        
        # Open .env file for editing
        if command -v nano >/dev/null 2>&1; then
            read -p "Press Enter to open .env file in nano editor..."
            nano .env
        elif command -v vim >/dev/null 2>&1; then
            read -p "Press Enter to open .env file in vim editor..."
            vim .env
        else
            echo "Please edit the .env file with your preferred text editor:"
            echo "  nano .env    # or"
            echo "  vim .env     # or"
            echo "  code .env    # if you have VS Code"
        fi
    fi
    
    echo
    echo -e "${GREEN}🚀 Ready to start Chirp!${NC}"
    echo
    echo "To start the application:"
    echo -e "${BLUE}  ./start.sh${NC}              # Quick start with Docker services"
    echo -e "${BLUE}  python3 run.py dev${NC}      # Development mode"
    echo -e "${BLUE}  python3 run.py prod${NC}     # Production mode"
    echo
    echo "Web interface will be available at:"
    echo -e "${BLUE}  http://localhost:8000${NC}"
    echo
    echo "For help and documentation:"
    echo -e "${BLUE}  cat README.md${NC}           # Full documentation"
    echo -e "${BLUE}  cat QUICKSTART.md${NC}      # Quick start guide"
    echo -e "${BLUE}  python3 run.py --help${NC}  # Command line options"
    echo
    
    # Ask if user wants to start now
    read -p "Would you like to start Chirp now? (y/n): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo
        echo -e "${GREEN}🚀 Starting Chirp AI Restaurant Assistant...${NC}"
        ./start.sh
    else
        echo
        echo -e "${YELLOW}💡 When you're ready to start, run: ${BLUE}./start.sh${NC}"
    fi
    
else
    echo
    echo -e "${RED}❌ Installation failed${NC}"
    echo "Please check the errors above and try again."
    echo
    echo "For help:"
    echo "1. Check the QUICKSTART.md file"
    echo "2. Ensure you have internet connection"
    echo "3. Make sure you have sufficient permissions"
    exit 1
fi