// Webhook tester JavaScript file
/**
 * SMS Gateway Dashboard - Webhook Tester JavaScript
 * Handles real-time monitoring, live message feed, and testing functionality
 */

// Global variables
let websocket = null;
let isLiveFeedActive = true;
let messageCount = 0;
let reconnectAttempts = 0;
let maxReconnectAttempts = 5;

// Pagination variables
let currentPage = 1;
let totalPages = 1;
let messagesPerPage = 20;
let totalMessages = 0;
let messagesToday = 0;
let currentFilters = {
    phone_number: '',
    provider: '',
    status: '',
    search: '',
    date_filter: 'today'
};

// Initialize dashboard
document.addEventListener('DOMContentLoaded', function() {
    console.log('🚀 [FRONTEND] Dashboard DOM loaded, initializing...');
    initializeDashboard();
    console.log('🔗 [FRONTEND] Connecting to WebSocket...');
    connectWebSocket();
    console.log('📊 [FRONTEND] Loading service info...');
    loadServiceInfo();
    console.log('✅ [FRONTEND] Dashboard initialization complete');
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
        
        // Setup pagination
        initializePagination();
        
        // Setup filters
        initializeFilters();
        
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

// WebSocket connection management
function connectWebSocket() {
    if (websocket && websocket.readyState === WebSocket.OPEN) {
        console.log('🔗 [FRONTEND] WebSocket already connected');
        return;
    }
    
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/webhook_tester`;
    
    console.log('🔗 [FRONTEND] Attempting to connect to WebSocket:', wsUrl);
    
    try {
        websocket = new WebSocket(wsUrl);
        
        websocket.onopen = function(event) {
            console.log('✅ [FRONTEND] WebSocket connected successfully');
            reconnectAttempts = 0;
            updateConnectionStatus(true);
            
            // Send initial message to subscribe to webhook updates
            const subscribeMessage = {
                type: 'subscribe',
                channel: 'webhook_messages'
            };
            console.log('📤 [FRONTEND] Sending subscription message:', subscribeMessage);
            websocket.send(JSON.stringify(subscribeMessage));
            
            // Request initial paginated data
            requestMessages();
        };
        
        websocket.onmessage = function(event) {
            console.log('📨 [FRONTEND] Raw WebSocket message received:', event.data);
            
            if (!isLiveFeedActive) {
                console.log('⏸️ [FRONTEND] Live feed is paused, ignoring message');
                return;
            }
            
            try {
                const data = JSON.parse(event.data);
                console.log('📨 [FRONTEND] Parsed WebSocket message:', data);
                handleWebSocketMessage(data);
            } catch (error) {
                console.error('❌ [FRONTEND] Error parsing WebSocket message:', error);
                console.error('❌ [FRONTEND] Raw message was:', event.data);
            }
        };
        
        websocket.onclose = function(event) {
            console.log('🔌 [FRONTEND] WebSocket disconnected:', event.code, event.reason);
            updateConnectionStatus(false);
            
            // Attempt to reconnect if not manually closed
            if (reconnectAttempts < maxReconnectAttempts && isLiveFeedActive) {
                reconnectAttempts++;
                console.log(`🔄 [FRONTEND] Attempting to reconnect (${reconnectAttempts}/${maxReconnectAttempts})...`);
                setTimeout(() => connectWebSocket(), 3000 * reconnectAttempts);
            }
        };
        
        websocket.onerror = function(error) {
            console.error('❌ [FRONTEND] WebSocket error:', error);
            updateConnectionStatus(false);
        };
        
    } catch (error) {
        console.error('❌ [FRONTEND] Error creating WebSocket connection:', error);
        updateConnectionStatus(false);
    }
}

function handleWebSocketMessage(data) {
    console.log('🔔 [FRONTEND] Received WebSocket message:', data);
    
    switch (data.type) {
        case 'new_message':
            console.log('📱 [FRONTEND] Processing new message:', data.message);
            // Update today's message count
            messagesToday++;
            document.getElementById('messagesToday').textContent = messagesToday;
            
            // Only add to feed if on first page and no active filters
            if (currentPage === 1 && !hasActiveFilters()) {
                console.log('✅ [FRONTEND] Adding message to feed');
                addNewMessageToFeed(data.message);
                // Also increment total messages for pagination
                totalMessages++;
                updatePaginationInfo();
            } else {
                console.log('⏸️ [FRONTEND] Not adding to feed - page:', currentPage, 'filters:', hasActiveFilters());
            }
            break;
        case 'message_update':
            console.log('📝 [FRONTEND] Processing message update:', data.message);
            updateMessageInFeed(data.message);
            break;
        case 'stats_update':
            console.log('📊 [FRONTEND] Processing stats update:', data.stats);
            updateStats(data.stats);
            break;
        case 'paginated_messages':
            console.log('📄 [FRONTEND] Processing paginated messages');
            loadPaginatedMessages(data);
            break;
        case 'bulk_messages':
            console.log('📦 [FRONTEND] Processing bulk messages');
            // Legacy support
            loadMessagesFromData(data.messages);
            break;
        default:
            console.log('❓ [FRONTEND] Unknown WebSocket message type:', data.type);
    }
}

function addNewMessageToFeed(message) {
    console.log('🎯 [FRONTEND] Adding message to feed:', message);
    
    const messagesContainer = document.getElementById('feedContent');
    
    // Create new message element
    const messageElement = document.createElement('div');
    messageElement.className = 'message-item';
    messageElement.innerHTML = `
        <div class="message-header">
            <span class="message-phone">${message.phone_number}</span>
            <span class="message-time">${new Date(message.timestamp).toLocaleString()}</span>
        </div>
        <div class="message-content">${message.message}</div>
        <div class="message-meta">
            <span class="message-provider">${message.provider}</span>
            <span class="message-status ${message.status || 'pending'}">${message.status || 'pending'}</span>
        </div>
    `;
    
    console.log('📝 [FRONTEND] Created message element:', messageElement.innerHTML);
    
    // Add to top of feed
    messagesContainer.insertBefore(messageElement, messagesContainer.firstChild);
    
    console.log('✅ [FRONTEND] Message added to feed. Total messages:', messagesContainer.children.length);
    
    // Keep only last 10 messages
    const messages = messagesContainer.children;
    while (messages.length > messagesPerPage) {
        messagesContainer.removeChild(messages[messages.length - 1]);
    }
    
    // Add highlight animation
    messageElement.style.animation = 'messageHighlight 3s ease-out';
    
    console.log('🎨 [FRONTEND] Message highlighted and feed updated');
}

function updateMessageInFeed(updatedMessage) {
    const messagesContainer = document.getElementById('feedContent');
    const messages = messagesContainer.children;
    
    // Find and update the message by phone number and timestamp (simple approach)
    for (let messageElement of messages) {
        const phoneSpan = messageElement.querySelector('.message-phone');
        const timeSpan = messageElement.querySelector('.message-time');
        
        if (phoneSpan && phoneSpan.textContent === updatedMessage.phone_number) {
            const statusSpan = messageElement.querySelector('.message-status');
            if (statusSpan) {
                statusSpan.textContent = updatedMessage.status || 'pending';
                statusSpan.className = `message-status ${updatedMessage.status || 'pending'}`;
            }
            break;
        }
    }
}

function updateStats(stats) {
    if (stats.messages_today !== undefined) {
        document.getElementById('messagesToday').textContent = stats.messages_today;
        messageCount = stats.messages_today;
    }
    if (stats.active_users !== undefined) {
        document.getElementById('activeUsers').textContent = stats.active_users;
    }
    if (stats.ai_queries !== undefined) {
        document.getElementById('aiQueries').textContent = stats.ai_queries;
    }
}

function updateConnectionStatus(isConnected) {
    const toggleBtn = document.getElementById('feedToggle');
    if (isConnected) {
        toggleBtn.innerHTML = '<i class="fas fa-wifi"></i> Live';
        toggleBtn.className = 'btn feed-toggle active';
    } else {
        toggleBtn.innerHTML = '<i class="fas fa-wifi" style="opacity: 0.5;"></i> Disconnected';
        toggleBtn.className = 'btn feed-toggle inactive';
    }
}

function toggleLiveFeed() {
    const toggleBtn = document.getElementById('feedToggle');
    isLiveFeedActive = !isLiveFeedActive;
    
    if (isLiveFeedActive) {
        connectWebSocket();
        showNotification('Live feed enabled', 'info');
    } else {
        if (websocket && websocket.readyState === WebSocket.OPEN) {
            websocket.close();
        }
        toggleBtn.innerHTML = '<i class="fas fa-pause"></i> Paused';
        toggleBtn.className = 'btn feed-toggle inactive';
        showNotification('Live feed paused', 'info');
    }
}

async function refreshFeed() {
    // Request current page with filters
    await requestMessages();
    showNotification('Feed refreshed', 'info');
}

function loadMessagesFromData(messages) {
    const messagesContainer = document.getElementById('feedContent');
    
    if (messages && messages.length > 0) {
        const messagesHtml = messages.slice(-10).reverse().map(msg => `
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
        messageCount = messages.length;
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
        
        if (result.messages) {
            loadMessagesFromData(result.messages);
        }
        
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

// Pagination and Filtering Functions

function initializePagination() {
    messagesPerPage = parseInt(document.getElementById('pageSize').value);
}

function initializeFilters() {
    // Add debounced search input handler
    let searchTimeout;
    document.getElementById('searchMessages').addEventListener('input', function() {
        clearTimeout(searchTimeout);
        searchTimeout = setTimeout(applyFilters, 500);
    });
}

function requestMessages() {
    if (websocket && websocket.readyState === WebSocket.OPEN) {
        websocket.send(JSON.stringify({
            type: 'request_paginated_messages',
            page: currentPage,
            limit: messagesPerPage,
            filters: currentFilters
        }));
    } else {
        // Fallback to HTTP request with pagination
        loadTestMessagesWithPagination();
    }
}

async function loadTestMessagesWithPagination() {
    try {
        const params = new URLSearchParams({
            page: currentPage,
            limit: messagesPerPage,
            ...currentFilters
        });
        
        const result = await adminAuth.apiRequestJson(`/admin/api/test/messages?${params}`);
        
        if (result) {
            loadPaginatedMessages(result);
        }
        
    } catch (error) {
        console.error('Error loading paginated messages:', error);
        document.getElementById('feedContent').innerHTML = `
            <div style="text-align: center; color: #dc3545; margin-top: 50px;">
                <i class="fas fa-exclamation-triangle" style="font-size: 2em; margin-bottom: 10px;"></i>
                <p>Error loading messages: ${error.message}</p>
            </div>
        `;
    }
}

function loadPaginatedMessages(data) {
    const messagesContainer = document.getElementById('feedContent');
    
    // Update pagination state from response
    totalMessages = data.total || data.total_count || 0;
    totalPages = Math.ceil(totalMessages / messagesPerPage);
    currentPage = data.page || 1;
    
    // Update today's message count if provided in response
    if (data.messages_today !== undefined) {
        messagesToday = data.messages_today;
        document.getElementById('messagesToday').textContent = messagesToday;
    } else if (data.total_count !== undefined && !hasActiveFilters()) {
        // If no filters are active, the total_count represents today's messages
        messagesToday = data.total_count;
        document.getElementById('messagesToday').textContent = messagesToday;
    }
    
    // Load messages
    if (data.messages && data.messages.length > 0) {
        const messagesHtml = data.messages.map(msg => `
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
    } else {
        messagesContainer.innerHTML = `
            <div style="text-align: center; color: #666; margin-top: 50px;">
                <i class="fas fa-comments" style="font-size: 2em; margin-bottom: 10px;"></i>
                <p>No messages found matching your criteria.</p>
            </div>
        `;
    }
    
    // Update pagination UI
    updatePaginationUI();
    updateResultsCount();
}

function updatePaginationUI() {
    const paginationContainer = document.getElementById('paginationContainer');
    
    if (totalPages > 1) {
        paginationContainer.style.display = 'flex';
        
        // Update pagination info
        updatePaginationInfo();
        
        // Update navigation buttons
        document.getElementById('firstPageBtn').disabled = currentPage === 1;
        document.getElementById('prevPageBtn').disabled = currentPage === 1;
        document.getElementById('nextPageBtn').disabled = currentPage === totalPages;
        document.getElementById('lastPageBtn').disabled = currentPage === totalPages;
        
        // Update page numbers
        updatePageNumbers();
    } else {
        paginationContainer.style.display = 'none';
    }
}

function updatePaginationInfo() {
    const startItem = (currentPage - 1) * messagesPerPage + 1;
    const endItem = Math.min(currentPage * messagesPerPage, totalMessages);
    
    document.getElementById('paginationInfo').textContent = 
        `Page ${currentPage} of ${totalPages} (${startItem}-${endItem} of ${totalMessages} messages)`;
}

function updatePageNumbers() {
    const paginationPages = document.getElementById('paginationPages');
    paginationPages.innerHTML = '';
    
    // Calculate page range to show
    const maxPages = 5;
    let startPage = Math.max(1, currentPage - Math.floor(maxPages / 2));
    let endPage = Math.min(totalPages, startPage + maxPages - 1);
    
    // Adjust start page if we're near the end
    if (endPage - startPage < maxPages - 1) {
        startPage = Math.max(1, endPage - maxPages + 1);
    }
    
    // Add page numbers
    for (let i = startPage; i <= endPage; i++) {
        const pageBtn = document.createElement('button');
        pageBtn.className = `page-number ${i === currentPage ? 'active' : ''}`;
        pageBtn.textContent = i;
        pageBtn.onclick = () => goToPage(i);
        paginationPages.appendChild(pageBtn);
    }
}

function updateResultsCount() {
    const resultsCount = document.getElementById('resultsCount');
    const startItem = (currentPage - 1) * messagesPerPage + 1;
    const endItem = Math.min(currentPage * messagesPerPage, totalMessages);
    
    resultsCount.textContent = `Showing ${startItem}-${endItem} of ${totalMessages} messages`;
}

function goToPage(page) {
    if (page >= 1 && page <= totalPages && page !== currentPage) {
        currentPage = page;
        requestMessages();
    }
}

function goToPreviousPage() {
    if (currentPage > 1) {
        goToPage(currentPage - 1);
    }
}

function goToNextPage() {
    if (currentPage < totalPages) {
        goToPage(currentPage + 1);
    }
}

function changePageSize() {
    messagesPerPage = parseInt(document.getElementById('pageSize').value);
    currentPage = 1; // Reset to first page
    requestMessages();
}

function applyFilters() {
    // Collect filter values
    currentFilters = {
        search: document.getElementById('searchMessages').value.trim(),
        provider: document.getElementById('filterProvider').value,
        status: document.getElementById('filterStatus').value,
        phone_number: document.getElementById('filterPhone').value.trim(),
        date_filter: document.getElementById('filterDate').value
    };
    
    // Reset to first page when applying filters
    currentPage = 1;
    
    // Request filtered data
    requestMessages();
}

function clearFilters() {
    // Clear all filter inputs
    document.getElementById('searchMessages').value = '';
    document.getElementById('filterProvider').value = '';
    document.getElementById('filterStatus').value = '';
    document.getElementById('filterPhone').value = '';
    document.getElementById('filterDate').value = 'today'; // Reset to today
    
    // Reset filters object
    currentFilters = {
        search: '',
        provider: '',
        status: '',
        phone_number: '',
        date_filter: 'today'
    };
    
    // Reset to first page
    currentPage = 1;
    
    // Request unfiltered data
    requestMessages();
    
    showNotification('Filters cleared', 'info');
}

function hasActiveFilters() {
    // Check if any filters are active (excluding default date filter)
    const hasFilters = currentFilters.search !== '' || 
           currentFilters.provider !== '' || 
           currentFilters.status !== '' || 
           currentFilters.phone_number !== '' ||
           (currentFilters.date_filter !== 'today' && currentFilters.date_filter !== '');
    
    console.log('🔍 [FRONTEND] Filter check:', {
        search: currentFilters.search,
        provider: currentFilters.provider,
        status: currentFilters.status,
        phone_number: currentFilters.phone_number,
        date_filter: currentFilters.date_filter,
        hasActiveFilters: hasFilters
    });
    
    return hasFilters;
}

// Override the original loadTestMessages to use pagination
const originalLoadTestMessages = loadTestMessages;
loadTestMessages = function() {
    requestMessages();
};

// Cleanup on page unload
window.addEventListener('beforeunload', function() {
    if (websocket && websocket.readyState === WebSocket.OPEN) {
        websocket.close();
    }
});