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

    // Initialize dashboard
    loadDashboardData();
    
    // Set up auto-refresh every 30 seconds
    setInterval(loadDashboardData, 30000);

    // Event handlers
    $('#logoutBtn').on('click', handleLogout);
    $('#refreshActivity').on('click', loadActivityLogs);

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
}); 