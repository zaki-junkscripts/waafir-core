/**
 * Permission Management JavaScript
 * Handles granular document permissions in transactions
 */

class PermissionManager {
    constructor(transactionId) {
        this.transactionId = transactionId;
        this.currentInvestorAccess = null;
        this.currentDocuments = []; // For document tree data
        this.currentInvestorPermissions = []; // For investor permissions data
        this.selectedDocuments = new Set();
        this.processingPermissions = new Set(); // Track which permissions are being processed
        this.requestCache = new Map(); // Cache for API requests to prevent duplicates
        this.debounceTimers = new Map(); // Debounce timers for API calls
        this.init();
    }

    init() {
        this.bindEvents();
        this.bindModalEvents();
    }

    // Debounce function to prevent rapid successive API calls
    debounce(func, delay, key) {
        if (this.debounceTimers.has(key)) {
            clearTimeout(this.debounceTimers.get(key));
        }
        
        return new Promise((resolve, reject) => {
            const timer = setTimeout(async () => {
                try {
                    const result = await func();
                    resolve(result);
                } catch (error) {
                    reject(error);
                } finally {
                    this.debounceTimers.delete(key);
                }
            }, delay);
            
            this.debounceTimers.set(key, timer);
        });
    }

    // Generate a unique key for API requests to prevent duplicates
    generateRequestKey(method, url, body) {
        const bodyStr = body ? JSON.stringify(body) : '';
        return `${method}:${url}:${bodyStr}`;
    }

    // Cached fetch function to prevent duplicate requests
    async cachedFetch(url, options, cacheKey = null) {
        const key = cacheKey || this.generateRequestKey(options.method, url, options.body);
        
        // Check if we're already processing this exact request
        if (this.requestCache.has(key)) {
            return this.requestCache.get(key);
        }
        
        
        // Create the fetch promise
        const fetchPromise = fetch(url, options).then(async response => {
            const data = await response.json();
            // Remove from cache after completion
            this.requestCache.delete(key);
            return { response, data };
        }).catch(error => {
            // Remove from cache on error
            this.requestCache.delete(key);
            throw error;
        });
        
        // Cache the promise
        this.requestCache.set(key, fetchPromise);
        return fetchPromise;
    }

    // Clear all caches and timers
    clearCaches() {
        this.requestCache.clear();
        this.debounceTimers.forEach(timer => clearTimeout(timer));
        this.debounceTimers.clear();
        this.processingPermissions.clear();
    }

    setCurrentInvestorAccess(investorAccessData) {
        this.currentInvestorAccess = investorAccessData;
    }

    bindEvents() {
        // Permission Management Modal
        const managePermissionsModal = document.getElementById('managePermissionsModal');
        if (managePermissionsModal && !managePermissionsModal.hasAttribute('data-events-bound')) {
            managePermissionsModal.addEventListener('show.bs.modal', (event) => {
                this.handleManagePermissionsModal(event);
            });
            managePermissionsModal.setAttribute('data-events-bound', 'true');
        }

        // Document Permissions Modal
        const documentPermissionsModal = document.getElementById('documentPermissionsModal');
        if (documentPermissionsModal && !documentPermissionsModal.hasAttribute('data-events-bound')) {
            documentPermissionsModal.addEventListener('show.bs.modal', (event) => {
                this.handleDocumentPermissionsModal(event);
            });
            documentPermissionsModal.setAttribute('data-events-bound', 'true');
        }

        // Transaction Level Permission Updates
        const updateTransactionBtn = document.getElementById('updateTransactionPermissions');
        if (updateTransactionBtn && !updateTransactionBtn.hasAttribute('data-events-bound')) {
            updateTransactionBtn.addEventListener('click', () => {
                // check if this is a custom permissions tab
                const customPermissionsTab = document.querySelector('.nav-link.active#custom-permissions-tab');
                const isCustomPermissionsTab = customPermissionsTab && customPermissionsTab.textContent.includes('Custom');
                if (isCustomPermissionsTab) {
                    //get the document ids and their updated permissions from list of custom permissions
                    const documentPermissionChanges = window.documentPermissionChanges;
                    this.updateTransactionPermissions(documentPermissionChanges);
                } else {
                    this.updateTransactionPermissions();
                }
            });
            updateTransactionBtn.setAttribute('data-events-bound', 'true');
        }

        // Bulk Actions
        const bulkPermissionsBtn = document.getElementById('bulkPermissionsBtn');
        if (bulkPermissionsBtn && !bulkPermissionsBtn.hasAttribute('data-events-bound')) {
            bulkPermissionsBtn.addEventListener('click', () => {
                this.toggleBulkActionsPanel();
            });
            bulkPermissionsBtn.setAttribute('data-events-bound', 'true');
        }

        const cancelBulkBtn = document.getElementById('cancelBulkActions');
        if (cancelBulkBtn && !cancelBulkBtn.hasAttribute('data-events-bound')) {
            cancelBulkBtn.addEventListener('click', () => {
                this.cancelBulkActions();
            });
            cancelBulkBtn.setAttribute('data-events-bound', 'true');
        }

        const applyBulkBtn = document.getElementById('applyBulkPermissions');
        if (applyBulkBtn && !applyBulkBtn.hasAttribute('data-events-bound')) {
            applyBulkBtn.addEventListener('click', () => {
                this.applyBulkPermissions();
            });
            applyBulkBtn.setAttribute('data-events-bound', 'true');
        }

        // Document Search
        const searchInput = document.getElementById('documentSearchInput');
        if (searchInput && !searchInput.hasAttribute('data-events-bound')) {
            searchInput.addEventListener('input', (e) => {
                this.searchDocuments(e.target.value);
            });
            searchInput.setAttribute('data-events-bound', 'true');
        }

        // Bind expand all functionality
        const expandAllBtn = document.getElementById('expandAllDocuments');
        if (expandAllBtn && !expandAllBtn.hasAttribute('data-events-bound')) {
            expandAllBtn.addEventListener('click', () => {
                // Expand all collapsed folder items
                document.querySelectorAll('.document-item[data-is-folder="true"]').forEach(folder => {
                    folder.classList.add('expanded');
                });
            });
            expandAllBtn.setAttribute('data-events-bound', 'true');
        }

        // Bind transaction level permission updates
        const transactionForm = document.getElementById('transactionPermissionsForm');
        if (transactionForm && !transactionForm.hasAttribute('data-events-bound')) {
            transactionForm.addEventListener('submit', (e) => {
                e.preventDefault();
                this.updateTransactionPermissions();
            });
            transactionForm.setAttribute('data-events-bound', 'true');
        }
    }

    // Bind modal-specific events
    bindModalEvents() {
        // Handle manage permissions modal form submission
        const managePermissionsModal = document.getElementById('managePermissionsModal');
        if (managePermissionsModal) {
            const form = managePermissionsModal.querySelector('form');
            if (form && !form.hasAttribute('data-events-bound')) {
                form.addEventListener('submit', (e) => {
                    e.preventDefault();
                    this.handleManagePermissionsSubmit();
                });
                form.setAttribute('data-events-bound', 'true');
            }
        }
    }

    // Handle manage permissions modal form submission
    async handleManagePermissionsSubmit() {
        const submitButton = document.querySelector('#managePermissionsModal .modal-primary-btn');
        if (!submitButton) return;

        try {
            // Set loading state
            this.setButtonLoadingState(submitButton, true);

            // Get form data
            const formData = this.getManagePermissionsFormData();
            
            // Submit the form
            await this.submitManagePermissions(formData);
            
            // Show success message
            this.showNotification('Permissions updated successfully!', 'success');
            
            // Close modal
            const modal = bootstrap.Modal.getInstance(document.getElementById('managePermissionsModal'));
            if (modal) {
                modal.hide();
            }
            
        } catch (error) {
            console.error('Error updating permissions:', error);
            this.showNotification(`Error updating permissions: ${error.message}`, 'error');
        } finally {
            // Reset button state
            this.setButtonLoadingState(submitButton, false);
        }
    }

    // Get form data from manage permissions modal
    getManagePermissionsFormData() {
        const formData = {};
        
        // Get the transaction level download permission checkbox
        const transactionCanDownload = document.getElementById('transactionCanDownload');
        if (transactionCanDownload) {
            formData.download_documents = transactionCanDownload.checked;
            console.log('Transaction download permission:', transactionCanDownload.checked);
        }
        
        // Get any other permission checkboxes from permission items
        const permissionItems = document.querySelectorAll('#managePermissionsModal .permission-item');
        console.log('Found permission items:', permissionItems.length);
        
        permissionItems.forEach((item, index) => {
            const checkbox = item.querySelector('input[type="checkbox"]');
            if (checkbox) {
                const permissionName = this.getPermissionNameFromItem(item);
                formData[permissionName] = checkbox.checked;
                console.log(`Permission: ${permissionName} = ${checkbox.checked}`);
            }
        });
        
        console.log('Final form data:', formData);
        return formData;
    }

    // Extract permission name from permission item
    getPermissionNameFromItem(item) {
        const titleElement = item.querySelector('.text-s.font-weight-semibold');
        if (titleElement) {
            const title = titleElement.textContent.trim();
            // Convert title to permission key
            return title.toLowerCase()
                .replace(/\s+/g, '_')
                .replace(/[^a-z0-9_]/g, '');
        }
        return 'unknown_permission';
    }

    // Submit manage permissions data
    async submitManagePermissions(formData) {
        if (!this.currentInvestorAccess || !this.currentInvestorAccess.accessId) {
            throw new Error('No investor access data available');
        }

        console.log('Current investor access:', this.currentInvestorAccess);
        console.log('Form data received:', formData);

        const url = `/api/transactions/${this.transactionId}/permissions/set/`;
        const requestBody = {
            investor_access_id: this.currentInvestorAccess.accessId,
            permissions: {
                can_download: formData.download_documents || false
            }
        };

        console.log('Request body:', requestBody);

        const options = {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': this.getCSRFToken()
            },
            body: JSON.stringify(requestBody)
        };

        const response = await fetch(url, options);
        const data = await response.json();

        console.log('Response status:', response.status);
        console.log('Response data:', data);

        if (!response.ok) {
            throw new Error(data.error || `HTTP ${response.status}: ${response.statusText}`);
        }

        // Update button data attributes with the updated permissions
        this.updateButtonDataAttributes(data.permissions || formData);

        return data;
    }

    // Update button data attributes with new permission values
    updateButtonDataAttributes(permissions) {
        if (!this.currentInvestorAccess || !this.currentInvestorAccess.accessId) {
            return;
        }

        // Find all buttons with the current access ID
        const buttons = document.querySelectorAll(`[data-access-id="${this.currentInvestorAccess.accessId}"]`);
        
        buttons.forEach(button => {
            // Update the data attributes
            button.setAttribute('data-can-download', permissions.can_download ? 'true' : 'false');
            button.setAttribute('data-can-edit', permissions.can_edit ? 'true' : 'false');
        });

        console.log('Updated button data attributes for access ID:', this.currentInvestorAccess.accessId);
    }

    // Get CSRF token from cookies
    getCSRFToken() {
        const cookies = document.cookie.split(';');
        for (let cookie of cookies) {
            const [name, value] = cookie.trim().split('=');
            if (name === 'csrftoken') {
                return value;
            }
        }
        return '';
    }

    // Set button loading state
    setButtonLoadingState(button, isLoading) {
        const buttonText = button.querySelector('#savePermissionsButtonText') || button.querySelector('#resendButtonText');
        const buttonLoading = button.querySelector('.btn-loading');
        
        if (isLoading) {
            button.disabled = true;
            button.classList.add('loading');
            if (buttonText) buttonText.style.display = 'none';
            if (buttonLoading) buttonLoading.style.display = 'inline-flex';
        } else {
            button.disabled = false;
            button.classList.remove('loading');
            if (buttonText) buttonText.style.display = 'inline';
            if (buttonLoading) buttonLoading.style.display = 'none';
        }
    }

    // Show notification (if not already defined)
    showNotification(message, type = 'info') {
        // Check if there's already a notification system in place
        if (typeof window.showNotification === 'function') {
            window.showNotification(message, type);
        } else if (typeof window.toastr !== 'undefined') {
            window.toastr[type](message);
        } else {
            // Fallback to alert
            showErrorToast(message);
        }
    }

    handleManagePermissionsModal(event) {
        const button = event.relatedTarget;
        this.currentInvestorAccess = {
            accessId: button.getAttribute('data-access-id'),
            investorId: button.getAttribute('data-investor-id'),
            investorName: button.getAttribute('data-investor-name'),
            investorEmail: button.getAttribute('data-investor-email'),
            investorCompany: button.getAttribute('data-investor-company'),
            canDownload: button.getAttribute('data-can-download') === 'true',
            canEdit: button.getAttribute('data-can-edit') === 'true'
        };

        // Populate investor info
        document.getElementById('permissionInvestorName').textContent = this.currentInvestorAccess.investorName;
        document.getElementById('permissionInvestorCompany').textContent = this.currentInvestorAccess.investorCompany;
        document.getElementById('permissionInvestorEmail').textContent = this.currentInvestorAccess.investorEmail;

        // Set transaction level permissions
        document.getElementById('transactionCanDownload').checked = this.currentInvestorAccess.canDownload;
        // Load document tree
        this.loadDocumentPermissions();
    }

    handleDocumentPermissionsModal(event) {
        const button = event.relatedTarget;
        const documentId = button.getAttribute('data-document-id');
        const documentName = button.getAttribute('data-document-name');
        const isFolder = button.getAttribute('data-document-is-folder') === 'true';
        
        // Update modal header
        document.getElementById('docPermissionsName').textContent = documentName;
        document.getElementById('docPermissionsType').textContent = isFolder ? 'Folder' : 'Document';
        document.getElementById('docPermissionsIcon').className = `bi ${isFolder ? 'bi-folder' : 'bi-file-earmark'} fs-4 text-primary`;
        
        // Bind search functionality immediately when modal opens
        this.bindInvestorSearch();
        
        // Load permissions for this specific document
        this.loadSpecificDocumentPermissions(documentId);
    }

    async loadDocumentPermissions() {
        const container = document.getElementById('documentPermissionsTree');
        
        // Check if the container exists - if not, this modal isn't using the tree structure
        if (!container) {
            return;
        }
        
        try {
            container.innerHTML = this.getLoadingHTML();

            const options = {
                method: 'GET',
                headers: {
                    'Content-Type': 'application/json'
                }
            };
            
            const { response, data } = await this.cachedFetch(`/transactions/${this.transactionId}/permissions/folder/`, options);

            if (data.success) {
                const investorData = data.permissions_by_investor[this.currentInvestorAccess.investorCompany];
                if (investorData && investorData.documents) {
                    this.currentDocuments = Object.values(investorData.documents);
                    this.renderDocumentTree(this.currentDocuments);
                } else {
                    container.innerHTML = '<div class="text-center py-4 text-muted">No documents found.</div>';
                }
            } else {
                throw new Error(data.error || 'Failed to load documents');
            }
        } catch (error) {
            if (container) {
                container.innerHTML = this.getErrorHTML(`Error loading documents: ${error.message}`);
            }
        }
    }

    async loadSpecificDocumentPermissions(documentId) {
        const container = document.getElementById('documentPermissionsContent');
        
        // Check if the container exists
        if (!container) {
            return;
        }
        
        try {
            container.innerHTML = this.getLoadingHTML();

            const options = {
                method: 'GET',
                headers: {
                    'Content-Type': 'application/json'
                }
            };
            
            const { response, data } = await this.cachedFetch(`/transactions/${this.transactionId}/permissions/document/${documentId}/`, options);

            if (data.success && data.investor_permissions) {
                this.renderDocumentPermissions(data.investor_permissions);
            } else {
                throw new Error(data.error || 'Failed to load permissions');
            }
        } catch (error) {
            if (container) {
                container.innerHTML = this.getErrorHTML(`Error loading permissions: ${error.message}`);
            }
        }
    }

    async refreshDocumentPermissions(documentId) {
        try {
            const options = {
                method: 'GET',
                headers: {
                    'Content-Type': 'application/json'
                }
            };
            
            const { response, data } = await this.cachedFetch(`/transactions/${this.transactionId}/permissions/document/${documentId}/`, options, `refresh-${documentId}`);

            if (data.success && data.investor_permissions) {
                this.renderDocumentPermissions(data.investor_permissions);
            } else {
                throw new Error(data.error || 'Failed to refresh permissions');
            }
        } catch (error) {
            console.error('Error refreshing document permissions:', error);
            // Don't show notification for refresh errors to avoid spam
        }
    }

    async refreshInvestorList() {
        try {
            const options = {
                method: 'GET',
                headers: {
                    'Content-Type': 'application/json'
                }
            };
            
            const { response, data } = await this.cachedFetch(`/transactions/${this.transactionId}/permissions/investors/`, options, 'refresh-investors');

            if (data.success) {
                // Trigger a custom event to notify the main page to refresh investor list
                window.dispatchEvent(new CustomEvent('investorListUpdated', {
                    detail: { investors: data.investors }
                }));
            }
        } catch (error) {
            console.error('Error refreshing investor list:', error);
            // Don't show notification for refresh errors to avoid spam
        }
    }

    renderDocumentTree(documents) {
        const container = document.getElementById('documentPermissionsTree');
        
        // Check if the container exists
        if (!container) {
            return;
        }
        
        if (!documents || documents.length === 0) {
            container.innerHTML = `
                <div class="text-center py-5">
                    <div class="permission-error">
                        <i class="bi bi-folder-x"></i>
                        <h6 class="mt-3 mb-2">No Documents Found</h6>
                        <p class="text-muted">This transaction doesn't have any documents yet.</p>
                    </div>
                </div>
            `;
            return;
        }

        const documentHtml = documents.map(doc => {
            const permissions = doc.permissions || {};
            const isInherited = permissions.is_inherited !== false;
            const sourceText = isInherited ? 
                `Inherited from ${permissions.inherited_from_name || 'Transaction'}` : 
                'Custom Override';

            return `
                <div class="document-list-item document-item" data-doc-id="${doc.id}">
                    <div class="form-check">
                        <input class="form-check-input document-checkbox" type="checkbox" 
                               value="${doc.id}" id="doc-${doc.id}">
                    </div>
                    
                    <div class="document-info">
                        <div class="document-icon">
                            <i class="bi ${doc.is_folder ? 'bi-folder-fill' : 'bi-file-earmark-text'} fs-4"></i>
                        </div>
                        <div class="document-meta">
                            <div class="d-flex align-items-center mb-1">
                                <strong class="document-name">${doc.name}</strong>
                                <span class="permission-badge ${isInherited ? 'inherited' : 'custom'} ms-2">
                                    ${sourceText}
                                </span>
                            </div>
                            <div class="permission-status">
                                <span class="permission-indicator ${permissions.can_download ? 'active' : 'inactive'}">
                                    <i class="bi ${permissions.can_download ? 'bi-check-circle-fill' : 'bi-x-circle-fill'}"></i>
                                    Download
                                </span>
                                <span class="permission-indicator ${permissions.can_edit ? 'active' : 'inactive'}">
                                    <i class="bi ${permissions.can_edit ? 'bi-check-circle-fill' : 'bi-x-circle-fill'}"></i>
                                    Version Request
                                </span>
                            </div>
                        </div>
                    </div>
                    
                    <div class="document-actions">
                        <button class="btn btn-sm btn-outline-primary" 
                                onclick="permissionManager.editDocumentPermissions('${doc.id}')"
                                title="Edit permissions">
                            <i class="bi bi-gear"></i>
                        </button>
                        <button class="btn btn-sm btn-outline-info" 
                                onclick="permissionManager.viewDocumentDetails('${doc.id}')"
                                title="View details">
                            <i class="bi bi-info-circle"></i>
                        </button>
                    </div>
                </div>
            `;
        }).join('');

        container.innerHTML = documentHtml;

        // Add event listeners for document selection
        container.querySelectorAll('.document-checkbox').forEach(checkbox => {
            checkbox.addEventListener('change', () => {
                const docItem = checkbox.closest('.document-item');
                if (checkbox.checked) {
                    this.selectedDocuments.add(checkbox.value);
                    docItem.classList.add('selected');
                } else {
                    this.selectedDocuments.delete(checkbox.value);
                    docItem.classList.remove('selected');
                }
                this.updateDocumentSelectionUI();
            });
        });
    }

    renderDocumentPermissions(permissions) {
        const container = document.getElementById('documentPermissionsContent');
        container.innerHTML = this.getLoadingHTML();
        
        // If permissions is null or empty
        if (!permissions || permissions.length === 0) {
            container.innerHTML = this.getErrorHTML('No investors found for this transaction.');
            return;
        }
                
        // Use transaction status from modal or default to "active" if not set
        const modal = document.getElementById('documentPermissionsModal');
        const transactionStatus = modal.getAttribute('data-transaction-status') || 'ACTIVE';
        const isCompleted = modal.getAttribute('data-is-completed') === 'true';
                
        // Store investor permissions data for later reference
        this.currentInvestorPermissions = permissions;
        
        // Process each permission
        const permissionsHtml = permissions.map((perm, index) => {
            const investor = perm.owner_name || perm.investor_name || 'Unknown';
            const company = perm.company_name || '';
            const email = perm.email || '';
            const permissionData = perm.permissions || {};
            const accessId = perm.investor_access_id;
            const isInherited = permissionData.is_inherited !== false;
            
            // Clean strings to avoid issues with quotes in attributes
            const cleanName = (investor || '').toLowerCase().replace(/['"]/g, '');
            const cleanEmail = (perm.email || '').toLowerCase().replace(/['"]/g, '');
            const cleanCompany = (perm.company_name || '').toLowerCase().replace(/['"]/g, '');
            
            // Check if permission is inherited and from where
            const inheritedFromType = permissionData.inherited_from_type || 'transaction';
            const inheritedFromName = permissionData.inherited_from_name || 'Transaction Default';
            
            let inheritedText = '';
            if (isInherited) {
                if (inheritedFromType === 'folder') {
                    inheritedText = `This document inherits permissions from folder "${inheritedFromName}"`;
                } else {
                    inheritedText = `This document uses transaction level permissions`;
                }
            }
            
            return `
                <div class="card mb-3" data-investor-access-id="${accessId}" 
                     data-investor-name="${cleanName}" 
                     data-investor-email="${cleanEmail}" 
                     data-investor-company="${cleanCompany}">
                    <div class="card-body">
                        <div class="d-flex align-items-center justify-content-between">
                            <div class="d-flex align-items-center">
                                <div class="rounded-circle bg-light d-flex align-items-center justify-content-center me-3" 
                                     style="width: 50px; height: 50px;">
                                    <i class="bi bi-person text-primary" style="font-size: 20px;"></i>
                                </div>
                                <div>
                                    <div class="fw-medium h6 mb-1">${perm.owner_name}</div>
                                    <small class="text-muted">${perm.company_name}</small>
                                    <div class="mt-1">
                                        <span class="badge ${isInherited ? 'bg-light text-dark border' : 'bg-warning text-dark'} small">
                                            <i class="bi ${isInherited ? 'bi-arrow-down-up' : 'bi-gear'} me-1"></i>
                                            ${isInherited ? 'Inherited' : 'Custom'}
                                        </span>
                                    </div>
                                </div>
                            </div>
                            
                            <!-- Permission Controls -->
                            <div class="text-end" style="min-width: 280px;">
                                ${isCompleted ? `
                                    <!-- Read-only view for completed transactions -->
                                    <div class="alert alert-warning p-2 mb-2">
                                        <small><strong>Read-Only Mode:</strong> Transaction is completed</small>
                                    </div>
                                    <div class="d-flex gap-3 justify-content-end">
                                        <div class="text-center">
                                            <i class="bi bi-eye-fill text-success d-block" style="font-size: 18px;"></i>
                                            <small class="text-success fw-medium">View</small>
                                        </div>
                                        <div class="text-center">
                                            <i class="bi ${permissionData.can_download ? 'bi-download text-success' : 'bi-download text-muted'} d-block" style="font-size: 18px;"></i>
                                            <small class="${permissionData.can_download ? 'text-success' : 'text-muted'} fw-medium">Download</small>
                                        </div>
                                        <div class="text-center">
                                            <i class="bi ${permissionData.can_edit ? 'bi-arrow-up-circle text-warning' : 'bi-arrow-up-circle text-muted'} d-block" style="font-size: 18px;"></i>
                                            <small class="${permissionData.can_edit ? 'text-warning' : 'text-muted'} fw-medium">Request</small>
                                        </div>
                                    </div>
                                ` : `
                                    <!-- Editable controls for active transactions -->
                                    <div class="alert alert-success p-2 mb-2">
                                        <small><strong>Edit Mode:</strong> Transaction is ${transactionStatus}</small>
                                    </div>
                                    <div class="permission-controls-container">
                                        <div class="mb-2">
                                            <select class="form-select form-select-sm permission-mode" data-investor-access-id="${accessId}">
                                                <option value="inherit" ${isInherited ? 'selected' : ''}>${inheritedText}</option>
                                                <option value="custom" ${!isInherited ? 'selected' : ''}>⚙️ Custom Permissions</option>
                                            </select>
                                        </div>
                                        
                                        <div class="custom-permissions" style="display: ${!isInherited ? 'block' : 'none'};">
                                            <label class="form-label small text-muted mb-2">Document Permissions</label>
                                            <div class="d-flex flex-column gap-2">
                                                <div class="form-check form-switch">
                                                    <input class="form-check-input permission-checkbox" type="checkbox" 
                                                           id="download_${accessId}" data-permission="can_download" 
                                                           data-investor-access-id="${accessId}"
                                                           ${permissionData.can_download ? 'checked' : ''}>
                                                    <label class="form-check-label small fw-medium" for="download_${accessId}">
                                                        <i class="bi bi-download me-1 text-info"></i>Allow Download
                                                    </label>
                                                </div>
                                            </div>
                                        </div>
                                        
                                        ${!isInherited ? `
                                        <div class="mt-2">
                                            <button type="button" class="btn btn-sm btn-outline-secondary reset-permissions" 
                                                    data-investor-access-id="${accessId}"
                                                    title="Reset to transaction-level permissions">
                                                <i class="bi bi-arrow-clockwise me-1"></i>Reset to Default
                                            </button>
                                        </div>
                                        ` : ''}
                                    </div>
                                `}
                            </div>
                        </div>
                    </div>
                </div>
            `;
        }).join('');

        container.innerHTML = permissionsHtml;
        
        // Update search count and bind search functionality
        this.updateInvestorSearchCount();
        this.bindInvestorSearch();
        
        // Bind events for the simplified controls - directly call our method instead of relying on external function
        this.bindPermissionControls();
        
    }

    bindPermissionControls() {
        // Track unsaved permission changes
        if (typeof unsavedPermissionChanges === 'undefined') {
            window.unsavedPermissionChanges = new Set();
        }

        // Clear any previously bound event listeners to prevent duplicates
        document.querySelectorAll('.permission-mode').forEach(select => {
            const newSelect = select.cloneNode(true);
            select.parentNode.replaceChild(newSelect, select);
        });

        document.querySelectorAll('.permission-checkbox').forEach(checkbox => {
            const newCheckbox = checkbox.cloneNode(true);
            checkbox.parentNode.replaceChild(newCheckbox, checkbox);
        });

        document.querySelectorAll('.reset-permissions').forEach(button => {
            const newButton = button.cloneNode(true);
            button.parentNode.replaceChild(newButton, button);
        });

        document.querySelectorAll('.edit-permission-mode').forEach(icon => {
            const newIcon = icon.cloneNode(true);
            icon.parentNode.replaceChild(newIcon, icon);
        });

        // Create a debounce function to prevent rapid successive changes
        const debounce = (func, delay) => {
            let debounceTimer;
            return function(...args) {
                clearTimeout(debounceTimer);
                debounceTimer = setTimeout(() => func.apply(this, args), delay);
            };
        };

        // Update all inheritance messages based on actual data
        document.querySelectorAll('[data-investor-access-id].card').forEach(card => {
            const accessId = card.getAttribute('data-investor-access-id');
            const messageSpan = card.querySelector(`#inheritance-message-${accessId}`);
            
            if (messageSpan) {
                // Find the matching permission data
                const investorIndex = this.currentInvestorPermissions.findIndex(perm => 
                    perm.investor_access_id == accessId);
                    
                if (investorIndex !== -1) {
                    const permData = this.currentInvestorPermissions[investorIndex].permissions || {};
                    const inheritedFromType = permData.inherited_from_type || 'transaction';
                    const inheritedFromName = permData.inherited_from_name || 'Transaction Default';
                    
                    // Set the appropriate message
                    if (inheritedFromType === 'folder') {
                        messageSpan.textContent = `This document inherits permissions from folder "${inheritedFromName}"`;
                    } else {
                        messageSpan.textContent = `This document uses the same permissions as the transaction level`;
                    }
                }
            }
        });

        // Handle permission mode changes (inherit vs custom) with debounce
        document.querySelectorAll('.permission-mode').forEach(select => {
            select.addEventListener('change', debounce((event) => {
                const accessId = event.target.getAttribute('data-investor-access-id');
                const card = event.target.closest('.card');
                const customPermissionsDiv = card.querySelector('.custom-permissions');
                
                if (event.target.value === 'custom') {
                    customPermissionsDiv.style.display = 'block';
                } else {
                    customPermissionsDiv.style.display = 'none';
                }
                
                // Mark as changed but don't save yet
                window.unsavedPermissionChanges.add(accessId);
                this.highlightUnsavedChanges(accessId);
            }, 300));
        });

        // Handle permission checkbox changes with debounce
        document.querySelectorAll('.permission-checkbox').forEach(checkbox => {
            checkbox.addEventListener('change', debounce((event) => {
                const accessId = event.target.getAttribute('data-investor-access-id');
                // Mark as changed but don't save yet
                window.unsavedPermissionChanges.add(accessId);
                this.highlightUnsavedChanges(accessId);
            }, 300));
        });

        // Handle reset to default permissions
        document.querySelectorAll('.reset-permissions').forEach(button => {
            button.addEventListener('click', debounce(async (event) => {
                const accessId = button.getAttribute('data-investor-access-id');
                const card = button.closest('.card');
                const modeSelect = card.querySelector('.permission-mode');
                const modal = document.getElementById('documentPermissionsModal');
                const documentId = modal.getAttribute('data-document-id');

                // Switch to inherit mode in UI
                modeSelect.value = 'inherit';

                // Show temporary text in dropdown (simulate async update)
                let originalOptionText = '';
                if (modeSelect.options.length > 0) {
                    originalOptionText = modeSelect.options[0].text;
                    modeSelect.options[0].text = 'Setting default permissions...';
                }

                // Disable the reset button immediately
                button.disabled = true;
                button.innerHTML = '<i class="bi bi-arrow-clockwise me-1"></i>Resetting...';

                // Add to unsaved batch
                if (!window.unsavedPermissionChanges) window.unsavedPermissionChanges = new Set();
                window.unsavedPermissionChanges.add(accessId);
                this.highlightUnsavedChanges(accessId);

                // Update UI but don't save yet
                const changeEvent = new Event('change', { bubbles: true });
                modeSelect.dispatchEvent(changeEvent);

                // Restore dropdown text after a short delay (simulate async, e.g. 1s)
                setTimeout(() => {
                    if (modeSelect.options.length > 0) {
                        modeSelect.options[0].text = originalOptionText || '🔗 Inherit from Parent';
                    }
                    button.innerHTML = '<i class="bi bi-arrow-clockwise me-1"></i>Reset to Default';
                }, 1000);
            }, 300));
        });

        // Handle pencil icon click to enable/disable select dropdown
        document.querySelectorAll('.edit-permission-mode').forEach(icon => {
            icon.addEventListener('click', (event) => {
                const accessId = event.target.getAttribute('data-investor-access-id');
                const card = event.target.closest('.card');
                const modeSelect = card.querySelector('.permission-mode');
                
                if (modeSelect.disabled) {
                    // Enable the select and change icon to indicate it's active
                    modeSelect.disabled = false;
                    event.target.classList.remove('text-primary');
                    event.target.classList.add('text-success');
                    event.target.classList.remove('bi-pencil-square');
                    event.target.classList.add('bi-check-circle');
                    event.target.title = 'Click to disable editing';
                    
                    // Focus on the select for better UX
                    modeSelect.focus();
                } else {
                    // Disable the select and change icon back to edit mode
                    modeSelect.disabled = true;
                    event.target.classList.remove('text-success');
                    event.target.classList.add('text-primary');
                    event.target.classList.remove('bi-check-circle');
                    event.target.classList.add('bi-pencil-square');
                    event.target.title = 'Click to edit permission mode';
                }
            });
        });

        // Bind to save button click if it exists
        const savePermissionsBtn = document.getElementById('savePermissionsBtn');
        if (savePermissionsBtn) {
            // Remove existing event listeners
            const newSaveBtn = savePermissionsBtn.cloneNode(true);
            savePermissionsBtn.parentNode.replaceChild(newSaveBtn, savePermissionsBtn);
            
            newSaveBtn.addEventListener('click', async () => {
                const modal = document.getElementById('documentPermissionsModal');
                const documentId = modal.getAttribute('data-document-id');
                await this.saveAllDocumentPermissions(documentId);
            });
        }
    }

    // Highlight unsaved changes visually
    highlightUnsavedChanges(accessId) {
        const card = document.querySelector(`[data-investor-access-id="${accessId}"].card`);
        if (card) {
            // Add unsaved indicator to the card
            card.classList.add('border-warning');
            
            // Ensure card has relative positioning for absolute badge
            card.style.position = 'relative';
            
            // Add or update unsaved badge
            let unsavedBadge = card.querySelector('.unsaved-badge');
            if (!unsavedBadge) {
                const badgeContainer = document.createElement('div');
                badgeContainer.className = 'position-absolute';
                badgeContainer.style.cssText = 'top: 8px; right: 8px; z-index: 10;';
                unsavedBadge = document.createElement('span');
                unsavedBadge.className = 'badge bg-warning text-dark unsaved-badge';
                unsavedBadge.innerHTML = '<i class="bi bi-exclamation-triangle-fill me-1"></i>Unsaved';
                badgeContainer.appendChild(unsavedBadge);
                card.appendChild(badgeContainer);
            }
        }
    }

    // Prepare individual investor permission data (doesn't send API call)
    preparePermissionForSaving(accessId) {
        const modal = document.getElementById('documentPermissionsModal');
        const documentId = modal.getAttribute('data-document-id');
        const card = document.querySelector(`[data-investor-access-id="${accessId}"].card`);
        
        if (!card) return null;
        
        const modeSelect = card.querySelector('.permission-mode');
        const isCustomMode = modeSelect.value === 'custom';
        
        let permissions = {};
        
        if (isCustomMode) {
            const canDownload = card.querySelector(`[data-permission="can_download"]`).checked;
            
            permissions = {
                can_download: canDownload,
            };
        }
        
        return {
            investor_access_id: accessId,
            document_id: documentId,
            permissions: permissions,
            is_custom_mode: isCustomMode
        };
    }

    // Save all document permissions for changes tracked in unsavedPermissionChanges
    async saveAllDocumentPermissions(documentId) {
        if (!window.unsavedPermissionChanges || window.unsavedPermissionChanges.size === 0) {
            this.showNotification('No changes to save', 'info');
            return; // Nothing to save
        }
        const savePromises = [];
        const modal = document.getElementById('documentPermissionsModal');
        const isFolder = modal.getAttribute('data-document-is-folder') === 'true';
        
        // Show loading state in save button
        const saveBtn = document.getElementById('savePermissionsBtn');
        if (saveBtn) {
            const originalText = saveBtn.innerHTML;
            saveBtn.disabled = true;
            saveBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Saving...';
            
            try {
                // Make a copy of the unsaved changes to process
                const changesToProcess = Array.from(window.unsavedPermissionChanges);
                // Process each investor with unsaved changes
                for (const accessId of changesToProcess) {
                                    // Skip if already processing this permission
                if (this.processingPermissions.has(`${documentId}-${accessId}`)) {
                    continue;
                }
                    savePromises.push(this.saveIndividualPermission(accessId));
                }
                
                // Wait for all saves to complete
                await Promise.all(savePromises);
                
                // Show success message after all saves are complete
                const message = isFolder ? 
                    'Folder permissions saved successfully' :
                    'Document permissions saved successfully';
                this.showNotification(message, 'success');
                
                // Clear unsaved changes set
                window.unsavedPermissionChanges.clear();
                
                // Close modal after success if specified
                if (document.querySelector('#closeAfterSave')?.checked) {
                    setTimeout(() => {
                        const modalInstance = bootstrap.Modal.getInstance(modal);
                        if (modalInstance) modalInstance.hide();
                    }, 500);
                }
                
                return true;
            } catch (error) {
                this.showNotification('Some permissions failed to save. Please try again.', 'error');
                return false;
            } finally {
                // Defensive: check if button still exists before resetting
                const btn = document.getElementById('savePermissionsBtn');
                if (btn) {
                    btn.disabled = false
                    btn.innerHTML = originalText;
                }
            }
        } else {
            // No save button found, just try to save permissions
            try {
                const changesToProcess = Array.from(window.unsavedPermissionChanges);
                for (const accessId of changesToProcess) {
                    if (!this.processingPermissions.has(`${documentId}-${accessId}`)) {
                        savePromises.push(this.saveIndividualPermission(accessId));
                    }
                }
                await Promise.all(savePromises);
                window.unsavedPermissionChanges.clear();
                return true;
            } catch (error) {
                console.error('Error saving permissions:', error);
                return false;
            }
        }
    }

    async saveIndividualPermission(accessId) {
        const modal = document.getElementById('documentPermissionsModal');
        const documentId = modal.getAttribute('data-document-id');
        const isFolder = modal.getAttribute('data-document-is-folder') === 'true';
        
        const permissionKey = `${documentId}-${accessId}`;
        // Check if we're already processing this permission
        if (this.processingPermissions.has(permissionKey)) {
            return null;
        }
        
        // Mark as processing
        this.processingPermissions.add(permissionKey);
        
        const permissionData = this.preparePermissionForSaving(accessId);
        if (!permissionData) {
            this.processingPermissions.delete(permissionKey);
            return null;
        }
        
        const card = document.querySelector(`[data-investor-access-id="${accessId}"].card`);
        
        try {
            const requestData = {
                investor_access_id: permissionData.investor_access_id,
                document_id: permissionData.document_id,
                permissions: permissionData.permissions
            };
            
            const options = {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': this.getCSRFToken()
                },
                body: JSON.stringify(requestData)
            };
            const { response, data } = await this.cachedFetch(`/transactions/${this.transactionId}/permissions/set/`, options);
            
            if (data.success) {
                // Refresh the permission data to get the actual state from the backend
                await this.refreshDocumentPermissions(documentId);
                
                // Clear unsaved state
                card.classList.remove('border-warning');
                const unsavedBadge = card.querySelector('.unsaved-badge');
                if (unsavedBadge) {
                    const container = unsavedBadge.closest('.position-absolute');
                    if (container) container.remove();
                }
                // Trigger a page update to refresh the investor management section
                window.dispatchEvent(new CustomEvent('documentPermissionUpdated', {
                    detail: { 
                        documentId: documentId, 
                        accessId: accessId, 
                        isCustomMode: permissionData.is_custom_mode 
                    }
                }));
                
                // Refresh the investor list to update custom permission badges
                await this.refreshInvestorList();
                
                // Close the modal after successful permission update if checkbox is checked
                setTimeout(() => {
                    const modalInstance = bootstrap.Modal.getInstance(modal);
                    if (modalInstance) {
                        modalInstance.hide();
                    }
                }, 500); // Small delay to show the success notification
                
                return data;
            } else {
                throw new Error(data.error || 'Failed to update permission');
            }
        } catch (error) {
            this.showNotification('Failed to save permission: ' + error.message, 'error');
            throw error;
        } finally {
            // Always remove from processing list when done, whether success or error
            this.processingPermissions.delete(permissionKey);
        }
    }

    updateDocumentSelectionUI() {
        const selectedCount = this.selectedDocuments.size;
        const bulkBtn = document.getElementById('bulkPermissionsBtn');
        
        if (selectedCount > 0) {
            bulkBtn.innerHTML = `<i class="bi bi-gear me-2"></i>Bulk Actions (${selectedCount})`;
            bulkBtn.classList.add('btn-primary');
            bulkBtn.classList.remove('btn-outline-primary');
        } else {
            bulkBtn.innerHTML = '<i class="bi bi-gear me-2"></i>Bulk Actions';
            bulkBtn.classList.remove('btn-primary');
            bulkBtn.classList.add('btn-outline-primary');
        }
    }

    async editDocumentPermissions(documentId) {
        if (!this.currentInvestorAccess) {
            this.showNotification('Please select an investor first.', 'error');
            return;
        }
        
        // Always fetch fresh investor-specific permissions for this document
        let doc = null;
        let investorPermission = null;
        
        try {
            // Fetch the specific document permissions for this investor
            const response = await fetch(`/transactions/${this.transactionId}/permissions/document/${documentId}/`);
            const data = await response.json();
            
            if (!data.success || !data.investor_permissions) {
                throw new Error(data.error || 'Failed to load document permissions');
            }
            
            // Find the permission for the current investor
            investorPermission = data.investor_permissions.find(perm => 
                perm.investor_access_id == this.currentInvestorAccess.accessId
            );
            
            if (!investorPermission) {
                throw new Error('Permissions for this investor not found');
            }
            
            // Get basic document info (try from current documents first, then fetch if needed)
            doc = this.currentDocuments.find(d => d.id === documentId);
            if (!doc) {
                // If not in current documents, fetch document tree to get basic info
                const folderResponse = await fetch(`/transactions/${this.transactionId}/permissions/folder/`);
                const folderData = await folderResponse.json();
                
                if (folderData.success) {
                    const investorData = folderData.permissions_by_investor[this.currentInvestorAccess.investorCompany];
                    if (investorData && investorData.documents) {
                        this.currentDocuments = Object.values(investorData.documents);
                        doc = this.currentDocuments.find(d => d.id === documentId);
                    }
                }
            }
            
            if (!doc) {
                throw new Error('Document information not found');
            }
            
        } catch (error) {
            this.showNotification('Error loading document permissions. Please try again.', 'error');
            return;
        }

        // Use the investor-specific permissions we just fetched
        const permissions = investorPermission.permissions || {};
        const isInherited = permissions.is_inherited !== false;
        const currentDownload = permissions.can_download || false;
        
        // Get transaction-level defaults for reference
        const transactionDownload = this.currentInvestorAccess.canDownload || false;
        


        // Get child count for folders from server
        let childCount = 0;
        if (doc.is_folder) {
            try {
                const response = await fetch(`/transactions/${this.transactionId}/permissions/folder/${documentId}/child-count/`);
                const data = await response.json();
                if (data.success) {
                    childCount = data.child_count;
                }
            } catch (error) {
                // Fallback to local calculation if API fails
                childCount = this.currentDocuments.filter(d => 
                    d.id !== doc.id && d.hierarchy_path && d.hierarchy_path.includes(doc.id)
                ).length;
            }
        }

        const folderWarningHtml = doc.is_folder ? `
            <div class="alert alert-warning mb-3">
                <div class="d-flex align-items-center">
                    <i class="bi bi-exclamation-triangle-fill me-2"></i>
                    <div>
                        <strong>Folder Permission Change</strong>
                        <p class="mb-0 mt-1">
                            Changing permissions for this folder will automatically apply the same permissions to 
                            <strong>${childCount} child document${childCount !== 1 ? 's' : ''}</strong> inside this folder.
                            ${childCount > 0 ? 'All existing custom permissions on child documents will be overridden.' : ''}
                        </p>
                    </div>
                </div>
            </div>
        ` : '';

        const modalContent = `
            <div class="permission-edit-form">
                <div class="alert alert-info mb-3">
                    <div class="d-flex align-items-center">
                        <i class="bi bi-info-circle me-2"></i>
                        <div>
                            <strong>Current Status:</strong> 
                            ${isInherited ? 
                                `<span class="badge bg-secondary">Inherited</span> from ${permissions.inherited_from_name || 'Transaction'}` : 
                                `<span class="badge bg-warning text-dark">Custom Override</span>`
                            }
                        </div>
                    </div>
                </div>

                ${folderWarningHtml}

                <div class="row">
                    <div class="col-md-6">
                        <h6 class="text-muted mb-3">Current Permissions</h6>
                        <div class="current-permission-item d-flex align-items-center mb-2">
                            <i class="bi ${currentDownload ? 'bi-check-circle-fill text-success' : 'bi-x-circle-fill text-danger'} me-2"></i>
                            <span>Download: <strong>${currentDownload ? 'Allowed' : 'Denied'}</strong></span>
                        </div>
                        
                        <div class="transaction-defaults">
                            <h6 class="text-muted mb-2">Transaction Defaults</h6>
                            <small class="text-muted">
                                Download: ${transactionDownload ? 'Allowed' : 'Denied'}
                            </small>
                        </div>
                    </div>
                    
                    <div class="col-md-6">
                        <h6 class="text-muted mb-3">New Permissions</h6>
                        
                        <div class="form-check form-switch mb-3">
                            <input class="form-check-input" type="checkbox" id="editDownload" ${currentDownload ? 'checked' : ''}>
                            <label class="form-check-label" for="editDownload">
                                <strong>Allow Download</strong>
                                <br><small class="text-muted">Investor can download this ${doc.is_folder ? 'folder and its contents' : 'document'}</small>
                            </label>
                        </div>
                    </div>
                </div>
            </div>
        `;

        // Use a more elegant confirmation dialog
        this.showCustomModal(`Edit Permissions: ${doc.name}`, modalContent, [
            {
                text: 'Cancel',
                class: 'btn-outline-secondary',
                dismiss: true
            },
            {
                text: 'Reset to Inherit',
                class: 'btn-outline-warning',
                onclick: () => {
                    // Set permissions to match transaction defaults (will trigger inheritance)
                    const inheritPermissions = {
                        can_download: transactionDownload,
                        can_edit: false // Default to false since transactionVersionRequest is not defined
                    };
                    this.updatePermissionsWithLoader(documentId, inheritPermissions);
                }
            },
            {
                text: doc.is_folder && childCount > 0 ? `Save & Apply to ${childCount} Child${childCount !== 1 ? 'ren' : ''}` : 'Save Changes',
                class: 'btn-primary',
                onclick: () => {
                    const newDownload = document.getElementById('editDownload').checked;
                    // const newVersionRequest = document.getElementById('editVersionRequest').checked;
                    
                    const newPermissions = {
                        can_download: newDownload,
                        can_edit: false // Default to false since version request functionality is commented out
                    };

                    this.updatePermissionsWithLoader(documentId, newPermissions);
                }
            }
        ]);
    }

    async viewDocumentDetails(documentId) {
        if (!this.currentInvestorAccess) {
            this.showNotification('Please select an investor first.', 'error');
            return;
        }
        
        // Fetch investor-specific permissions for accurate details
        let doc = null;
        let investorPermission = null;
        
        try {
            // Fetch the specific document permissions for this investor
            const response = await fetch(`/transactions/${this.transactionId}/permissions/document/${documentId}/`);
            const data = await response.json();
            
            if (data.success && data.investor_permissions) {
                // Find the permission for the current investor
                investorPermission = data.investor_permissions.find(perm => 
                    perm.investor_access_id == this.currentInvestorAccess.accessId
                );
            }
            
            // Get basic document info
            doc = this.currentDocuments.find(d => d.id === documentId);
            if (!doc) {
                const folderResponse = await fetch(`/transactions/${this.transactionId}/permissions/folder/`);
                const folderData = await folderResponse.json();
                
                if (folderData.success) {
                    const investorData = folderData.permissions_by_investor[this.currentInvestorAccess.investorCompany];
                    if (investorData && investorData.documents) {
                        this.currentDocuments = Object.values(investorData.documents);
                        doc = this.currentDocuments.find(d => d.id === documentId);
                    }
                }
            }
            
        } catch (error) {
            this.showNotification('Error loading document details. Please try again.', 'error');
            return;
        }
        
        if (!doc) {
            this.showNotification('Document not found. Please refresh and try again.', 'error');
            return;
        }

        // Use investor-specific permissions if available, otherwise fall back to document permissions
        const permissions = (investorPermission && investorPermission.permissions) || doc.permissions || {};
        const isInherited = permissions.is_inherited !== false;

        const detailsContent = `
            <div class="document-details">
                <div class="d-flex align-items-center mb-3">
                    <i class="bi ${doc.is_folder ? 'bi-folder-fill' : 'bi-file-earmark-text'} fs-1 text-primary me-3"></i>
                    <div>
                        <h5 class="mb-1">${doc.name}</h5>
                        <p class="text-muted mb-0">${doc.is_folder ? 'Folder' : 'Document'}</p>
                    </div>
                </div>
                
                <div class="permission-summary">
                    <h6 class="mb-2">Current Permissions</h6>
                    <div class="d-flex gap-3 mb-3">
                        <span class="permission-indicator ${permissions.can_download ? 'active' : 'inactive'}">
                            <i class="bi ${permissions.can_download ? 'bi-check-circle-fill' : 'bi-x-circle-fill'}"></i>
                            Download
                        </span>
                        <span class="permission-indicator ${permissions.can_edit ? 'active' : 'inactive'}">
                            <i class="bi ${permissions.can_edit ? 'bi-check-circle-fill' : 'bi-x-circle-fill'}"></i>
                            Version Request
                        </span>
                    </div>
                    
                    <div class="inheritance-info">
                        <h6 class="mb-2">Permission Source</h6>
                        <span class="permission-badge ${isInherited ? 'inherited' : 'custom'}">
                            ${isInherited ? `Inherited from ${permissions.inherited_from_name || 'Transaction'}` : 'Custom Override'}
                        </span>
                    </div>
                </div>
            </div>
        `;

        this.showCustomModal('Document Details', detailsContent, [
            {
                text: 'Close',
                class: 'btn-outline-secondary',
                dismiss: true
            },
            {
                text: 'Edit Permissions',
                class: 'btn-primary',
                onclick: () => {
                    this.editDocumentPermissions(documentId);
                }
            }
        ]);
    }

    async updateTransactionPermissions(documentPermissionChanges) {
        const loader = this.showLoader();
        const canInvestorDownload = document.getElementById('transactionCanDownload').checked;
        try {
            // If we have document permission changes, update them individually
            if (documentPermissionChanges && Object.keys(documentPermissionChanges).length > 0) {
                for (const docId of Object.keys(documentPermissionChanges)) {
                    const docPermissions = documentPermissionChanges[docId];
                    if (docPermissions) {
                        const requestData = {
                            investor_access_id: this.currentInvestorAccess.accessId,
                            document_id: docId,
                            permissions: docPermissions.can_download === canInvestorDownload ? {} : docPermissions
                        };
                        
                        const response = await fetch(`/transactions/${this.transactionId}/permissions/set/`, {
                            method: 'POST',
                            headers: {
                                'Content-Type': 'application/json',
                                'X-CSRFToken': this.getCSRFToken()
                            },
                            body: JSON.stringify(requestData)
                        });
                        const data = await response.json();
                        if (!data.success) {
                            throw new Error(`Failed to update permissions for document ${docId}: ${data.error}`);
                        }
                    }
                }
                this.showNotification('Custom document permissions updated successfully!', 'success');
            } else {
                // Update transaction-level permissions
                const permissions = {
                    can_download: canInvestorDownload,
                };
                const requestData = {
                    investor_access_id: this.currentInvestorAccess.accessId,
                    permissions: permissions
                };
                const response = await fetch(`/transactions/${this.transactionId}/permissions/set/`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': this.getCSRFToken()
                    },
                    body: JSON.stringify(requestData)
                });
                const data = await response.json();
                if (data.success) {
                    this.showNotification('Transaction permissions updated successfully!', 'success');
                } else {
                    throw new Error(data.error || 'Failed to update transaction permissions');
                }
            }
            // Dispatch custom event for real-time badge updates
            window.dispatchEvent(new CustomEvent('transactionPermissionsUpdated', {
                detail: {
                    permissions: documentPermissionChanges || { can_download: canInvestorDownload }
                }
            }));
            // Reload document permissions to reflect changes
            await this.loadDocumentPermissions();
        } catch (error) {
            this.showNotification(`Error: ${error.message}`, 'error');
        } finally {
            this.hideLoader(loader);
        }
    }

    async updatePermissions(documentId, permissions, accessIdOverride) {
        // Create a unique key for this permission update
        const accessId = accessIdOverride || this.currentInvestorAccess.accessId;
        const requestKey = `update_permissions_${accessId}_${documentId || 'transaction'}`;
        
        return this.debounce(async () => {
            try {
                const requestData = {
                    investor_access_id: accessId,
                    permissions: permissions
                };

                if (documentId) {
                    requestData.document_id = documentId;
                }
                const options = {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': this.getCSRFToken()
                    },
                    body: JSON.stringify(requestData)
                };
                const { response, data } = await this.cachedFetch(`/transactions/${this.transactionId}/permissions/set/`, options);

                if (data.success) {
                    // Determine success message based on whether this is a folder
                    let successMessage = 'Permissions updated successfully!';
                    
                    if (documentId) {
                        const doc = this.currentDocuments.find(d => d.id === documentId);
                        if (doc && doc.is_folder) {
                            const childCount = this.currentDocuments.filter(d => 
                                d.id !== doc.id && d.hierarchy_path && d.hierarchy_path.includes(doc.id)
                            ).length;
                            
                            if (childCount > 0) {
                                successMessage = `Folder permissions updated and applied to ${childCount} child document${childCount !== 1 ? 's' : ''}!`;
                            } else {
                                successMessage = 'Folder permissions updated successfully!';
                            }
                        }
                        
                        // Reload document permissions for the modal to show cascaded changes
                        setTimeout(() => {
                            this.loadDocumentPermissions();
                        }, 500);
                        
                        // Refresh investor list to update custom permission badges
                        // This ensures the has_custom_permissions status is updated after document permission changes
                        setTimeout(() => {
                            this.updateInvestorPermissionsInList(this.currentInvestorAccess.accessId, permissions);
                        }, 200);
                    } else {
                        // Update transaction level permissions in memory
                        this.currentInvestorAccess.canDownload = permissions.can_download;
                        
                        // Update the investor list in real-time
                        this.updateInvestorPermissionsInList(this.currentInvestorAccess.accessId, permissions);
                    }
                    
                    this.showNotification(successMessage, 'success');
                    
                    // Dispatch custom event to notify other components of permission change
                    const isCustomMode = documentId ? true : false; // Document-level permissions are custom
                    window.dispatchEvent(new CustomEvent('permissionUpdated', {
                        detail: { 
                            accessId: this.currentInvestorAccess.accessId, 
                            documentId: documentId, 
                            permissions: permissions,
                            isCustomMode: isCustomMode
                        }
                    }));
                    
                    // Also dispatch the documentPermissionUpdated event for transaction document list updates
                    if (documentId) {
                        window.dispatchEvent(new CustomEvent('documentPermissionUpdated', {
                            detail: { 
                                documentId: documentId, 
                                accessId: this.currentInvestorAccess.accessId, 
                                isCustomMode: isCustomMode 
                            }
                        }));
                    }
                    
                } else {
                    throw new Error(data.error || 'Failed to update permissions');
                }
            } catch (error) {
                this.showNotification(`Error: ${error.message}`, 'error');
                throw error; // Re-throw to handle in calling function
            }
        }, 300, requestKey); // 300ms debounce delay
    }
    
    updateInvestorPermissionsInList(accessId, permissions) {
        // Find the investor row in the table and update permissions display
        const permissionButtons = document.querySelectorAll(`[data-access-id="${accessId}"]`);
        
        permissionButtons.forEach(button => {
            // Find the parent row
            const row = button.closest('tr');
            if (row) {
                // Find the permissions column (5th td)
                const permissionsCell = row.querySelector('td:nth-child(5)');
                if (permissionsCell) {
                    // Update the permission items
                    const downloadPermission = permissionsCell.querySelector('.permission-item:nth-child(3)');
                    
                    if (downloadPermission) {
                        const downloadIcon = downloadPermission.querySelector('i');
                        if (permissions.can_download) {
                            downloadPermission.className = 'permission-item text-success';
                            downloadIcon.className = 'bi bi-check-circle-fill me-1';
                        } else {
                            downloadPermission.className = 'permission-item text-muted';
                            downloadIcon.className = 'bi bi-x-circle-fill me-1';
                        }
                    }
                    
                    // Handle custom badge removal when permissions are updated
                    // If this is a transaction-level permission update, remove custom badge
                    // since custom permissions would be overridden
                    const existingBadge = permissionsCell.querySelector('.badge');
                    if (existingBadge && existingBadge.textContent.includes('Custom')) {
                        existingBadge.parentElement.remove();
                    }
                }
                

                // Update the button data attributes for next time
                button.setAttribute('data-can-download', permissions.can_download ? 'true' : 'false');
                
                // Add a subtle highlight animation to show the row was updated
                row.style.backgroundColor = '#e7f3ff';
                setTimeout(() => {
                    row.style.backgroundColor = '';
                }, 2000);
            }
        });
        
        // Refresh the investor list to update custom permission badges
        // This ensures the has_custom_permissions status is updated
        this.refreshInvestorList();
    }

    toggleBulkActionsPanel() {
        const panel = document.getElementById('bulkActionsPanel');
        panel.classList.toggle('d-none');
    }

    cancelBulkActions() {
        document.getElementById('bulkActionsPanel').classList.add('d-none');
        this.selectedDocuments.clear();
        this.updateDocumentSelectionUI();
    }

    async applyBulkPermissions() {
        if (this.selectedDocuments.size === 0) {
            this.showCustomModal('No Selection', 
                '<p>Please select at least one document or folder before applying bulk permissions.</p>', 
                [{
                    text: 'OK',
                    class: 'btn-primary',
                    dismiss: true
                }]
            );
            return;
        }

        // Get button and show loading state
        const button = document.getElementById('applyBulkPermissions');
        const originalText = button.innerHTML;
        
        try {
            // Show loading state
            button.disabled = true;
            button.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Applying...';
            
            const permissions = {
                can_download: document.getElementById('bulkCanDownload').checked,
                can_edit: document.getElementById('bulkCanEdit').checked
            };

            await this.updateBulkPermissions(Array.from(this.selectedDocuments), permissions);
            
        } catch (error) {
            // Error is already handled in updateBulkPermissions
        } finally {
            // Reset button state
            button.disabled = false;
            button.innerHTML = originalText;
        }
    }

    async updateBulkPermissions(documentIds, permissions) {
        const loader = this.showLoader();
        
        try {
            const response = await fetch(`/transactions/${this.transactionId}/permissions/bulk-set/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': this.getCSRFToken()
                },
                body: JSON.stringify({
                    investor_access_id: this.currentInvestorAccess.accessId,
                    document_ids: documentIds,
                    permissions: permissions
                })
            });

            const data = await response.json();

            if (data.success) {
                this.showNotification(`Bulk permissions updated for ${data.processed} documents!`, 'success');
                
                // Dispatch custom event for real-time badge updates
                const hasCustomPermissions = permissions.can_download !== undefined || permissions.can_edit !== undefined;
                window.dispatchEvent(new CustomEvent('bulkPermissionsUpdated', {
                    detail: { 
                        documentIds: documentIds, 
                        hasCustomPermissions: hasCustomPermissions 
                    }
                }));
                
                // Reload document permissions to reflect changes
                await this.loadDocumentPermissions();
                
                // Close the modal after successful bulk permission update if checkbox is checked
                if (document.querySelector('#closeAfterSave')?.checked) {
                    setTimeout(() => {
                        const modal = document.getElementById('documentPermissionsModal');
                        if (modal) {
                            const modalInstance = bootstrap.Modal.getInstance(modal);
                            if (modalInstance) {
                                modalInstance.hide();
                            }
                        }
                    }, 1000); // Small delay to show the success notification
                }
            } else {
                throw new Error(data.error || 'Failed to update bulk permissions');
            }
        } catch (error) {
            this.showNotification(`Error: ${error.message}`, 'error');
        } finally {
            this.hideLoader(loader);
        }
    }

    searchDocuments(query) {
        const documentItems = document.querySelectorAll('.document-item');
        const lowercaseQuery = query.toLowerCase();

        documentItems.forEach(item => {
            const name = item.querySelector('strong').textContent.toLowerCase();
            if (name.includes(lowercaseQuery)) {
                item.style.display = 'block';
            } else {
                item.style.display = 'none';
            }
        });
    }

    getLoadingHTML() {
        return `
            <div class="text-center py-4">
                <div class="spinner-border text-primary" role="status">
                    <span class="visually-hidden">Loading...</span>
                </div>
                <p class="mt-2 text-muted">Loading...</p>
            </div>
        `;
    }

    getErrorHTML(message) {
        return `
            <div class="text-center py-4 text-danger">
                <i class="bi bi-exclamation-triangle fs-4"></i>
                <p class="mt-2">${message}</p>
            </div>
        `;
    }

    getCSRFToken() {
        const token = document.querySelector('[name=csrfmiddlewaretoken]');
        return token ? token.value : '';
    }

    showLoader() {
        // Create a loading overlay
        const loader = document.createElement('div');
        loader.className = 'position-fixed top-0 start-0 w-100 h-100 d-flex align-items-center justify-content-center';
        loader.style.cssText = 'background: rgba(0,0,0,0.5); z-index: 9999;';
        loader.innerHTML = `
            <div class="spinner-border text-light" role="status">
                <span class="visually-hidden">Loading...</span>
            </div>
        `;
        document.body.appendChild(loader);
        return loader;
    }

    hideLoader(loader) {
        if (loader && loader.parentNode) {
            loader.parentNode.removeChild(loader);
        }
    }

    showCustomModal(title, content, buttons = []) {
        // Create a dynamic modal
        const modalId = 'customPermissionModal' + Date.now();
        const modalHtml = `
            <div class="modal fade" id="${modalId}" tabindex="-1" aria-hidden="true">
                <div class="modal-dialog modal-dialog-centered">
                    <div class="modal-content">
                        <div class="modal-header">
                            <h5 class="modal-title">${title}</h5>
                            <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                        </div>
                        <div class="modal-body">
                            ${content}
                        </div>
                        <div class="modal-footer">
                            ${buttons.map(btn => {
                                const clickHandler = btn.onclick ? btn.onclick.toString() : '';
                                return `
                                    <button type="button" 
                                            class="btn ${btn.class}" 
                                            ${btn.dismiss ? 'data-bs-dismiss="modal"' : ''}
                                            data-onclick="${encodeURIComponent(clickHandler)}">
                                        ${btn.text}
                                    </button>
                                `;
                            }).join('')}
                        </div>
                    </div>
                </div>
            </div>
        `;

        // Add to DOM
        document.body.insertAdjacentHTML('beforeend', modalHtml);
        
        // Bind click handlers
        const modal = document.getElementById(modalId);
        buttons.forEach((btn, index) => {
            if (btn.onclick) {
                const btnElement = modal.querySelectorAll('.modal-footer button')[index];
                btnElement.addEventListener('click', () => {
                    btn.onclick();
                    if (!btn.dismiss) {
                        bootstrap.Modal.getInstance(modal).hide();
                    }
                });
            }
        });
        
        // Show modal
        const bootstrapModal = new bootstrap.Modal(modal);
        bootstrapModal.show();
        
        // Clean up after hide
        modal.addEventListener('hidden.bs.modal', function() {
            this.remove();
        });
    }

    async updatePermissionsWithLoader(documentId, permissions) {
        const loader = this.showLoader();
        
        try {
            const response = await fetch(`/transactions/${this.transactionId}/permissions/set/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': this.getCSRFToken()
                },
                body: JSON.stringify({
                    investor_access_id: this.currentInvestorAccess.accessId,
                    document_id: documentId,
                    permissions: permissions
                })
            });

            const data = await response.json();

            if (data.success) {
                this.showNotification('Permissions updated successfully!', 'success');
                
                // Dispatch custom event for real-time badge updates
                const isCustomMode = data.is_custom_mode || false;
                window.dispatchEvent(new CustomEvent('documentPermissionUpdated', {
                    detail: { 
                        documentId: documentId, 
                        isCustomMode: isCustomMode 
                    }
                }));
                
                // Reload document permissions to reflect changes
                await this.loadDocumentPermissions();
                
                // Close the modal after successful permission update if checkbox is checked
                if (document.querySelector('#closeAfterSave')?.checked) {
                    setTimeout(() => {
                        const modal = document.getElementById('documentPermissionsModal');
                        if (modal) {
                            const modalInstance = bootstrap.Modal.getInstance(modal);
                            if (modalInstance) {
                                modalInstance.hide();
                            }
                        }
                    }, 1000); // Small delay to show the success notification
                }
            } else {
                throw new Error(data.error || 'Failed to update permissions');
            }
        } catch (error) {
            this.showNotification(`Error: ${error.message}`, 'error');
        } finally {
            this.hideLoader(loader);
        }
    }

    // Update investor search count display
    updateInvestorSearchCount() {
        const countElement = document.getElementById('investorSearchCount');
        if (!countElement) return;
        
        const allCards = document.querySelectorAll('[data-investor-access-id].card');
        const visibleCards = document.querySelectorAll('[data-investor-access-id].card:not(.d-none)');
        
        if (allCards.length === 0) {
            countElement.textContent = 'No investors found';
        } else if (visibleCards.length === allCards.length) {
            countElement.textContent = `${allCards.length} investor${allCards.length !== 1 ? 's' : ''}`;
        } else {
            countElement.textContent = `${visibleCards.length} of ${allCards.length} investor${allCards.length !== 1 ? 's' : ''}`;
        }
    }

    // Bind investor search functionality
    bindInvestorSearch() {
        const searchInput = document.getElementById('investorSearchInput');
        
        if (!searchInput) {
            console.warn('Investor search input not found');
            return;
        }
        
        // Check if already bound to prevent duplicate event listeners
        if (searchInput.hasAttribute('data-search-bound')) {
            return;
        }
        
        // Add new event listener
        searchInput.addEventListener('input', () => {
            this.handleInvestorSearch();
        });
        
        // Mark as bound to prevent duplicate binding
        searchInput.setAttribute('data-search-bound', 'true');
        
        // Clear search when modal closes
        const modal = document.getElementById('documentPermissionsModal');
        if (modal) {
            modal.addEventListener('hidden.bs.modal', () => {
                searchInput.value = '';
                this.handleInvestorSearch(); // Reset all cards to visible
            });
        }
    }

    // Handle investor search filtering
    handleInvestorSearch() {
        const searchInput = document.getElementById('investorSearchInput');
        if (!searchInput) {
            console.warn('Search input not found in handleInvestorSearch');
            return;
        }
        
        const searchTerm = searchInput.value.toLowerCase().trim();
        const investorCards = document.querySelectorAll('[data-investor-access-id].card');
        
        console.log(`Searching for: "${searchTerm}" in ${investorCards.length} investor cards`);
        
        investorCards.forEach(card => {
            const investorName = card.getAttribute('data-investor-name') || '';
            const investorEmail = card.getAttribute('data-investor-email') || '';
            const companyName = card.getAttribute('data-investor-company') || '';
            
            const matchesSearch = searchTerm === '' || 
                                investorName.includes(searchTerm) || 
                                investorEmail.includes(searchTerm) || 
                                companyName.includes(searchTerm);
            
            if (matchesSearch) {
                card.classList.remove('d-none');
            } else {
                card.classList.add('d-none');
            }
        });
        
        // Update count display
        this.updateInvestorSearchCount();
        
        // Show "no results" message if no cards are visible
        const container = document.getElementById('documentPermissionsContent');
        if (!container) {
            console.warn('Document permissions content container not found');
            return;
        }
        
        const visibleCards = container.querySelectorAll('[data-investor-access-id].card:not(.d-none)');
        
        // Remove existing "no results" message
        const existingNoResults = container.querySelector('.no-search-results');
        if (existingNoResults) {
            existingNoResults.remove();
        }
        
        if (visibleCards.length === 0 && searchTerm !== '') {
            const noResultsDiv = document.createElement('div');
            noResultsDiv.className = 'no-search-results text-center py-4 text-muted';
            noResultsDiv.innerHTML = `
                <i class="bi bi-search fs-4"></i>
                <p class="mt-2 mb-0">No investors found matching "<strong>${searchTerm}</strong>"</p>
                <small class="text-muted">Try searching by name, email, or company</small>
            `;
            container.appendChild(noResultsDiv);
        }
    }
}

// Initialize permission manager when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    // Get transaction ID from the page (you'll need to add this to your template)
    const transactionElement = document.querySelector('[data-transaction-id]');
    
    // Check if the required DOM elements exist before initializing
    const hasRequiredElements = document.getElementById('documentPermissionsTree') || 
                               document.getElementById('documentPermissionsContent');
    
    if (transactionElement && hasRequiredElements) {
        const transactionId = transactionElement.getAttribute('data-transaction-id');
        
        // Prevent duplicate initialization
        if (!window.permissionManager) {
            window.permissionManager = new PermissionManager(transactionId);
        }
        
        // Clear caches when modals are closed to prevent stale data
        const managePermissionsModal = document.getElementById('managePermissionsModal');
        if (managePermissionsModal) {
            managePermissionsModal.addEventListener('hidden.bs.modal', function() {
                if (window.permissionManager) {
                    window.permissionManager.clearCaches();
                }
            });
        }
        
        const documentPermissionsModal = document.getElementById('documentPermissionsModal');
        if (documentPermissionsModal) {
            documentPermissionsModal.addEventListener('hidden.bs.modal', function() {
                if (window.permissionManager) {
                    window.permissionManager.clearCaches();
                }
            });
        }
    }
}); 