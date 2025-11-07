/**
 * Session Timeout Warning and Auto-Logout
 * 
 * Warns users before session expires and automatically logs them out
 * after 10 minutes of inactivity.
 */

(function() {
    'use strict';
    
    // Configuration - matches Django settings
    const SESSION_TIMEOUT = 600000; // 10 minutes in milliseconds (600 seconds * 1000)
    const WARNING_TIME = 60000; // Show warning 1 minute before timeout (60 seconds * 1000)
    
    let sessionTimer;
    let warningTimer;
    let lastActivity = Date.now();
    let warningShown = false;
    
    // Activity events that reset the timer
    const activityEvents = [
        'mousedown',
        'mousemove',
        'keypress',
        'scroll',
        'touchstart',
        'click',
        'keydown'
    ];
    
    /**
     * Reset session timer on user activity
     */
    function resetSessionTimer() {
        lastActivity = Date.now();
        warningShown = false;
        
        // Clear existing timers
        if (sessionTimer) clearTimeout(sessionTimer);
        if (warningTimer) clearTimeout(warningTimer);
        
        // Hide warning if shown
        hideWarning();
        
        // Set new timers
        setWarningTimer();
        setSessionTimer();
    }
    
    /**
     * Show warning before session expires
     */
    function setWarningTimer() {
        warningTimer = setTimeout(function() {
            showWarning();
        }, SESSION_TIMEOUT - WARNING_TIME);
    }
    
    /**
     * Set timer for automatic logout
     */
    function setSessionTimer() {
        sessionTimer = setTimeout(function() {
            logoutUser();
        }, SESSION_TIMEOUT);
    }
    
    /**
     * Show warning message
     */
    function showWarning() {
        if (warningShown) return;
        warningShown = true;
        
        // Create warning overlay
        const warningOverlay = document.createElement('div');
        warningOverlay.id = 'session-warning-overlay';
        warningOverlay.style.cssText = `
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: rgba(0, 0, 0, 0.7);
            z-index: 10000;
            display: flex;
            align-items: center;
            justify-content: center;
        `;
        
        const warningBox = document.createElement('div');
        warningBox.style.cssText = `
            background: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.3);
            max-width: 400px;
            text-align: center;
        `;
        
        warningBox.innerHTML = `
            <h2 style="color: #d9534f; margin-top: 0;">Session Expiring Soon</h2>
            <p style="font-size: 16px; margin: 20px 0;">
                Your session will expire in 1 minute due to inactivity.<br>
                Click "Stay Logged In" to continue.
            </p>
            <div style="margin-top: 20px;">
                <button id="session-stay-logged-in" style="
                    background-color: #4CAF50;
                    color: white;
                    border: none;
                    padding: 12px 24px;
                    border-radius: 4px;
                    cursor: pointer;
                    font-size: 16px;
                    margin-right: 10px;
                ">Stay Logged In</button>
                <button id="session-logout-now" style="
                    background-color: #6c757d;
                    color: white;
                    border: none;
                    padding: 12px 24px;
                    border-radius: 4px;
                    cursor: pointer;
                    font-size: 16px;
                ">Logout Now</button>
            </div>
        `;
        
        warningOverlay.appendChild(warningBox);
        document.body.appendChild(warningOverlay);
        
        // Handle "Stay Logged In" button
        document.getElementById('session-stay-logged-in').addEventListener('click', function() {
            // Extend session by making a request to the server
            extendSession();
            hideWarning();
            resetSessionTimer();
        });
        
        // Handle "Logout Now" button
        document.getElementById('session-logout-now').addEventListener('click', function() {
            logoutUser();
        });
    }
    
    /**
     * Hide warning message
     */
    function hideWarning() {
        const overlay = document.getElementById('session-warning-overlay');
        if (overlay) {
            overlay.remove();
        }
    }
    
    /**
     * Extend session by making a request to server
     */
    function extendSession() {
        // Make a lightweight request to reset session expiry
        fetch('/extend-session/', {
            method: 'POST',
            headers: {
                'X-CSRFToken': getCsrfToken(),
                'Content-Type': 'application/json',
            },
            credentials: 'same-origin'
        }).catch(function(error) {
            console.error('Failed to extend session:', error);
        });
    }
    
    /**
     * Get CSRF token from cookies
     */
    function getCsrfToken() {
        const name = 'csrftoken';
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }
    
    /**
     * Logout user and redirect to login page
     */
    function logoutUser() {
        // Clear timers
        if (sessionTimer) clearTimeout(sessionTimer);
        if (warningTimer) clearTimeout(warningTimer);
        
        // Hide warning if shown
        hideWarning();
        
        // Show logout message
        const message = document.createElement('div');
        message.style.cssText = `
            position: fixed;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            background: white;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.3);
            z-index: 10001;
        `;
        message.innerHTML = '<p style="margin: 0;">Session expired. Redirecting to login...</p>';
        document.body.appendChild(message);
        
        // Redirect to logout
        setTimeout(function() {
            window.location.href = '/accounts/logout/?timeout=1';
        }, 1500);
    }
    
    /**
     * Check if user is inactive
     */
    function checkInactivity() {
        const timeSinceLastActivity = Date.now() - lastActivity;
        if (timeSinceLastActivity >= SESSION_TIMEOUT) {
            logoutUser();
        }
    }
    
    /**
     * Initialize session timeout monitoring
     */
    function init() {
        // Only run if user is authenticated (check for logout link or user data)
        if (!document.querySelector('a[href*="logout"]') && !document.body.dataset.userAuthenticated) {
            return; // User not logged in
        }
        
        // Set initial timers
        setWarningTimer();
        setSessionTimer();
        
        // Monitor user activity
        activityEvents.forEach(function(event) {
            document.addEventListener(event, resetSessionTimer, true);
        });
        
        // Check inactivity periodically
        setInterval(checkInactivity, 30000); // Check every 30 seconds
        
        // Handle page visibility (tab switching)
        document.addEventListener('visibilitychange', function() {
            if (document.hidden) {
                // Tab hidden - pause timers
                if (sessionTimer) clearTimeout(sessionTimer);
                if (warningTimer) clearTimeout(warningTimer);
            } else {
                // Tab visible - resume timers
                resetSessionTimer();
            }
        });
    }
    
    // Initialize when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();

