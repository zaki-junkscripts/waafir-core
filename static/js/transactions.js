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
        // Add Documents Modal - only initialize if it exists
        // Only initialize modals that exist on the current page
        const addDocumentsModalElement = document.getElementById('addDocumentsModal');
        if (addDocumentsModalElement) {
            const addDocumentsModal = new bootstrap.Modal(addDocumentsModalElement, {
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
        }
    },

    bindFormValidation() {
<<<<<<< HEAD
        $('#addDocumentsForm').on('submit', function(e) {
            if ($('.document-checkbox:checked').length === 0) {
                e.preventDefault();
                showErrorToast('Please select at least one item to add.');
                return false;
            }
            
            return true;
        });
=======
        // Only bind to forms that exist on the current page
        const addDocumentsForm = document.getElementById('addDocumentsForm');
        if (addDocumentsForm) {
            $('#addDocumentsForm').on('submit', function(e) {
                if ($('.document-checkbox:checked').length === 0) {
                    e.preventDefault();
                    alert('Please select at least one item to add.');
                    return false;
                }
                
                return true;
            });
        }
>>>>>>> 0149164 (WIP: Stripe payment integration - preserving all changes before rebase)
    },

    bindRemoveDocument() {
        // Only bind to modals that exist on the current page
        const removeDocumentModal = document.getElementById('removeDocumentModal');
        if (removeDocumentModal) {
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
        }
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

// Transaction Search Management
const TransactionSearch = {
    init() {
        this.bindSearchInput();
        this.bindTableSorting();
    },

    bindSearchInput() {
        const searchInput = document.getElementById('searchTransactions');
        const table = document.getElementById('transactionsTable');
        
        if (!searchInput || !table) {
            console.warn('TransactionSearch: Required elements not found');
            return;
        }

        searchInput.addEventListener('input', (e) => {
            this.filterTransactions(e.target.value, table);
        });
    },

    filterTransactions(searchTerm, table) {
        const tbody = table.querySelector('tbody');
        const rows = tbody.querySelectorAll('tr:not(.search-no-results)');
        const term = searchTerm.toLowerCase().trim();

        // Remove existing "no results" message
        const existingNoResults = tbody.querySelector('.search-no-results');
        if (existingNoResults) {
            existingNoResults.remove();
        }

        let visibleCount = 0;
        rows.forEach(row => {
            if (term === '') {
                row.style.display = '';
                visibleCount++;
                return;
            }

            // Get text content from relevant cells (startup, type, amount, date, status)
            const cells = row.querySelectorAll('td');
            const searchableText = Array.from(cells).slice(0, 5).map(cell => {
                return cell.textContent.toLowerCase().trim();
            }).join(' ');

            // Show/hide row based on search match
            if (searchableText.includes(term)) {
                row.style.display = '';
                visibleCount++;
            } else {
                row.style.display = 'none';
            }
        });

        // Show "no results found" message if no rows are visible and search term is not empty
        if (visibleCount === 0 && term !== '') {
            this.showNoResultsMessage(tbody, term);
        }
    },

    showNoResultsMessage(tbody, searchTerm) {
        const noResultsRow = document.createElement('tr');
        noResultsRow.className = 'search-no-results';
        noResultsRow.innerHTML = `
            <td colspan="6" class="text-center py-5">
                <div class="mb-3">
                    <i class="bi bi-search text-muted" style="font-size: 48px;"></i>
                </div>
                <h6 class="fw-semibold mb-2">No search results found</h6>
                <p class="text-muted mb-0">No transactions match your search for "<strong>${searchTerm}</strong>". Try different keywords.</p>
                <button class="btn btn-sm btn-outline-primary mt-3" onclick="this.clearSearch()">
                    <i class="bi bi-x-circle me-1"></i> Clear Search
                </button>
            </td>
        `;
        tbody.appendChild(noResultsRow);
    },

    clearSearch() {
        const searchInput = document.getElementById('searchTransactions');
        if (searchInput) {
            searchInput.value = '';
            searchInput.dispatchEvent(new Event('input'));
        }
    },



    bindTableSorting() {
        const sortableHeaders = document.querySelectorAll('.sortable');
        
        sortableHeaders.forEach(header => {
            header.addEventListener('click', () => {
                this.sortTable(header);
            });
        });
    },

    sortTable(header) {
        const table = document.getElementById('transactionsTable');
        const tbody = table.querySelector('tbody');
        const rows = Array.from(tbody.querySelectorAll('tr:not(.search-no-results)'));
        const sortKey = header.dataset.sort;
        const isAscending = header.classList.contains('sort-desc');

        // Remove sort classes from all headers
        document.querySelectorAll('.sortable').forEach(h => {
            h.classList.remove('sort-asc', 'sort-desc');
        });

        // Add appropriate sort class to current header
        header.classList.add(isAscending ? 'sort-asc' : 'sort-desc');

        // Sort rows
        rows.sort((a, b) => {
            let aValue, bValue;

            switch (sortKey) {
                case 'startup':
                    aValue = a.querySelector('td:nth-child(1)').textContent.trim();
                    bValue = b.querySelector('td:nth-child(1)').textContent.trim();
                    break;
                case 'type':
                    aValue = a.querySelector('td:nth-child(2)').textContent.trim();
                    bValue = b.querySelector('td:nth-child(2)').textContent.trim();
                    break;
                case 'amount':
                    // Extract numeric value for proper sorting
                    aValue = parseFloat(a.querySelector('td:nth-child(3)').textContent.replace(/[^\d.-]/g, '')) || 0;
                    bValue = parseFloat(b.querySelector('td:nth-child(3)').textContent.replace(/[^\d.-]/g, '')) || 0;
                    break;
                case 'date':
                    aValue = new Date(a.querySelector('td:nth-child(4)').textContent.trim());
                    bValue = new Date(b.querySelector('td:nth-child(4)').textContent.trim());
                    break;
                case 'status':
                    aValue = a.querySelector('td:nth-child(5)').textContent.trim();
                    bValue = b.querySelector('td:nth-child(5)').textContent.trim();
                    break;
                default:
                    return 0;
            }

            if (typeof aValue === 'string') {
                aValue = aValue.toLowerCase();
                bValue = bValue.toLowerCase();
            }

            if (aValue < bValue) return isAscending ? -1 : 1;
            if (aValue > bValue) return isAscending ? 1 : -1;
            return 0;
        });

        // Re-append sorted rows
        rows.forEach(row => tbody.appendChild(row));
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
            showErrorToast('Please fill in all required fields.');
        }
    }
};

// Initialize all transaction functionality
document.addEventListener('DOMContentLoaded', function() {
    
    // Initialize with error handling
    try {
        // Only initialize TransactionDocuments if we're on a transaction detail page
        if (window.TransactionDocuments && window.location.pathname.includes('/transactions/') && !window.location.pathname.endsWith('/create/')) {
            window.TransactionDocuments.init();
        }
        
        if (typeof TransactionStatus !== 'undefined') {
            TransactionStatus.init();
        }
        
        if (typeof TransactionForm !== 'undefined') {
            TransactionForm.init();
        }
        
        if (typeof TransactionSearch !== 'undefined') {
            TransactionSearch.init();
        }
    } catch (error) {
        console.error('Error initializing transaction functionality:', error);
    }
}); 