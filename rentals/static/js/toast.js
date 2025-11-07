/**
 * Toast Notification System
 * Provides user-friendly toast notifications for success, error, warning, and info messages
 */

class Toast {
    constructor() {
        this.container = null;
        this.init();
    }

    init() {
        // Create toast container if it doesn't exist
        if (!document.getElementById('toast-container')) {
            this.container = document.createElement('div');
            this.container.id = 'toast-container';
            this.container.className = 'toast-container';
            // Ensure body exists before appending
            if (document.body) {
                document.body.appendChild(this.container);
            } else {
                // Wait for DOM to be ready
                const self = this;
                if (document.readyState === 'loading') {
                    document.addEventListener('DOMContentLoaded', function() {
                        if (!document.getElementById('toast-container')) {
                            document.body.appendChild(self.container);
                        }
                    });
                } else {
                    // DOM already loaded, but body might not be ready
                    setTimeout(function() {
                        if (document.body && !document.getElementById('toast-container')) {
                            document.body.appendChild(self.container);
                        }
                    }, 0);
                }
            }
        } else {
            this.container = document.getElementById('toast-container');
        }
    }

    show(message, type = 'info', duration = 5000) {
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        toast.setAttribute('role', 'alert');
        toast.setAttribute('aria-live', 'polite');

        // Icon based on type
        const icons = {
            success: '<i class="fas fa-check-circle"></i>',
            error: '<i class="fas fa-exclamation-circle"></i>',
            warning: '<i class="fas fa-exclamation-triangle"></i>',
            info: '<i class="fas fa-info-circle"></i>'
        };

        toast.innerHTML = `
            <div class="toast-icon">${icons[type] || icons.info}</div>
            <div class="toast-message">${this.escapeHtml(message)}</div>
            <button class="toast-close" onclick="this.parentElement.remove()" aria-label="Close">
                <i class="fas fa-times"></i>
            </button>
        `;

        // Add to container
        this.container.appendChild(toast);

        // Trigger animation
        setTimeout(() => {
            toast.classList.add('show');
        }, 10);

        // Auto remove after duration
        if (duration > 0) {
            setTimeout(() => {
                this.remove(toast);
            }, duration);
        }

        return toast;
    }

    success(message, duration = 5000) {
        return this.show(message, 'success', duration);
    }

    error(message, duration = 7000) {
        return this.show(message, 'error', duration);
    }

    warning(message, duration = 6000) {
        return this.show(message, 'warning', duration);
    }

    info(message, duration = 5000) {
        return this.show(message, 'info', duration);
    }

    remove(toast) {
        if (toast && toast.parentNode) {
            toast.classList.remove('show');
            setTimeout(() => {
                if (toast.parentNode) {
                    toast.parentNode.removeChild(toast);
                }
            }, 300);
        }
    }

    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    clear() {
        const toasts = this.container.querySelectorAll('.toast');
        toasts.forEach(toast => this.remove(toast));
    }
}

// Initialize toast system when DOM is ready
let toast;
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function() {
        toast = new Toast();
        window.toast = toast;
    });
} else {
    toast = new Toast();
    window.toast = toast;
}

// Convert Django messages to toasts
document.addEventListener('DOMContentLoaded', function() {
    // Check for Django messages in template
    const messages = document.querySelectorAll('.messages .alert, .messages .message');
    messages.forEach(message => {
        let type = 'info';
        let text = message.textContent.trim();

        // Determine type from message classes
        if (message.classList.contains('success') || message.classList.contains('alert-success')) {
            type = 'success';
        } else if (message.classList.contains('error') || message.classList.contains('alert-danger') || message.classList.contains('alert-error')) {
            type = 'error';
        } else if (message.classList.contains('warning') || message.classList.contains('alert-warning')) {
            type = 'warning';
        }

        if (text) {
            toast.show(text, type);
            // Hide original message after showing toast
            message.style.display = 'none';
        }
    });
});

