#\!/bin/bash
echo "🌐 Starting ngrok tunnel for Chirp AI..."
echo "Port: 8001"
echo "Keep this terminal open while using the app"
echo ""

# Create status file to indicate ngrok is starting
echo "starting" > .ngrok_status

# Start ngrok and capture its PID
ngrok http 8001 &
NGROK_PID=$\!
echo $NGROK_PID > .ngrok_pid

# Wait for ngrok process to start
sleep 2
if kill -0 $NGROK_PID 2>/dev/null; then
    echo "⏳ ngrok process started, waiting for tunnel..."
    
    # Wait for the tunnel to be established by checking the API
    tunnel_ready=false
    for i in {1..20}; do
        api_response=$(curl -s http://localhost:4040/api/tunnels 2>/dev/null)
        if [ $? -eq 0 ] && echo "$api_response" | grep -q "https://.*\.ngrok\.io"; then
            tunnel_ready=true
            break
        fi
        echo "   Establishing tunnel... (attempt $i/20)"
        sleep 2
    done
    
    if [ "$tunnel_ready" = "true" ]; then
        echo "ready" > .ngrok_status
        tunnel_url=$(echo "$api_response" | grep -o "https://[^\"]*\.ngrok\.io" | head -1)
        echo ""
        echo "✅ ngrok tunnel established\!"
        echo "📡 Tunnel URL: $tunnel_url"
        echo "💡 Main terminal will show the webhook URL"
        echo "💡 Keep this window open while using the app"
    else
        echo "failed" > .ngrok_status
        echo "❌ ngrok tunnel failed to establish"
        echo "   Check your internet connection and ngrok auth"
    fi
else
    echo "failed" > .ngrok_status
    echo "❌ ngrok process failed to start"
fi

# Keep the terminal open
wait $NGROK_PID
echo "ngrok stopped" > .ngrok_status
exec bash
