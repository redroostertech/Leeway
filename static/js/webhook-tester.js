// Webhook tester JavaScript file
/**
 * SMS Gateway Dashboard - Webhook Tester JavaScript
 * Handles real-time monitoring, live message feed, and testing functionality
 */

// Global variables
let feedInterval = null;
let isLiveFeedActive = true;
let messageCount = 0;

// Initialize dashboard
document.addEventListener('DOMContentLoaded', function() {
    initializeDashboard();
    startLiveFeed();
    loadServiceInfo();
});

// Initialize dashboard components
async function initializeDashboard() {
    try {
        // Load initial stats
        await loadStats();
        
        // Load test messages
        await loadTestMessages();
        
        // Setup feed toggle
        document.getElementById('feedToggle').addEventListener('click', toggleLiveFeed);
        
    } catch (error) {
        showNotification('Error initializing dashboard: ' + error.message, 'error');
    }
}

// Load service statistics
async function loadStats() {
    try {
        const result = await adminAuth.apiRequestJson('/api/v1/stats');
        
        // Update status cards
        document.getElementById('messagesToday').textContent = result.messages_today || 0;
        document.getElementById('activeUsers').textContent = result.active_users || 0;
        document.getElementById('aiQueries').textContent = result.ai_queries || 0;
        
    } catch (error) {
        console.error('Error loading stats:', error);
    }
}

// Load service information
async function loadServiceInfo() {
    try {
        const result = await adminAuth.apiRequestJson('/api/v1/config');
        
        document.getElementById('smsProviders').textContent = result.sms_providers?.join(', ') || 'None';
        document.getElementById('aiProviders').textContent = result.ai_providers?.join(', ') || 'None';
        document.getElementById('costTrackingStatus').textContent = result.cost_tracking ? 'Enabled' : 'Disabled';
        document.getElementById('memoryStatus').textContent = result.memory_enabled ? 'Online' : 'Offline';
        
    } catch (error) {
        console.error('Error loading service info:', error);
    }
}

// Live feed functionality
function startLiveFeed() {
    if (feedInterval) clearInterval(feedInterval);
    
    feedInterval = setInterval(async () => {
        if (isLiveFeedActive) {
            await loadTestMessages();
        }
    }, 5000); // Refresh every 5 seconds
}

function toggleLiveFeed() {
    const toggleBtn = document.getElementById('feedToggle');
    isLiveFeedActive = !isLiveFeedActive;
    
    if (isLiveFeedActive) {
        toggleBtn.innerHTML = '<i class="fas fa-play"></i> Live';
        toggleBtn.className = 'feed-toggle active';
        startLiveFeed();
    } else {
        toggleBtn.innerHTML = '<i class="fas fa-pause"></i> Paused';
        toggleBtn.className = 'feed-toggle inactive';
        if (feedInterval) clearInterval(feedInterval);
    }
}

async function refreshFeed() {
    await loadTestMessages();
    showNotification('Feed refreshed', 'info');
}

// Webhook Test Functions
document.getElementById('webhookForm').addEventListener('submit', async function(e) {
    e.preventDefault();
    
    const submitBtn = e.target.querySelector('button[type="submit"]');
    const originalText = submitBtn.innerHTML;
    
    try {
        submitBtn.innerHTML = '<div class="loading"></div> Sending...';
        submitBtn.disabled = true;
        
        const provider = document.getElementById('provider').value;
        const phoneNumber = document.getElementById('phoneNumber').value;
        const message = document.getElementById('message').value;
        
        const response = await adminAuth.apiRequest(`/admin/api/test/webhook?provider=${encodeURIComponent(provider)}&phone_number=${encodeURIComponent(phoneNumber)}&message=${encodeURIComponent(message)}`, {
            method: 'POST'
        });
        
        const result = await response.json();
        
        document.getElementById('webhookResults').style.display = 'block';
        document.getElementById('webhookResponse').textContent = JSON.stringify(result, null, 2);
        
        if (result.success) {
            document.getElementById('webhookResponse').className = 'status-success';
            showNotification('Test message sent successfully!', 'success');
            
            // Clear form
            document.getElementById('message').value = '';
            
            // Refresh feed after a short delay
            setTimeout(loadTestMessages, 1000);
        } else {
            document.getElementById('webhookResponse').className = 'status-error';
            showNotification('Failed to send test message', 'error');
        }
        
    } catch (error) {
        document.getElementById('webhookResults').style.display = 'block';
        document.getElementById('webhookResponse').textContent = `Error: ${error.message}`;
        document.getElementById('webhookResponse').className = 'status-error';
        showNotification('Error sending test message: ' + error.message, 'error');
    } finally {
        submitBtn.innerHTML = originalText;
        submitBtn.disabled = false;
    }
});

// Quick Action Functions
async function testPrivacyCommand() {
    const phoneNumber = document.getElementById('phoneNumber').value || '+254712345678';
    const message = 'PRIVACY';
    
    document.getElementById('phoneNumber').value = phoneNumber;
    document.getElementById('message').value = message;
    document.getElementById('provider').value = 'twilio';
    
    showNotification('Privacy command test ready - click Send Test Message', 'info');
}

async function testLanguageDetection() {
    const phoneNumber = document.getElementById('phoneNumber').value || '+254712345678';
    const message = 'Bonjour, comment allez-vous?';
    
    document.getElementById('phoneNumber').value = phoneNumber;
    document.getElementById('message').value = message;
    document.getElementById('provider').value = 'twilio';
    
    showNotification('Language detection test ready - click Send Test Message', 'info');
}

async function testCostLimit() {
    const phoneNumber = document.getElementById('phoneNumber').value || '+254712345678';
    const message = 'This is a very long message that should test the cost limit system and see how it handles messages that might exceed the user\'s available credits. Let\'s make this message even longer to ensure we hit the limit.';
    
    document.getElementById('phoneNumber').value = phoneNumber;
    document.getElementById('message').value = message;
    document.getElementById('provider').value = 'twilio';
    
    showNotification('Cost limit test ready - click Send Test Message', 'info');
}

async function testInterruption() {
    const phoneNumber = document.getElementById('phoneNumber').value || '+254712345678';
    const message = 'Hello, I have a question about...';
    
    document.getElementById('phoneNumber').value = phoneNumber;
    document.getElementById('message').value = message;
    document.getElementById('provider').value = 'twilio';
    
    showNotification('Interruption test ready - send this message, then quickly send another', 'info');
}

// Credit Management Functions
async function getCredits() {
    const phoneNumber = document.getElementById('creditPhoneNumber').value;
    if (!phoneNumber) {
        showNotification('Please enter a phone number', 'error');
        return;
    }
    
    try {
        const result = await adminAuth.apiRequestJson(`/admin/api/test/credits/${phoneNumber}`);
        
        document.getElementById('creditResults').style.display = 'block';
        document.getElementById('creditResponse').textContent = JSON.stringify(result, null, 2);
        document.getElementById('creditResponse').className = 'status-info';
        
        showNotification(`Credits for ${phoneNumber}: ${result.credits || 0}`, 'info');
        
    } catch (error) {
        document.getElementById('creditResults').style.display = 'block';
        document.getElementById('creditResponse').textContent = `Error: ${error.message}`;
        document.getElementById('creditResponse').className = 'status-error';
        showNotification('Error getting credits: ' + error.message, 'error');
    }
}

async function setCredits() {
    const phoneNumber = document.getElementById('creditPhoneNumber').value;
    const credits = document.getElementById('credits').value;
    
    if (!phoneNumber || !credits) {
        showNotification('Please enter both phone number and credits', 'error');
        return;
    }
    
    try {
        const result = await adminAuth.apiRequestJson(`/admin/api/test/credits/${phoneNumber}?credits=${credits}`, {
            method: 'PUT'
        });
        
        document.getElementById('creditResults').style.display = 'block';
        document.getElementById('creditResponse').textContent = JSON.stringify(result, null, 2);
        document.getElementById('creditResponse').className = 'status-success';
        
        showNotification(`Credits set for ${phoneNumber}: ${credits}`, 'success');
        
    } catch (error) {
        document.getElementById('creditResults').style.display = 'block';
        document.getElementById('creditResponse').textContent = `Error: ${error.message}`;
        document.getElementById('creditResponse').className = 'status-error';
        showNotification('Error setting credits: ' + error.message, 'error');
    }
}

async function simulatePurchase() {
    const phoneNumber = document.getElementById('creditPhoneNumber').value;
    const purchaseAmount = prompt('Enter purchase amount:');
    
    if (!phoneNumber || !purchaseAmount) {
        showNotification('Please enter both phone number and purchase amount', 'error');
        return;
    }
    
    try {
        const result = await adminAuth.apiRequestJson(`/admin/api/test/credits/${phoneNumber}/simulate-purchase?purchase_amount=${purchaseAmount}`, {
            method: 'POST'
        });
        
        document.getElementById('creditResults').style.display = 'block';
        document.getElementById('creditResponse').textContent = JSON.stringify(result, null, 2);
        document.getElementById('creditResponse').className = 'status-success';
        
        showNotification(`Purchase simulated for ${phoneNumber}: ${purchaseAmount} credits`, 'success');
        
    } catch (error) {
        document.getElementById('creditResults').style.display = 'block';
        document.getElementById('creditResponse').textContent = `Error: ${error.message}`;
        document.getElementById('creditResponse').className = 'status-error';
        showNotification('Error simulating purchase: ' + error.message, 'error');
    }
}

async function simulateExpiry() {
    const phoneNumber = document.getElementById('creditPhoneNumber').value;
    
    if (!phoneNumber) {
        showNotification('Please enter a phone number', 'error');
        return;
    }
    
    if (!confirm('This will set credits to 0. Continue?')) {
        return;
    }
    
    try {
        const result = await adminAuth.apiRequestJson(`/admin/api/test/credits/${phoneNumber}/simulate-expiry`, {
            method: 'POST'
        });
        
        document.getElementById('creditResults').style.display = 'block';
        document.getElementById('creditResponse').textContent = JSON.stringify(result, null, 2);
        document.getElementById('creditResponse').className = 'status-warning';
        
        showNotification(`Credits expired for ${phoneNumber}`, 'info');
        
    } catch (error) {
        document.getElementById('creditResults').style.display = 'block';
        document.getElementById('creditResponse').textContent = `Error: ${error.message}`;
        document.getElementById('creditResponse').className = 'status-error';
        showNotification('Error simulating expiry: ' + error.message, 'error');
    }
}

// Test Messages Functions
async function loadTestMessages() {
    try {
        const result = await adminAuth.apiRequestJson('/admin/api/test/messages');
        
        const messagesContainer = document.getElementById('feedContent');
        
        if (result.messages && result.messages.length > 0) {
            const messagesHtml = result.messages.slice(-10).reverse().map(msg => `
                <div class="message-item">
                    <div class="message-header">
                        <span class="message-phone">${msg.phone_number}</span>
                        <span class="message-time">${new Date(msg.timestamp).toLocaleString()}</span>
                    </div>
                    <div class="message-content">${msg.message}</div>
                    <div class="message-meta">
                        <span class="message-provider">${msg.provider}</span>
                        <span class="message-status ${msg.status || 'pending'}">${msg.status || 'pending'}</span>
                    </div>
                </div>
            `).join('');
            
            messagesContainer.innerHTML = messagesHtml;
            messageCount = result.messages.length;
        } else {
            messagesContainer.innerHTML = `
                <div style="text-align: center; color: #666; margin-top: 50px;">
                    <i class="fas fa-comments" style="font-size: 2em; margin-bottom: 10px;"></i>
                    <p>No messages yet. Send a test message to see activity here.</p>
                </div>
            `;
            messageCount = 0;
        }
        
        // Update message count in status card
        document.getElementById('messagesToday').textContent = messageCount;
        
    } catch (error) {
        console.error('Error loading messages:', error);
        document.getElementById('feedContent').innerHTML = `
            <div style="text-align: center; color: #dc3545; margin-top: 50px;">
                <i class="fas fa-exclamation-triangle" style="font-size: 2em; margin-bottom: 10px;"></i>
                <p>Error loading messages: ${error.message}</p>
            </div>
        `;
    }
}

// Utility Functions
function showNotification(message, type = 'info') {
    const notification = document.createElement('div');
    notification.className = `notification ${type}`;
    notification.textContent = message;
    
    document.body.appendChild(notification);
    
    setTimeout(() => {
        notification.remove();
    }, 5000);
}

// Cleanup on page unload
window.addEventListener('beforeunload', function() {
    if (feedInterval) {
        clearInterval(feedInterval);
    }
});