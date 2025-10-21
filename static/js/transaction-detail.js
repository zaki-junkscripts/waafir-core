// Transaction Detail Page JavaScript
// Moved from inline to external file for better performance

document.addEventListener('DOMContentLoaded', function() {
    // Initialize Permission Manager
    window.permissionManager = new PermissionManager(getTransactionId());
    
    // Initialize tooltips
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    const tooltipList = tooltipTriggerList.map(function(tooltipTriggerEl) {
        return new bootstrap.Tooltip(tooltipTriggerEl);
    });

    let searchTimeout;
    const investorSearch = document.getElementById('investorSearch');
    const investorResults = document.getElementById('investorResults');
    const selectedInvestors = document.getElementById('selectedInvestors');
    const grantAccessButton = document.getElementById('grantAccessButton');
    const selectedInvestorIds = new Set();

    // Handle investor search
    if (investorSearch) {
        investorSearch.addEventListener('input', function() {
            clearTimeout(searchTimeout);
            const query = this.value.trim();

            if (query.length < 2) {
                investorResults.classList.add('d-none');
                return;
            }

            searchTimeout = setTimeout(() => {
                const transactionId = getTransactionId();
                fetch(`/transactions/${transactionId}/search_investors/?q=${encodeURIComponent(query)}`)
                    .then(response => response.json())
                    .then(data => {
                        if (data.length > 0) {
                            investorResults.innerHTML = data.map(investor => `
                                <div class="investor-result p-2 border-bottom" 
                                     data-id="${investor.id}"
                                     data-name="${investor.owner_name}"
                                     data-company="${investor.company_name}"
                                     data-email="${investor.email}"
                                     style="cursor: pointer;">
                                    <strong>${investor.owner_name}</strong>
                                    <small class="d-block text-muted">${investor.company_name}</small>
                                    <small class="d-block text-muted">${investor.email}</small>
                                </div>
                            `).join('');
                            investorResults.classList.remove('d-none');
                        } else {
                            investorResults.innerHTML = '<div class="p-2 text-muted">No investors found</div>';
                            investorResults.classList.remove('d-none');
                        }
                    });
            }, 300);
        });
    }

    // Handle investor selection
    if (investorResults) {
        investorResults.addEventListener('click', function(e) {
            const result = e.target.closest('.investor-result');
            if (result) {
                const investorId = result.dataset.id;
                
                // Skip if already selected
                if (selectedInvestorIds.has(investorId)) {
                    investorSearch.value = '';
                    investorResults.classList.add('d-none');
                    return;
                }
                
                // Add to selected set
                selectedInvestorIds.add(investorId);
                
                // Create selected investor element
                const investorElement = document.createElement('div');
                investorElement.className = 'd-flex align-items-center p-2 border rounded mb-2';
                investorElement.dataset.id = investorId;
                investorElement.innerHTML = `
                    <div>
                        <strong>${result.dataset.name}</strong>
                        <div class="text-muted">
                            <small>${result.dataset.company}</small><br>
                            <small>${result.dataset.email}</small>
                        </div>
                    </div>
                    <button type="button" class="btn-close ms-auto remove-investor" data-id="${investorId}"></button>
                `;
                
                // Add to selected investors container
                selectedInvestors.appendChild(investorElement);
                
                // Clear search
                investorSearch.value = '';
                investorResults.classList.add('d-none');
                
                // Enable invite button if at least one investor is selected
                grantAccessButton.disabled = selectedInvestorIds.size === 0;
            }
        });
    }

    // Handle removing selected investor
    if (selectedInvestors) {
        selectedInvestors.addEventListener('click', function(e) {
            if (e.target.classList.contains('remove-investor') || e.target.classList.contains('btn-close')) {
                const investorElement = e.target.closest('div[data-id]');
                const investorId = investorElement.dataset.id;
                
                // Remove from selected set
                selectedInvestorIds.delete(investorId);
                
                // Remove element
                investorElement.remove();
                
                // Disable invite button if no investors selected
                grantAccessButton.disabled = selectedInvestorIds.size === 0;
            }
        });
    }

    // Handle invite form submission
    const inviteForm = document.getElementById('inviteInvestorForm');
    if (inviteForm) {
        inviteForm.addEventListener('submit', function(e) {
            e.preventDefault();
            
            const grantAccessButton = document.getElementById('grantAccessButton');
            const originalButtonText = grantAccessButton.innerHTML;
            grantAccessButton.disabled = true;
            grantAccessButton.innerHTML = `<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> Processing...`;
            
            const formData = {
                investor_ids: Array.from(selectedInvestorIds),
                can_view: document.getElementById('canView').checked,
                can_download: document.getElementById('canDownload').checked,
                can_edit: document.getElementById('canEdit').checked
            };

            const transactionId = getTransactionId();
            fetch(`/transactions/${transactionId}/invite_investors/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]').value
                },
                body: JSON.stringify(formData)
            })
            .then(response => response.json())
            .then(data => {
                if (data.message) {
                    showToast('success', data.message);
                    
                    if (data.invitations && data.invitations.length > 0) {
                        updateInvitationsList(data.invitations);
                    }
                    
                    window.dispatchEvent(new CustomEvent('invitationAdded', {
                        detail: { invitations: data.invitations }
                    }));
                    
                    const modal = bootstrap.Modal.getInstance(document.getElementById('inviteInvestorModal'));
                    if (grantAccessButton) {
                        grantAccessButton.disabled = true;
                        grantAccessButton.innerHTML = 'Grant Access';
                    }
                    modal.hide();
                    
                    selectedInvestors.innerHTML = '';
                    selectedInvestorIds.clear();
                    grantAccessButton.disabled = true;
                } else {
                    throw new Error(data.error || 'Failed to grant access');
                }
            })
            .catch(error => {
                showToast('error', error.message);
                
                if (error.message.includes('KYC verification')) {
                    setTimeout(() => {
                        window.location.href = window.KYC_UPDATE_URL || "/kyc/update/";
                    }, 2000);
                }
                
                grantAccessButton.disabled = false;
                grantAccessButton.innerHTML = originalButtonText;
            });
        });
    }

    // Initialize permission management
    initializePermissionManagement();
    
    // Initialize tab functionality
    initializeTabFunctionality();
    
    // Initialize investor management
    initializeInvestorManagement();
});

// Helper function to get transaction ID
function getTransactionId() {
    const element = document.querySelector('.app-pages-content');
    return element ? element.getAttribute('data-transaction-id') : null;
}

// Helper function to show toast notifications
function showToast(type, message) {
    const toastId = type === 'success' ? 'successToast' : 'errorToast';
    const messageId = type === 'success' ? 'successToastMessage' : 'errorToastMessage';
    
    const toastElement = document.getElementById(toastId);
    const messageElement = document.getElementById(messageId);
    
    if (toastElement && messageElement) {
        messageElement.textContent = message;
        const toast = new bootstrap.Toast(toastElement);
        toast.show();
    } else {
        // Fallback to notification
        showNotification(message, type);
    }
}

// Show Notification (fallback)
function showNotification(message, type = 'info') {
    const alertDiv = document.createElement('div');
    alertDiv.className = `alert alert-${type === 'error' ? 'danger' : type === 'success' ? 'success' : 'info'} alert-dismissible fade show position-fixed`;
    alertDiv.style.cssText = 'top: 20px; right: 20px; z-index: 9999; min-width: 300px;';
    alertDiv.innerHTML = `
        ${message}
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    `;

    document.body.appendChild(alertDiv);

    setTimeout(() => {
        if (alertDiv.parentNode) {
            alertDiv.remove();
        }
    }, 5000);
}

// Update invitations list
function updateInvitationsList(invitations) {
    // Implementation from original inline script
    const investorManagementSections = Array.from(document.querySelectorAll('.card-header .fw-semibold')).filter(
        el => el.textContent.trim() === 'Investor Management'
    );
    
    if (investorManagementSections.length === 0) return;
    
    const investorManagementCard = investorManagementSections[0].closest('.card');
    if (!investorManagementCard) return;
    
    const cardBody = investorManagementCard.querySelector('.card-body');
    const noInvestorsMessage = cardBody.querySelector('.text-center');
    
    // ... rest of the implementation
}

// Initialize permission management
function initializePermissionManagement() {
    let currentInvestorAccess = null;
    let currentDocuments = [];
    let selectedDocuments = new Set();
    let initialPermissions = {};
    let documentPermissionChanges = {};
    let originalDocumentPermissions = {};
    
    window.documentPermissionChanges = documentPermissionChanges;

    const managePermissionsModal = document.getElementById('managePermissionsModal');
    if (managePermissionsModal) {
        managePermissionsModal.addEventListener('show.bs.modal', function(event) {
            const button = event.relatedTarget;
            currentInvestorAccess = {
                accessId: button.getAttribute('data-access-id'),
                investorId: button.getAttribute('data-investor-id'),
                investorName: button.getAttribute('data-investor-name'),
                investorEmail: button.getAttribute('data-investor-email'),
                investorCompany: button.getAttribute('data-investor-company'),
                canDownload: button.getAttribute('data-can-download') === 'true',
                canEdit: button.getAttribute('data-can-edit') === 'true'
            };

            document.getElementById('permissionInvestorName').textContent = currentInvestorAccess.investorName;
            document.getElementById('permissionInvestorCompany').textContent = currentInvestorAccess.investorCompany;
            document.getElementById('permissionInvestorEmail').textContent = currentInvestorAccess.investorEmail;

            document.getElementById('transactionCanDownload').checked = currentInvestorAccess.canDownload;

            initialPermissions = {
                canDownload: currentInvestorAccess.canDownload,
            };

            documentPermissionChanges = {};
            window.documentPermissionChanges = documentPermissionChanges;
            originalDocumentPermissions = {};

            updateSaveButtonState();

            const transactionCanDownload = document.getElementById('transactionCanDownload');
            if (transactionCanDownload) {
                transactionCanDownload.removeEventListener('change', updateSaveButtonState);
                transactionCanDownload.addEventListener('change', updateSaveButtonState);
            }

            checkAndSetupCustomPermissionsTab();

            if (window.permissionManager) {
                window.permissionManager.setCurrentInvestorAccess(currentInvestorAccess);
            }
        });
    }
    
    function updateSaveButtonState() {
        const saveButton = document.getElementById('updateTransactionPermissions');
        if (!saveButton) return;

        const currentCanDownload = document.getElementById('transactionCanDownload')?.checked || false;
        
        const hasTransactionChanges = (currentCanDownload !== initialPermissions.canDownload);
        const hasDocumentChanges = Object.keys(documentPermissionChanges).length > 0;
        const hasChanges = hasTransactionChanges || hasDocumentChanges;

        if (hasChanges) {
            saveButton.disabled = false;
            saveButton.classList.remove('btn-secondary');
            saveButton.classList.add('btn-primary');
        } else {
            saveButton.disabled = true;
            saveButton.classList.remove('btn-primary');
            saveButton.classList.add('btn-secondary');
        }
    }
}

// Initialize tab functionality
function initializeTabFunctionality() {
    const progressBar = document.querySelector('.progress-bar-custom[data-width]');
    if (progressBar) {
        const width = progressBar.getAttribute('data-width');
        progressBar.style.width = width + '%';
    }

    const tabButtons = document.querySelectorAll('.tab-button');
    const tabPanes = document.querySelectorAll('.tab-pane');
    
    const transactionId = getTransactionId();
    const tabStorageKey = `activeTab_transaction_${transactionId}`;

    function switchToTab(targetTab) {
        tabButtons.forEach(btn => btn.classList.remove('active'));
        tabPanes.forEach(pane => pane.classList.remove('active'));
        
        const targetButton = document.querySelector(`.tab-button[data-tab="${targetTab}"]`);
        const targetPane = document.getElementById(targetTab);
        
        if (targetButton && targetPane) {
            targetButton.classList.add('active');
            targetPane.classList.add('active');
        }
    }

    const savedTab = localStorage.getItem(tabStorageKey);
    if (savedTab) {
        switchToTab(savedTab);
    }

    tabButtons.forEach(button => {
        button.addEventListener('click', function() {
            const targetTab = this.getAttribute('data-tab');
            switchToTab(targetTab);
            localStorage.setItem(tabStorageKey, targetTab);
        });
    });
}

// Initialize investor management
function initializeInvestorManagement() {
    if (typeof PaginationManager !== 'undefined') {
        window.investorPaginationManager = new PaginationManager({
            containerId: 'investorsPagination',
            loadFunction: 'loadInvestors',
            currentPage: 1,
            searchInputId: 'transactionSearchInput'
        });
    }
    
    const transactionSearchInput = document.getElementById('transactionSearchInput');
    
    if (transactionSearchInput) {
        let investorSearchTimeout;
        
        transactionSearchInput.addEventListener('input', function(e) {
            clearTimeout(investorSearchTimeout);
            investorSearchTimeout = setTimeout(function() {
                if (typeof loadInvestors === 'function') {
                    loadInvestors(1);
                }
            }, 500);
        });
        
        transactionSearchInput.addEventListener('keydown', function(event) {
            if (event.key === 'Enter' || event.keyCode === 13) {
                event.preventDefault();
                event.stopPropagation();
                clearTimeout(investorSearchTimeout);
                if (typeof loadInvestors === 'function') {
                    loadInvestors(1);
                }
            }
        });
    }

    const completeTransactionForm = document.querySelector('form[action*="transaction-complete"]');
    if (completeTransactionForm) {
        completeTransactionForm.addEventListener('submit', function(event) {
            const submitButton = document.getElementById('complete_transaction_button');
            if (submitButton) {
                submitButton.disabled = true;
                const buttonContent = submitButton.querySelector('.button-content');
                const loadingSpinner = submitButton.querySelector('.loading-spinner');
                
                if (buttonContent) buttonContent.classList.add('d-none');
                if (loadingSpinner) loadingSpinner.classList.remove('d-none');
            }
        });
    }
}

// Global investor management variables
let investorSearchTimeout;
let investorCurrentPage = 1;
let investorIsLoading = false;
let investorPaginationManager;

// AJAX-based investor loading function
function loadInvestors(page = 1) {
    if (investorIsLoading) return;
    
    investorIsLoading = true;
    investorCurrentPage = page;
    
    if (investorPaginationManager) {
        investorPaginationManager.toggleLoadingSpinner(true, 'investorsLoadingSpinner', 'investorsTableContainer');
    }

    const searchInput = document.getElementById('transactionSearchInput');
    const searchQuery = searchInput ? searchInput.value.trim() : '';
    
    const queryParams = investorPaginationManager ? 
        investorPaginationManager.buildQueryParams(page, {}) : 
        `page=${page}&search=${encodeURIComponent(searchQuery)}`;
    
    const transactionId = getTransactionId();
    const url = `/transactions/${transactionId}/investors/?${queryParams}`;

    fetch(url, {
        method: 'GET',
        headers: {
            'X-Requested-With': 'XMLHttpRequest',
            'Content-Type': 'application/json',
        },
        credentials: 'same-origin'
    })
    .then(response => {
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        return response.json();
    })
    .then(data => {
        renderInvestorsTable(data);
        if (investorPaginationManager) {
            investorPaginationManager.toggleLoadingSpinner(false, 'investorsLoadingSpinner', 'investorsTableContainer');
        }
        investorIsLoading = false;
    })
    .catch(error => {
        console.error('Error loading investors:', error);
        if (investorPaginationManager) {
            investorPaginationManager.toggleLoadingSpinner(false, 'investorsLoadingSpinner', 'investorsTableContainer');
        }
        investorIsLoading = false;
    });
}

// Render investors table
function renderInvestorsTable(data) {
    // Implementation from original script
    const tableContainer = document.getElementById('investorsTableContainer');
    if (!tableContainer) return;
    
    // ... rest of rendering logic
}

