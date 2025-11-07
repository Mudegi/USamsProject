/**
 * Loading State Management
 * Provides utilities for showing/hiding loading states
 */

class LoadingManager {
    constructor() {
        this.overlays = new Map();
    }

    showOverlay(id = 'default', message = 'Loading...') {
        let overlay = this.overlays.get(id);
        
        if (!overlay) {
            overlay = document.createElement('div');
            overlay.className = 'loading-overlay';
            overlay.id = `loading-overlay-${id}`;
            overlay.innerHTML = `
                <div class="loading-overlay-content">
                    <div class="loading-spinner loading-spinner-lg"></div>
                    <div style="margin-top: 15px; color: #666;">${this.escapeHtml(message)}</div>
                </div>
            `;
            document.body.appendChild(overlay);
            this.overlays.set(id, overlay);
        }

        // Trigger animation
        setTimeout(() => {
            overlay.classList.add('active');
        }, 10);
    }

    hideOverlay(id = 'default') {
        const overlay = this.overlays.get(id);
        if (overlay) {
            overlay.classList.remove('active');
            setTimeout(() => {
                if (overlay.parentNode) {
                    overlay.parentNode.removeChild(overlay);
                }
                this.overlays.delete(id);
            }, 300);
        }
    }

    setButtonLoading(button, loading = true) {
        if (!button) return;

        if (loading) {
            button.classList.add('btn-loading');
            button.disabled = true;
            
            // Store original text if not already stored
            if (!button.dataset.originalText) {
                const textContent = button.textContent.trim();
                button.dataset.originalText = textContent;
                
                // Wrap text in span for easier manipulation
                const span = document.createElement('span');
                span.className = 'btn-text';
                span.textContent = textContent;
                button.innerHTML = '';
                button.appendChild(span);
            }
        } else {
            button.classList.remove('btn-loading');
            button.disabled = false;
            
            // Restore original text
            if (button.dataset.originalText) {
                const btnText = button.querySelector('.btn-text');
                if (btnText) {
                    btnText.textContent = button.dataset.originalText;
                    btnText.style.opacity = '1';
                }
            }
        }
    }

    setFormLoading(form, loading = true) {
        if (!form) return;

        if (loading) {
            form.classList.add('form-loading');
        } else {
            form.classList.remove('form-loading');
        }
    }

    showProgress(container, progress, label = '') {
        let progressBar = container.querySelector('.progress-bar');
        let progressLabel = container.querySelector('.progress-bar-label');

        if (!progressBar) {
            const progressContainer = document.createElement('div');
            progressContainer.className = 'progress-bar-container';
            progressBar = document.createElement('div');
            progressBar.className = 'progress-bar';
            progressContainer.appendChild(progressBar);
            
            if (label) {
                progressLabel = document.createElement('div');
                progressLabel.className = 'progress-bar-label';
                progressContainer.appendChild(progressLabel);
            }
            
            container.appendChild(progressContainer);
        }

        progressBar.style.width = `${Math.min(100, Math.max(0, progress))}%`;
        
        if (progressLabel && label) {
            progressLabel.textContent = label;
        }
    }

    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
}

// Initialize loading manager
const loadingManager = new LoadingManager();

// Make it globally available
window.loadingManager = loadingManager;

// Auto-handle form submissions
document.addEventListener('DOMContentLoaded', function() {
    // Handle form submissions
    document.querySelectorAll('form').forEach(form => {
        form.addEventListener('submit', function(e) {
            const submitButton = form.querySelector('button[type="submit"], input[type="submit"]');
            if (submitButton && !form.dataset.noLoading) {
                loadingManager.setButtonLoading(submitButton, true);
                loadingManager.setFormLoading(form, true);
            }
        });
    });

    // Handle AJAX form submissions
    document.querySelectorAll('form[data-ajax]').forEach(form => {
        form.addEventListener('submit', function(e) {
            e.preventDefault();
            
            const submitButton = form.querySelector('button[type="submit"]');
            loadingManager.setButtonLoading(submitButton, true);
            loadingManager.setFormLoading(form, true);

            const formData = new FormData(form);
            const url = form.action || window.location.href;
            const method = form.method || 'POST';

            fetch(url, {
                method: method,
                body: formData,
                headers: {
                    'X-Requested-With': 'XMLHttpRequest',
                }
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    if (data.message) {
                        toast.success(data.message);
                    }
                    if (data.redirect) {
                        window.location.href = data.redirect;
                    } else {
                        location.reload();
                    }
                } else {
                    if (data.message) {
                        toast.error(data.message);
                    }
                    loadingManager.setButtonLoading(submitButton, false);
                    loadingManager.setFormLoading(form, false);
                }
            })
            .catch(error => {
                toast.error('An error occurred. Please try again.');
                loadingManager.setButtonLoading(submitButton, false);
                loadingManager.setFormLoading(form, false);
            });
        });
    });

    // Enhance HTMX with loading states
    if (typeof htmx !== 'undefined') {
        // Show loading on HTMX requests
        document.body.addEventListener('htmx:beforeRequest', function(event) {
            const target = event.target;
            
            // Show loading overlay for HTMX requests
            if (target.hasAttribute('hx-overlay')) {
                loadingManager.showOverlay('htmx', 'Loading...');
            }
            
            // Show button loading for buttons
            if (target.tagName === 'BUTTON' || target.closest('button')) {
                const button = target.tagName === 'BUTTON' ? target : target.closest('button');
                loadingManager.setButtonLoading(button, true);
            }
            
            // Show form loading
            if (target.tagName === 'FORM' || target.closest('form')) {
                const form = target.tagName === 'FORM' ? target : target.closest('form');
                loadingManager.setFormLoading(form, true);
            }
        });

        // Hide loading on HTMX completion
        document.body.addEventListener('htmx:afterRequest', function(event) {
            loadingManager.hideOverlay('htmx');
            
            const target = event.target;
            if (target.tagName === 'BUTTON' || target.closest('button')) {
                const button = target.tagName === 'BUTTON' ? target : target.closest('button');
                loadingManager.setButtonLoading(button, false);
            }
            
            if (target.tagName === 'FORM' || target.closest('form')) {
                const form = target.tagName === 'FORM' ? target : target.closest('form');
                loadingManager.setFormLoading(form, false);
            }
        });

        // Handle HTMX errors
        document.body.addEventListener('htmx:responseError', function(event) {
            loadingManager.hideOverlay('htmx');
            toast.error('An error occurred. Please try again.');
        });
    }
});

