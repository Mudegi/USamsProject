class Tutorial {
    constructor() {
        this.currentStep = null;
        this.overlay = null;
        this.tooltip = null;
        this.initialized = false;
    }

    initialize() {
        if (this.initialized) return;
        
        // Create overlay
        this.overlay = document.createElement('div');
        this.overlay.className = 'tutorial-overlay';
        document.body.appendChild(this.overlay);

        // Create tooltip
        this.tooltip = document.createElement('div');
        this.tooltip.className = 'tutorial-tooltip';
        document.body.appendChild(this.tooltip);

        // Add styles
        const style = document.createElement('style');
        style.textContent = `
            .tutorial-overlay {
                position: fixed;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                background: rgba(0, 0, 0, 0.5);
                z-index: 9998;
                display: none;
            }
            .tutorial-highlight {
                position: relative;
                z-index: 9999;
                box-shadow: 0 0 0 4px #4299e1;
                border-radius: 4px;
            }
            .tutorial-tooltip {
                position: absolute;
                background: white;
                padding: 20px;
                border-radius: 8px;
                box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
                z-index: 10000;
                max-width: 300px;
                display: none;
            }
            .tutorial-tooltip h3 {
                margin: 0 0 10px 0;
                color: #2d3748;
            }
            .tutorial-tooltip p {
                margin: 0 0 15px 0;
                color: #4a5568;
                line-height: 1.5;
            }
            .tutorial-actions {
                display: flex;
                justify-content: space-between;
                align-items: center;
            }
            .tutorial-btn {
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: 500;
                cursor: pointer;
                border: none;
                transition: background-color 0.3s;
            }
            .tutorial-btn-next {
                background: #4299e1;
                color: white;
            }
            .tutorial-btn-next:hover {
                background: #3182ce;
            }
            .tutorial-btn-skip {
                background: none;
                color: #718096;
            }
            .tutorial-btn-skip:hover {
                color: #4a5568;
            }
        `;
        document.head.appendChild(style);

        this.initialized = true;
    }

    async checkForStep() {
        try {
            const response = await fetch(`/tutorial/step/?current_url=${window.location.pathname}`);
            const data = await response.json();

            if (data.completed || data.no_step) {
                this.hide();
                return;
            }

            if (data.step) {
                this.showStep(data.step);
            }
        } catch (error) {
            console.error('Error checking for tutorial step:', error);
        }
    }

    showStep(step) {
        this.initialize();
        this.currentStep = step;

        // Find target element
        const target = document.querySelector(step.target_element);
        if (!target) return;

        // Show overlay
        this.overlay.style.display = 'block';

        // Highlight target
        target.classList.add('tutorial-highlight');

        // Position and show tooltip
        this.tooltip.innerHTML = `
            <h3>${step.title}</h3>
            <p>${step.description}</p>
            <div class="tutorial-actions">
                <button class="tutorial-btn tutorial-btn-skip" onclick="tutorial.skip()">
                    Skip Tutorial
                </button>
                <button class="tutorial-btn tutorial-btn-next" onclick="tutorial.completeStep()">
                    Next
                </button>
            </div>
        `;

        const targetRect = target.getBoundingClientRect();
        const tooltipRect = this.tooltip.getBoundingClientRect();

        let top, left;
        switch (step.position) {
            case 'top':
                top = targetRect.top - tooltipRect.height - 10;
                left = targetRect.left + (targetRect.width - tooltipRect.width) / 2;
                break;
            case 'bottom':
                top = targetRect.bottom + 10;
                left = targetRect.left + (targetRect.width - tooltipRect.width) / 2;
                break;
            case 'left':
                top = targetRect.top + (targetRect.height - tooltipRect.height) / 2;
                left = targetRect.left - tooltipRect.width - 10;
                break;
            case 'right':
                top = targetRect.top + (targetRect.height - tooltipRect.height) / 2;
                left = targetRect.right + 10;
                break;
        }

        // Ensure tooltip stays within viewport
        const viewport = {
            width: window.innerWidth,
            height: window.innerHeight
        };

        if (left < 10) left = 10;
        if (left + tooltipRect.width > viewport.width - 10) {
            left = viewport.width - tooltipRect.width - 10;
        }
        if (top < 10) top = 10;
        if (top + tooltipRect.height > viewport.height - 10) {
            top = viewport.height - tooltipRect.height - 10;
        }

        this.tooltip.style.top = `${top}px`;
        this.tooltip.style.left = `${left}px`;
        this.tooltip.style.display = 'block';
    }

    async completeStep() {
        if (!this.currentStep) return;

        try {
            const response = await fetch(`/tutorial/step/${this.currentStep.id}/complete/`, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': this.getCsrfToken()
                }
            });
            const data = await response.json();

            this.hide();

            if (data.next_step) {
                if (data.next_step.url !== window.location.pathname) {
                    window.location.href = data.next_step.url;
                } else {
                    this.checkForStep();
                }
            }
        } catch (error) {
            console.error('Error completing tutorial step:', error);
        }
    }

    async skip() {
        try {
            await fetch('/tutorial/skip/', {
                method: 'POST',
                headers: {
                    'X-CSRFToken': this.getCsrfToken()
                }
            });
            this.hide();
        } catch (error) {
            console.error('Error skipping tutorial:', error);
        }
    }

    async restart() {
        try {
            const response = await fetch('/tutorial/restart/', {
                method: 'POST',
                headers: {
                    'X-CSRFToken': this.getCsrfToken()
                }
            });
            const data = await response.json();

            if (data.first_step) {
                window.location.href = data.first_step.url;
            }
        } catch (error) {
            console.error('Error restarting tutorial:', error);
        }
    }

    hide() {
        if (!this.initialized) return;

        this.overlay.style.display = 'none';
        this.tooltip.style.display = 'none';

        const highlighted = document.querySelector('.tutorial-highlight');
        if (highlighted) {
            highlighted.classList.remove('tutorial-highlight');
        }

        this.currentStep = null;
    }

    getCsrfToken() {
        return document.querySelector('[name=csrfmiddlewaretoken]').value;
    }
}

// Initialize tutorial
const tutorial = new Tutorial();

// Check for tutorial steps when page loads
document.addEventListener('DOMContentLoaded', () => {
    tutorial.checkForStep();
});
