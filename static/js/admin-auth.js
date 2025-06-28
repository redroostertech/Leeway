/**
 * Admin Authentication Utility
 * Handles token expiration and authentication across all admin pages
 */

class AdminAuth {
    constructor() {
        this.token = localStorage.getItem('admin_token');
        this.user = JSON.parse(localStorage.getItem('admin_user') || '{}');
        this.setupGlobalErrorHandling();
    }

    /**
     * Check if user is authenticated
     */
    isAuthenticated() {
        return !!this.token;
    }

    /**
     * Get authentication headers for API requests
     */
    getAuthHeaders() {
        return {
            'Authorization': `Bearer ${this.token}`,
            'Content-Type': 'application/json'
        };
    }

    /**
     * Handle authentication errors (401, 403)
     */
    handleAuthError(status) {
        if (status === 401 || status === 403) {
            console.log('Authentication error detected, redirecting to login...');
            this.logout();
            return true; // Indicates auth error was handled
        }
        return false; // Indicates auth error was not handled
    }

    /**
     * Logout user and redirect to login
     */
    logout() {
        localStorage.removeItem('admin_token');
        localStorage.removeItem('admin_user');
        window.location.href = '/admin/';
    }

    /**
     * Setup global error handling for all fetch requests
     */
    setupGlobalErrorHandling() {
        // Override fetch to automatically handle auth errors
        const originalFetch = window.fetch;
        window.fetch = async (...args) => {
            try {
                const response = await originalFetch(...args);
                
                // Check for auth errors
                if (response.status === 401 || response.status === 403) {
                    this.handleAuthError(response.status);
                    return response; // Return response so calling code can handle it if needed
                }
                
                return response;
            } catch (error) {
                // Network errors or other issues
                console.error('Fetch error:', error);
                throw error;
            }
        };

        // Override jQuery ajax to automatically handle auth errors
        if (window.$ && window.$.ajax) {
            const originalAjax = window.$.ajax;
            window.$.ajax = function(options) {
                const originalError = options.error;
                
                options.error = function(xhr, status, error) {
                    // Check for auth errors
                    if (xhr.status === 401 || xhr.status === 403) {
                        adminAuth.handleAuthError(xhr.status);
                        return; // Don't call original error handler
                    }
                    
                    // Call original error handler for other errors
                    if (originalError) {
                        originalError(xhr, status, error);
                    }
                };
                
                return originalAjax.call(this, options);
            };
        }
    }

    /**
     * Make authenticated API request with automatic error handling
     */
    async apiRequest(url, options = {}) {
        const defaultOptions = {
            headers: this.getAuthHeaders(),
            ...options
        };

        try {
            const response = await fetch(url, defaultOptions);
            
            // Handle auth errors
            if (this.handleAuthError(response.status)) {
                throw new Error('Authentication required');
            }
            
            return response;
        } catch (error) {
            console.error('API request error:', error);
            throw error;
        }
    }

    /**
     * Make authenticated API request and return JSON
     */
    async apiRequestJson(url, options = {}) {
        const response = await this.apiRequest(url, options);
        return await response.json();
    }

    /**
     * Check token validity by making a test request
     */
    async checkTokenValidity() {
        try {
            const response = await this.apiRequest('/admin/auth/me');
            return response.ok;
        } catch (error) {
            return false;
        }
    }

    /**
     * Initialize authentication check on page load
     */
    init() {
        // Check if we're on a protected page
        const currentPath = window.location.pathname;
        const protectedPaths = ['/admin/dashboard', '/admin/webhook-tester'];
        
        if (protectedPaths.some(path => currentPath.startsWith(path))) {
            if (!this.isAuthenticated()) {
                this.logout();
                return;
            }
            
            // Verify token is still valid
            this.checkTokenValidity().then(isValid => {
                if (!isValid) {
                    this.logout();
                }
            });
        }
    }

    /**
     * Update user info display
     */
    updateUserInfo() {
        const userNameElement = document.getElementById('userName');
        const userRoleElement = document.getElementById('userRole');
        const userAvatarElement = document.getElementById('userAvatar');
        
        if (userNameElement) {
            userNameElement.textContent = this.user.username || 'Admin';
        }
        
        if (userRoleElement) {
            let roleText = this.user.role || 'Administrator';
            if (this.user.email) {
                roleText += ' • ' + this.user.email;
            }
            userRoleElement.textContent = roleText;
        }
        
        if (userAvatarElement) {
            userAvatarElement.textContent = (this.user.username || 'A').charAt(0).toUpperCase();
        }
    }
}

// Create global instance
const adminAuth = new AdminAuth();

// Initialize on page load
document.addEventListener('DOMContentLoaded', function() {
    adminAuth.init();
    adminAuth.updateUserInfo();
});

// Export for use in other scripts
window.adminAuth = adminAuth; 