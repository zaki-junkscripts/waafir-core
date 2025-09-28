/**
 * Invite User Modal JavaScript
 * 
 * Handles the functionality for the invite user modal including:
 * - Form validation
 * - AJAX submission to the existing /users/invite/ endpoint
 * - Loading states
 * - Error handling
 * - Success feedback
 */

class InviteUserModal {
    constructor() {
        this.modal = null;
        this.form = null;
        this.sendBtn = null;
        this.cancelBtn = null;
        this.errorAlert = null;
        this.isLoading = false;
        
        this.init();
    }

    init() {
        // Wait for DOM to be ready
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', () => this.setupModal());
        } else {
            this.setupModal();
        }
    }

    setupModal() {
        // Get modal elements
        this.modal = document.getElementById('inviteUserModal');
        this.form = document.getElementById('inviteUserForm');
        this.sendBtn = document.getElementById('sendInviteBtn');
        this.cancelBtn = document.querySelector('.invite-cancel-btn');
        this.errorAlert = document.getElementById('inviteError');

        if (!this.modal || !this.form || !this.sendBtn) {
            console.warn('Invite user modal elements not found');
            return;
        }

        // Ensure modal is hidden by default
        this.modal.classList.remove('show');
        this.modal.setAttribute('aria-hidden', 'true');
        this.modal.style.display = 'none';

        // Setup event listeners
        this.setupEventListeners();
    }

    setupEventListeners() {
        // Send invitation button click
        this.sendBtn.addEventListener('click', (e) => {
            e.preventDefault();
            this.handleSubmit();
        });

        // Form submission
        this.form.addEventListener('submit', (e) => {
            e.preventDefault();
            this.handleSubmit();
        });

        // Modal events
        this.modal.addEventListener('hidden.bs.modal', () => {
            this.resetForm();
        });

        // Close button events
        const closeButtons = this.modal.querySelectorAll('[data-bs-dismiss="modal"], .btn-close');
        closeButtons.forEach(button => {
            button.addEventListener('click', () => {
                this.closeModal();
            });
        });

        // Cancel button event
        if (this.cancelBtn) {
            this.cancelBtn.addEventListener('click', () => {
                this.closeModal();
            });
        }

        // Input validation on change
        const emailInput = this.form.querySelector('#email');
        const roleSelect = this.form.querySelector('#role');

        if (emailInput) {
            emailInput.addEventListener('input', () => {
                this.clearError();
                this.validateEmail(emailInput.value);
            });
        }

        if (roleSelect) {
            roleSelect.addEventListener('change', () => {
                this.clearError();
            });
        }
    }

    async handleSubmit() {
        if (this.isLoading) {
            return;
        }

        // Validate form
        if (!this.validateForm()) {
            return;
        }

        this.setLoadingState(true);

        try {
            const formData = new FormData(this.form);
            
            const response = await fetch('/users/invite/', {
                method: 'POST',
                body: formData,
                headers: {
                    'X-CSRFToken': this.getCSRFToken()
                }
            });

            const data = await response.json();

            if (data.error) {
                this.showError(data.error);
                return;
            }

            // Success
            this.showSuccess('Invitation sent successfully!');
            this.closeModal();
            
            // Trigger page reload to show updated invitation list
            // This matches the existing behavior in user_list.html
            setTimeout(() => {
                window.location.reload();
            }, 1000);

        } catch (error) {
            console.error('Error sending invitation:', error);
            this.showError('Failed to send invitation. Please try again.');
        } finally {
            this.setLoadingState(false);
        }
    }

    validateForm() {
        const emailInput = this.form.querySelector('#email');
        const roleSelect = this.form.querySelector('#role');

        let isValid = true;

        // Validate email
        if (!emailInput.value.trim()) {
            this.showError('Email is required');
            isValid = false;
        } else if (!this.validateEmail(emailInput.value)) {
            this.showError('Please enter a valid email address');
            isValid = false;
        }

        // Validate role
        if (!roleSelect.value) {
            this.showError('Please select a role');
            isValid = false;
        }

        return isValid;
    }

    validateEmail(email) {
        const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
        return emailRegex.test(email);
    }

    setLoadingState(loading) {
        this.isLoading = loading;
        
        const btnText = this.sendBtn.querySelector('.btn-text');
        const btnLoading = this.sendBtn.querySelector('.btn-loading');

        if (loading) {
            this.sendBtn.disabled = true;
            btnText.classList.add('d-none');
            btnLoading.classList.remove('d-none');
        } else {
            this.sendBtn.disabled = false;
            btnText.classList.remove('d-none');
            btnLoading.classList.add('d-none');
        }
    }

    showError(message) {
        if (this.errorAlert) {
            this.errorAlert.textContent = message;
            this.errorAlert.classList.remove('d-none');
        } else {
            // Fallback: show toast notification
            this.showToast(message, 'danger');
        }
    }

    clearError() {
        if (this.errorAlert) {
            this.errorAlert.classList.add('d-none');
        }
    }

    showSuccess(message) {
        // Show toast notification
        this.showToast(message, 'success');
    }

    showToast(message, type = 'success') {
        // Use existing toast functionality if available
        if (typeof showToast === 'function') {
            showToast(message, type);
            return;
        }

        // Fallback toast implementation
        const toastContainer = document.getElementById('toastContainer') || this.createToastContainer();
        const toastId = 'toast-' + Date.now();
        
        const toastHtml = `
            <div id="${toastId}" class="toast align-items-center border-0 text-white bg-${type}" role="alert" aria-live="assertive" aria-atomic="true">
                <div class="d-flex">
                    <div class="toast-body">
                        ${message}
                    </div>
                    <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
                </div>
            </div>
        `;
        
        toastContainer.insertAdjacentHTML('beforeend', toastHtml);
        const toastElement = document.getElementById(toastId);
        
        if (typeof bootstrap !== 'undefined' && bootstrap.Toast) {
            const toast = new bootstrap.Toast(toastElement, { delay: 5000 });
            toast.show();
            
            // Remove toast element after it's hidden
            toastElement.addEventListener('hidden.bs.toast', function() {
                toastElement.remove();
            });
        }
    }

    createToastContainer() {
        const container = document.createElement('div');
        container.id = 'toastContainer';
        container.className = 'position-fixed top-0 end-0 p-3';
        container.style.zIndex = '1050';
        document.body.appendChild(container);
        return container;
    }

    closeModal() {
        this.close();
    }

    resetForm() {
        if (this.form) {
            this.form.reset();
        }
        this.clearError();
        this.setLoadingState(false);
    }

    getCSRFToken() {
        // Try multiple methods to get CSRF token
        const csrfInput = document.querySelector('[name=csrfmiddlewaretoken]');
        if (csrfInput) {
            return csrfInput.value;
        }

        const csrfMeta = document.querySelector('meta[name="csrf-token"]');
        if (csrfMeta) {
            return csrfMeta.getAttribute('content');
        }

        // Fallback to cookie method
        return this.getCookie('csrftoken');
    }

    getCookie(name) {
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

    // Public method to open the modal
    open() {
        if (this.modal && typeof bootstrap !== 'undefined' && bootstrap.Modal) {
            const modalInstance = new bootstrap.Modal(this.modal);
            modalInstance.show();
        } else if (this.modal) {
            // Fallback if Bootstrap is not available
            this.modal.classList.add('show');
            this.modal.setAttribute('aria-hidden', 'false');
            this.modal.style.display = 'block';
            
            // Add backdrop
            const backdrop = document.createElement('div');
            backdrop.className = 'modal-backdrop fade show';
            backdrop.id = 'modal-backdrop';
            document.body.appendChild(backdrop);
            
            // Prevent body scroll
            document.body.classList.add('modal-open');
        }
    }

    // Method to close the modal
    close() {
        if (this.modal && typeof bootstrap !== 'undefined' && bootstrap.Modal) {
            const modalInstance = bootstrap.Modal.getInstance(this.modal);
            if (modalInstance) {
                modalInstance.hide();
            }
        } else if (this.modal) {
            // Fallback if Bootstrap is not available
            this.modal.classList.remove('show');
            this.modal.setAttribute('aria-hidden', 'true');
            this.modal.style.display = 'none';
            
            // Remove backdrop
            const backdrop = document.getElementById('modal-backdrop');
            if (backdrop) {
                backdrop.remove();
            }
            
            // Restore body scroll
            document.body.classList.remove('modal-open');
        }
    }
}

// Initialize the modal when the script loads
const inviteUserModal = new InviteUserModal();

// Make it globally available for manual triggering
window.InviteUserModal = inviteUserModal;
