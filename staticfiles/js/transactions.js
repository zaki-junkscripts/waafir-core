// Transaction Document Management
window.TransactionDocuments = {
    init() {
        this.bindSelectAllCheckbox();
        this.initializeModals();
        this.bindFormValidation();
        this.bindRemoveDocument();
        this.bindFolderNavigation();
    },

    bindSelectAllCheckbox() {
        const selectAll = $('#selectAllDocuments');
        const checkboxes = $('.document-checkbox');

        selectAll.change(function() {
            checkboxes.prop('checked', $(this).prop('checked'));
        });

        checkboxes.change(function() {
            const allChecked = checkboxes.length === checkboxes.filter(':checked').length;
            selectAll.prop('checked', allChecked);
        });
    },

    initializeModals() {
        // Add Documents Modal
        const addDocumentsModal = new bootstrap.Modal(document.getElementById('addDocumentsModal'), {
            backdrop: 'static',
            keyboard: false
        });

        $('#addDocumentsModal').on('show.bs.modal', () => {
            // Always start from root
            this.navigateFolder(null);
        });

        $('#addDocumentsModal').on('hidden.bs.modal', () => {
            const url = new URL(window.location.href);
            url.searchParams.delete('folder');
            window.history.replaceState({}, '', url);
        });
    },

    bindFormValidation() {
        $('#addDocumentsForm').on('submit', function(e) {
            if ($('.document-checkbox:checked').length === 0) {
                e.preventDefault();
                alert('Please select at least one item to add.');
                return false;
            }
            
            // Debug logging to show which document IDs are being submitted
            console.log("Submitting the following document IDs:");
            $('.document-checkbox:checked').each(function() {
                console.log("ID:", $(this).val(), "Is folder:", $(this).attr('id').startsWith('folder-'));
            });
            
            return true;
        });
    },

    bindRemoveDocument() {
        $('#removeDocumentModal').on('show.bs.modal', function(event) {
            const button = $(event.relatedTarget);
            const documentId = button.data('document-id');
            const documentName = button.data('document-name');
            const transactionId = window.location.pathname.split('/')[2];
            const currentFolder = new URLSearchParams(window.location.search).get('folder');
            const modal = $(this);
            
            modal.find('#documentName').text(documentName);
            
            const form = modal.find('#removeDocumentForm');
            const baseUrl = `/transactions/${transactionId}/remove-document/${documentId}/`;
            const url = currentFolder ? `${baseUrl}?folder=${currentFolder}` : baseUrl;
            form.attr('action', url);
        });
    },

    bindFolderNavigation() {
        document.addEventListener('click', (event) => {
            const folderLink = event.target.closest('.folder-navigate');
            if (folderLink) {
                event.preventDefault();
                const folderId = folderLink.dataset.folderId || null;
                this.navigateFolder(folderId);
            }
        });
    },

    navigateFolder(folderId) {
        this.showLoadingState();
        
        // Debug output of current folder navigation
        console.log("Navigating to folder ID:", folderId);
        
        const transactionId = window.location.pathname.split('/')[2];
        const url = `/transactions/${transactionId}/?modal=add_documents${folderId ? `&folder=${folderId}` : ''}`;
        
        fetch(url)
            .then(response => {
                if (!response.ok) {
                    throw new Error('Network response was not ok');
                }
                return response.text();
            })
            .then(html => {
                this.updateModalContent(html);
                
                // Debug output to verify folder content loaded
                console.log("Folder content loaded, document count:", $('.document-checkbox').length);
            })
            .catch(error => {
                this.handleError(error);
            });
    },

    showLoadingState() {
        const modalBody = document.querySelector('.dataroom-documents');
        modalBody.innerHTML = `
            <div class="text-center py-5">
                <div class="spinner-border text-primary" role="status">
                    <span class="visually-hidden">Loading...</span>
                </div>
                <p class="mt-2 text-muted">Loading contents...</p>
            </div>
        `;
    },

    updateModalContent(html) {
        const temp = document.createElement('div');
        temp.innerHTML = html;
        
        const modalBody = document.querySelector('.dataroom-documents');
        const newModalBody = temp.querySelector('.dataroom-documents');
        
        modalBody.innerHTML = newModalBody.innerHTML;
        
        // Initialize tooltips
        const tooltips = modalBody.querySelectorAll('[data-bs-toggle="tooltip"]');
        tooltips.forEach(element => {
            new bootstrap.Tooltip(element);
        });
        
        // Reinitialize event handlers
        this.bindSelectAllCheckbox();
    },

    handleError(error) {
        console.error('Error navigating folder:', error);
        const modalBody = document.querySelector('.dataroom-documents');
        modalBody.innerHTML = `
            <div class="text-center py-5">
                <div class="mb-3">
                    <i class="bi bi-exclamation-circle text-danger" style="font-size: 48px;"></i>
                </div>
                <h6 class="fw-semibold">Error Loading Contents</h6>
                <p class="text-muted mb-0">Failed to load folder contents. Please try again.</p>
            </div>
        `;
    }
};

// Transaction Status Management
const TransactionStatus = {
    init() {
        this.bindStatusChanges();
    },

    bindStatusChanges() {
        $('[data-confirm-message]').on('click', function(e) {
            const message = $(this).data('confirm-message');
            if (!confirm(message)) {
                e.preventDefault();
            }
        });
    }
};

// Transaction Form Management
const TransactionForm = {
    init() {
        this.bindFormElements();
        this.bindEventListeners();
        this.initializeForm();
    },

    bindFormElements() {
        this.form = document.getElementById('transactionForm');
        if (!this.form) return;

        this.transactionTypeSelect = this.form.querySelector('[name="transaction_type"]');
        this.customTypeField = document.getElementById('custom_type_field');
        this.currencySelect = this.form.querySelector('[name="currency"]');
        this.currencySymbol = document.getElementById('currency-symbol');
    },

    bindEventListeners() {
        if (!this.form) return;

        // Handle custom transaction type visibility
        if (this.transactionTypeSelect) {
            this.transactionTypeSelect.addEventListener('change', () => this.toggleCustomType());
        }

        // Update currency symbol
        if (this.currencySelect) {
            this.currencySelect.addEventListener('change', () => this.updateCurrencySymbol());
        }

        // Form validation
        this.form.addEventListener('submit', (e) => this.validateForm(e));
    },

    initializeForm() {
        if (!this.form) return;

        this.toggleCustomType();
        this.updateCurrencySymbol();
    },

    toggleCustomType() {
        if (!this.customTypeField || !this.transactionTypeSelect) return;
        
        this.customTypeField.style.display = 
            this.transactionTypeSelect.value === 'OTHER' ? 'block' : 'none';
    },

    updateCurrencySymbol() {
        if (!this.currencySymbol || !this.currencySelect) return;

        const symbols = {
            'USD': '$',
            'EUR': '€',
            'GBP': '£',
            'AED': 'د.إ'
        };
        this.currencySymbol.textContent = symbols[this.currencySelect.value] || '$';
    },

    validateForm(e) {
        if (!this.form) return;

        let isValid = true;
        const requiredFields = this.form.querySelectorAll('input[required], select[required]');
        
        requiredFields.forEach(field => {
            if (!field.value) {
                isValid = false;
                field.classList.add('is-invalid');
            } else {
                field.classList.remove('is-invalid');
            }
        });

        if (!isValid) {
            e.preventDefault();
            alert('Please fill in all required fields.');
        }
    }
};

// Initialize all transaction functionality
$(document).ready(function() {
    window.TransactionDocuments.init();
    TransactionStatus.init();
    TransactionForm.init();
}); 