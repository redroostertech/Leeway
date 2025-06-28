$(document).ready(function() {
    // Check authentication
    const token = localStorage.getItem('admin_token');
    const user = JSON.parse(localStorage.getItem('admin_user') || '{}');
    
    if (!token) {
        window.location.href = '/admin/';
        return;
    }

    // Set user info
    $('#userName').text(user.username || 'Admin');
    $('#userRole').text(user.role || 'Administrator');
    $('#userAvatar').text((user.username || 'A').charAt(0).toUpperCase());
    
    // Add user email if available
    if (user.email) {
        $('#userRole').text(user.role + ' • ' + user.email);
    }

    // Event handlers
    $('#logoutBtn').on('click', handleLogout);
    $('#refreshActivity').on('click', loadActivityLogs);
    $('#refreshSMS').on('click', loadSMSHistory);
    $('#searchSMS').on('click', searchSMS);
    $('#clearSMS').on('click', clearSMSFilters);
    $('#exportSMS').on('click', exportSMS);
    $('#prevPage').on('click', function() { changePage(-1); });
    $('#nextPage').on('click', function() { changePage(1); });

    // SMS History variables
    let currentPage = 1;
    let totalPages = 1;
    let currentFilters = {};

    // Initialize dashboard
    loadDashboardData();
    loadSMSHistory();
    
    // Set up auto-refresh every 30 seconds
    setInterval(loadDashboardData, 30000);

    function loadDashboardData() {
        loadStats();
        loadActivityLogs();
        loadSystemHealth();
    }

    function loadStats() {
        $.ajax({
            url: '/admin/api/stats',
            method: 'GET',
            headers: {
                'Authorization': 'Bearer ' + token
            },
            success: function(response) {
                if (response.success) {
                    updateStats(response.data);
                }
            },
            error: function(xhr) {
                if (xhr.status === 401) {
                    // Token expired, redirect to login
                    localStorage.removeItem('admin_token');
                    localStorage.removeItem('admin_user');
                    window.location.href = '/admin/';
                }
            }
        });
    }

    function loadActivityLogs() {
        $.ajax({
            url: '/admin/api/activity',
            method: 'GET',
            headers: {
                'Authorization': 'Bearer ' + token
            },
            success: function(response) {
                if (response.success) {
                    updateActivityList(response.data);
                }
            },
            error: function(xhr) {
                if (xhr.status === 401) {
                    localStorage.removeItem('admin_token');
                    localStorage.removeItem('admin_user');
                    window.location.href = '/admin/';
                }
            }
        });
    }

    function loadSystemHealth() {
        $.ajax({
            url: '/admin/api/health',
            method: 'GET',
            headers: {
                'Authorization': 'Bearer ' + token
            },
            success: function(response) {
                if (response.success) {
                    updateSystemHealth(response.data);
                }
            },
            error: function(xhr) {
                if (xhr.status === 401) {
                    localStorage.removeItem('admin_token');
                    localStorage.removeItem('admin_user');
                    window.location.href = '/admin/';
                }
            }
        });
    }

    function updateStats(data) {
        $('#smsSent').text(data.total_sms_sent || 0);
        $('#smsReceived').text(data.total_sms_received || 0);
        $('#activeConversations').text(data.active_conversations || 0);
        $('#aiQueries').text(data.ai_queries_today || 0);

        // Update percentage changes using new IDs
        $('#smsSentTrend').text(formatTrend(data.total_sms_sent_trend) + ' from yesterday');
        $('#smsReceivedTrend').text(formatTrend(data.total_sms_received_trend) + ' from yesterday');
        $('#activeConversationsTrend').text(formatTrend(data.active_conversations_trend) + ' from yesterday');
        $('#aiQueriesTrend').text(formatTrend(data.ai_queries_today_trend) + ' from yesterday');
    }

    function formatTrend(trend) {
        if (trend === undefined || trend === null) return '';
        const sign = trend > 0 ? '+' : (trend < 0 ? '' : '');
        return sign + trend.toFixed(1) + '%';
    }

    function updateActivityList(activities) {
        const activityList = $('#activityList');
        activityList.empty();

        if (activities.length === 0) {
            activityList.append('<li class="activity-item"><div class="activity-details">No recent activity</div></li>');
            return;
        }

        activities.forEach(function(activity) {
            const timestamp = new Date(activity.timestamp).toLocaleString();
            const icon = getActivityIcon(activity.action);
            
            const activityHtml = `
                <li class="activity-item">
                    <div class="activity-icon">${icon}</div>
                    <div class="activity-details">
                        <div class="activity-user">${activity.username}</div>
                        <div class="activity-action">${activity.action}</div>
                    </div>
                    <div class="activity-time">${timestamp}</div>
                </li>
            `;
            
            activityList.append(activityHtml);
        });
    }

    function updateSystemHealth(data) {
        // Update system status
        const statusIndicator = $('#systemStatus');
        const statusText = $('#systemStatusText');
        
        if (data.status === 'healthy') {
            statusIndicator.removeClass('warning error').addClass('healthy');
            statusText.text('System Healthy');
        } else if (data.status === 'warning') {
            statusIndicator.removeClass('healthy error').addClass('warning');
            statusText.text('System Warning');
        } else {
            statusIndicator.removeClass('healthy warning').addClass('error');
            statusText.text('System Error');
        }

        // Update system info
        $('#uptime').text(formatUptime(data.uptime_seconds || 0));
        $('#memoryUsage').text((data.memory_usage_mb || 0).toFixed(1) + ' MB');
        $('#cpuUsage').text((data.cpu_usage_percent || 0).toFixed(1) + '%');
        $('#lastUpdated').text(new Date().toLocaleTimeString());
    }

    function getActivityIcon(action) {
        const icons = {
            'login': '🔐',
            'logout': '🚪',
            'viewed_stats': '📊',
            'viewed_health': '🏥',
            'viewed_activity': '📋',
            'default': '📝'
        };
        return icons[action] || icons.default;
    }

    function formatUptime(seconds) {
        const hours = Math.floor(seconds / 3600);
        const minutes = Math.floor((seconds % 3600) / 60);
        return `${hours}h ${minutes}m`;
    }

    function handleLogout() {
        $.ajax({
            url: '/admin/auth/logout',
            method: 'POST',
            headers: {
                'Authorization': 'Bearer ' + token
            },
            success: function(response) {
                localStorage.removeItem('admin_token');
                localStorage.removeItem('admin_user');
                window.location.href = '/admin/';
            },
            error: function() {
                // Even if logout fails, clear local storage and redirect
                localStorage.removeItem('admin_token');
                localStorage.removeItem('admin_user');
                window.location.href = '/admin/';
            }
        });
    }

    // Handle page visibility change to refresh data when tab becomes visible
    document.addEventListener('visibilitychange', function() {
        if (!document.hidden) {
            loadDashboardData();
        }
    });

    function loadSMSHistory(page = 1, filters = {}) {
        const params = {
            skip: (page - 1) * 20,
            limit: 20,
            ...filters
        };

        $.ajax({
            url: '/admin/api/sms-messages',
            method: 'GET',
            headers: {
                'Authorization': 'Bearer ' + token
            },
            data: params,
            success: function(response) {
                if (response.success) {
                    updateSMSTable(response.data);
                    updatePagination(response.total, response.skip, response.limit);
                    currentPage = page;
                    totalPages = Math.ceil(response.total / response.limit);
                }
            },
            error: function(xhr) {
                if (xhr.status === 401) {
                    localStorage.removeItem('admin_token');
                    localStorage.removeItem('admin_user');
                    window.location.href = '/admin/';
                } else {
                    console.error('Failed to load SMS history:', xhr.responseText);
                }
            }
        });
    }

    function updateSMSTable(messages) {
        const tbody = $('#smsTableBody');
        tbody.empty();

        if (messages.length === 0) {
            tbody.append('<tr><td colspan="8" style="text-align: center; padding: 20px;">No SMS messages found</td></tr>');
            return;
        }

        messages.forEach(function(message) {
            const timestamp = new Date(message.created_at).toLocaleString();
            const cost = message.cost ? '$' + message.cost.toFixed(4) : '-';
            
            const row = `
                <tr>
                    <td class="phone-number">${message.phone_number}</td>
                    <td class="message-content" title="${message.message_content}">${message.message_content}</td>
                    <td><span class="direction ${message.direction}">${message.direction}</span></td>
                    <td><span class="status ${message.status}">${message.status}</span></td>
                    <td>${message.provider}</td>
                    <td class="cost">${cost}</td>
                    <td>${timestamp}</td>
                    <td class="actions">
                        <button class="action-btn view-btn" onclick="viewMessageDetails('${message.provider_message_id}')">View</button>
                    </td>
                </tr>
            `;
            tbody.append(row);
        });
    }

    function updatePagination(total, skip, limit) {
        const currentPage = Math.floor(skip / limit) + 1;
        const totalPages = Math.ceil(total / limit);
        
        $('#pageInfo').text(`Page ${currentPage} of ${totalPages} (${total} total messages)`);
        $('#prevPage').prop('disabled', currentPage <= 1);
        $('#nextPage').prop('disabled', currentPage >= totalPages);
    }

    function searchSMS() {
        const filters = {};
        
        const phoneNumber = $('#phoneFilter').val().trim();
        if (phoneNumber) filters.phone_number = phoneNumber;
        
        const status = $('#statusFilter').val();
        if (status) filters.status = status;
        
        const direction = $('#directionFilter').val();
        if (direction) filters.direction = direction;
        
        const startDate = $('#startDate').val();
        if (startDate) filters.start_date = startDate;
        
        const endDate = $('#endDate').val();
        if (endDate) filters.end_date = endDate;
        
        currentFilters = filters;
        loadSMSHistory(1, filters);
    }

    function clearSMSFilters() {
        $('#phoneFilter').val('');
        $('#statusFilter').val('');
        $('#directionFilter').val('');
        $('#startDate').val('');
        $('#endDate').val('');
        currentFilters = {};
        loadSMSHistory(1, {});
    }

    function changePage(delta) {
        const newPage = currentPage + delta;
        if (newPage >= 1 && newPage <= totalPages) {
            loadSMSHistory(newPage, currentFilters);
        }
    }

    function exportSMS() {
        const params = new URLSearchParams({
            ...currentFilters,
            limit: 1000 // Export more records
        });
        
        const url = `/admin/api/sms-messages?${params}`;
        
        // Create a temporary link to download the data
        const link = document.createElement('a');
        link.href = url;
        link.download = `sms_history_${new Date().toISOString().split('T')[0]}.json`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }

    // Global function for viewing message details
    window.viewMessageDetails = function(providerMessageId) {
        $.ajax({
            url: `/admin/api/sms-messages/${providerMessageId}`,
            method: 'GET',
            headers: {
                'Authorization': 'Bearer ' + token
            },
            success: function(response) {
                if (response.success) {
                    showMessageModal(response.data);
                } else {
                    alert('Failed to load message details: ' + response.error);
                }
            },
            error: function(xhr) {
                if (xhr.status === 401) {
                    localStorage.removeItem('admin_token');
                    localStorage.removeItem('admin_user');
                    window.location.href = '/admin/';
                } else {
                    alert('Failed to load message details');
                }
            }
        });
    };

    function showMessageModal(message) {
        const modal = `
            <div id="messageModal" class="modal">
                <div class="modal-content">
                    <div class="modal-header">
                        <h3 class="modal-title">SMS Message Details</h3>
                        <span class="close" onclick="closeMessageModal()">&times;</span>
                    </div>
                    <div class="modal-body">
                        <div class="detail-row">
                            <div class="detail-label">Phone Number:</div>
                            <div class="detail-value">${message.phone_number}</div>
                        </div>
                        <div class="detail-row">
                            <div class="detail-label">Direction:</div>
                            <div class="detail-value">${message.direction}</div>
                        </div>
                        <div class="detail-row">
                            <div class="detail-label">Status:</div>
                            <div class="detail-value">${message.status}</div>
                        </div>
                        <div class="detail-row">
                            <div class="detail-label">Provider:</div>
                            <div class="detail-value">${message.provider}</div>
                        </div>
                        <div class="detail-row">
                            <div class="detail-label">Provider ID:</div>
                            <div class="detail-value">${message.provider_message_id || 'N/A'}</div>
                        </div>
                        <div class="detail-row">
                            <div class="detail-label">Cost:</div>
                            <div class="detail-value">${message.cost ? '$' + message.cost.toFixed(4) : 'N/A'}</div>
                        </div>
                        <div class="detail-row">
                            <div class="detail-label">Sent At:</div>
                            <div class="detail-value">${message.sent_at ? new Date(message.sent_at).toLocaleString() : 'N/A'}</div>
                        </div>
                        <div class="detail-row">
                            <div class="detail-label">Delivered At:</div>
                            <div class="detail-value">${message.delivered_at ? new Date(message.delivered_at).toLocaleString() : 'N/A'}</div>
                        </div>
                        <div class="detail-row">
                            <div class="detail-label">Created At:</div>
                            <div class="detail-value">${new Date(message.created_at).toLocaleString()}</div>
                        </div>
                        <div class="detail-row">
                            <div class="detail-label">Message:</div>
                            <div class="detail-value message">${message.message_content}</div>
                        </div>
                    </div>
                </div>
            </div>
        `;
        
        // Remove existing modal if any
        $('#messageModal').remove();
        
        // Add new modal
        $('body').append(modal);
        $('#messageModal').show();
    }

    // Global function for closing message modal
    window.closeMessageModal = function() {
        $('#messageModal').remove();
    };

    // Close modal when clicking outside
    $(document).on('click', function(event) {
        if ($(event.target).hasClass('modal')) {
            $(event.target).remove();
        }
    });
}); 