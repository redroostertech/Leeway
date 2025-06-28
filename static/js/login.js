$(document).ready(function() {
    // Check if already logged in
    const token = localStorage.getItem('admin_token');
    if (token) {
        window.location.href = '/admin/dashboard';
        return;
    }

    $('#loginForm').on('submit', function(e) {
        e.preventDefault();
        
        const username = $('#username').val().trim();
        const password = $('#password').val();

        if (!username || !password) {
            showError('Please enter both username and password');
            return;
        }

        // Show loading state
        $('#loading').show();
        $('#loginText').text('Signing In...');
        $('#loginBtn').prop('disabled', true);
        hideMessages();

        // Make login request
        $.ajax({
            url: '/admin/auth/login',
            method: 'POST',
            contentType: 'application/x-www-form-urlencoded',
            data: {
                username: username,
                password: password
            },
            success: function(response) {
                if (response.access_token) {
                    // Store token
                    localStorage.setItem('admin_token', response.access_token);
                    localStorage.setItem('admin_user', JSON.stringify(response.user));
                    
                    showSuccess('Login successful! Redirecting...');
                    
                    // Redirect to dashboard
                    setTimeout(function() {
                        window.location.href = '/admin/dashboard';
                    }, 1000);
                } else {
                    showError('Login failed - invalid response');
                }
            },
            error: function(xhr) {
                let errorMessage = 'Login failed. Please try again.';
                
                if (xhr.responseJSON && xhr.responseJSON.detail) {
                    errorMessage = xhr.responseJSON.detail;
                }
                
                showError(errorMessage);
            },
            complete: function() {
                // Reset loading state
                $('#loading').hide();
                $('#loginText').text('Sign In');
                $('#loginBtn').prop('disabled', false);
            }
        });
    });

    function showError(message) {
        $('#errorMessage').text(message).show();
        $('#successMessage').hide();
    }

    function showSuccess(message) {
        $('#successMessage').text(message).show();
        $('#errorMessage').hide();
    }

    function hideMessages() {
        $('#errorMessage').hide();
        $('#successMessage').hide();
    }

    // Handle Enter key
    $('input').on('keypress', function(e) {
        if (e.which === 13) {
            $('#loginForm').submit();
        }
    });
}); 