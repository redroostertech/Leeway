#!/bin/bash

echo "🔧 Docker Desktop Fix Script"
echo "This script will help fix Docker Desktop startup issues"
echo ""

# Check if Docker Desktop is running
if pgrep -f "Docker.app" >/dev/null; then
    echo "❌ Docker Desktop processes are still running"
    echo "Please quit Docker Desktop completely:"
    echo "1. Click the Docker icon in your menu bar"
    echo "2. Select 'Quit Docker Desktop'"
    echo "3. Wait 10 seconds"
    echo "4. Run this script again"
    exit 1
fi

echo "✅ Docker Desktop is not running"
echo ""

# Remove any corrupted Docker data
echo "🧹 Cleaning up corrupted Docker data..."
if [ -d "/Users/michaelwestbrooksii/Library/Containers/com.docker.docker/Data/vms" ]; then
    echo "Removing VM data..."
    rm -rf "/Users/michaelwestbrooksii/Library/Containers/com.docker.docker/Data/vms"
fi

if [ -d "/Users/michaelwestbrooksii/Library/Containers/com.docker.docker/Data/log" ]; then
    echo "Removing old logs..."
    rm -rf "/Users/michaelwestbrooksii/Library/Containers/com.docker.docker/Data/log"
fi

echo "✅ Cleanup complete"
echo ""

# Start Docker Desktop fresh
echo "🚀 Starting Docker Desktop..."
open "/Applications/Docker.app/Contents/MacOS/Docker Desktop.app"

echo ""
echo "⏳ Docker Desktop is starting..."
echo "This may take 1-2 minutes for first-time setup"
echo ""
echo "✅ Next steps:"
echo "1. Wait for the Docker icon to appear in your menu bar"
echo "2. Wait for it to turn green (may take 30-60 seconds)"
echo "3. Once green, run: ./wait-for-docker.sh"
echo "4. Then run: ./setup.sh"
echo ""
echo "If Docker fails to start, you may need to restart your computer first."