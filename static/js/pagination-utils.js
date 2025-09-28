/**
 * Reusable Pagination Utilities
 * Provides common pagination functionality for AJAX-based tables
 */

class PaginationManager {
    constructor(options = {}) {
        this.options = {
            containerId: options.containerId || 'pagination',
            loadFunction: options.loadFunction || 'loadPage',
            currentPage: options.currentPage || 1,
            isLoading: false,
            searchInputId: options.searchInputId || 'searchInput',
            ...options
        };
        
        this.currentPage = this.options.currentPage;
        this.isLoading = this.options.isLoading;
    }

    /**
     * Render pagination HTML
     * @param {Object} paginationData - Pagination data from server
     * @param {string} containerId - Container ID to render pagination
     */
    renderPagination(paginationData, containerId = null) {
        const container = containerId ? document.getElementById(containerId) : document.getElementById(this.options.containerId);
        
        if (!container || !paginationData) return;

        const pagination = paginationData.pagination || paginationData;
        
        // Build pagination HTML
        let paginationHTML = `
            <div class="table-pagination">
                <div class="pagination-info">
                    <span>Show ${pagination.start_index || 1}-${pagination.end_index || 1} of ${pagination.total_items || pagination.total_users || pagination.total_transactions || 0} entries</span>
                </div>
                <div class="pagination-controls">`;

        // Previous button
        if (pagination.has_previous) {
            paginationHTML += `
                <a href="#" class="pagination-btn" onclick="${this.options.loadFunction}(${pagination.previous_page_number}); return false;">
                    <img src="/static/assets/images/new-icons/arrow-left.svg" alt="previous">
                </a>`;
        } else {
            paginationHTML += `
                <button class="pagination-btn" disabled>
                    <img src="/static/assets/images/new-icons/arrow-left.svg" alt="previous">
                </button>`;
        }

        // Page numbers
        paginationHTML += `<span class="pagination-numbers">`;
        const totalPages = pagination.total_pages || 1;
        for (let i = 1; i <= totalPages; i++) {
            if (i === pagination.current_page) {
                paginationHTML += `<button class="pagination-number active">${i}</button>`;
            } else {
                paginationHTML += `<a href="#" class="pagination-number" onclick="${this.options.loadFunction}(${i}); return false;">${i}</a>`;
            }
        }
        paginationHTML += `</span>`;

        // Next button
        if (pagination.has_next) {
            paginationHTML += `
                <a href="#" class="pagination-btn" onclick="${this.options.loadFunction}(${pagination.next_page_number}); return false;">
                    <img src="/static/assets/images/new-icons/arrow-right.svg" alt="next">
                </a>`;
        } else {
            paginationHTML += `
                <button class="pagination-btn" disabled>
                    <img src="/static/assets/images/new-icons/arrow-right.svg" alt="next">
                </button>`;
        }

        paginationHTML += `
                </div>
            </div>`;

        container.innerHTML = paginationHTML;
        
        // Force reflow to ensure CSS is applied properly to newly created elements
        this.ensurePaginationStyling(container);
    }

    /**
     * Ensure pagination styling is properly applied to dynamically created elements
     * @param {HTMLElement} container - The pagination container
     */
    ensurePaginationStyling(container) {
        if (!container) return;
        
        // Force reflow by accessing offsetHeight
        container.offsetHeight;
        
        // Ensure all pagination elements have proper classes
        const paginationDiv = container.querySelector('.table-pagination');
        if (paginationDiv) {
            paginationDiv.classList.add('table-pagination');
            
            const paginationInfo = paginationDiv.querySelector('.pagination-info');
            if (paginationInfo) paginationInfo.classList.add('pagination-info');
            
            const paginationControls = paginationDiv.querySelector('.pagination-controls');
            if (paginationControls) paginationControls.classList.add('pagination-controls');
            
            const paginationBtns = paginationDiv.querySelectorAll('.pagination-btn');
            paginationBtns.forEach(btn => btn.classList.add('pagination-btn'));
            
            const paginationNumbers = paginationDiv.querySelector('.pagination-numbers');
            if (paginationNumbers) {
                paginationNumbers.classList.add('pagination-numbers');
                
                const numberBtns = paginationNumbers.querySelectorAll('.pagination-number');
                numberBtns.forEach(btn => btn.classList.add('pagination-number'));
            }
        }
        
        // Trigger a style recalculation
        setTimeout(() => {
            if (container.parentNode) {
                container.parentNode.offsetHeight;
            }
        }, 10);
    }

    /**
     * Show/hide loading spinner
     * @param {boolean} show - Whether to show spinner
     * @param {string} spinnerId - Spinner element ID
     * @param {string} tableId - Table container ID
     */
    toggleLoadingSpinner(show, spinnerId = null, tableId = null) {
        const spinner = spinnerId ? document.getElementById(spinnerId) : document.getElementById('loadingSpinner');
        const table = tableId ? document.getElementById(tableId) : document.getElementById('tableContainer');
                
        if (show) {
            if (spinner) spinner.classList.add('show');
            if (table) table.style.opacity = '0.5';
        } else {
            if (spinner) spinner.classList.remove('show');
            if (table) table.style.opacity = '1';
        }
    }

    /**
     * Get CSRF token from cookies or meta tags
     */
    getCSRFToken() {
        // Try to get from meta tag first
        const metaToken = document.querySelector('meta[name="csrf-token"]');
        if (metaToken) return metaToken.getAttribute('content');
        
        // Try to get from form input
        const formToken = document.querySelector('[name=csrfmiddlewaretoken]');
        if (formToken) return formToken.value;
        
        // Try to get from cookies
        return this.getCookie('csrftoken');
    }

    /**
     * Get cookie value by name
     * @param {string} name - Cookie name
     */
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

    /**
     * Build query parameters for API requests
     * @param {number} page - Page number
     * @param {Object} additionalParams - Additional parameters to include
     */
    buildQueryParams(page = 1, additionalParams = {}) {
        const params = new URLSearchParams();
        
        // Add page
        params.append('page', page);
        
        // Add search parameter if it exists
        const searchInput = document.getElementById(this.options.searchInputId);
        if (searchInput && searchInput.value && searchInput.value.trim()) {
            params.append('search', searchInput.value.trim());
        }
        
        // Add status filter if not 'all'
        const statusFilterInput = document.querySelector('input[name="statusFilter_value"]');
        if (statusFilterInput && statusFilterInput.value && statusFilterInput.value !== 'all') {
            params.append('status', statusFilterInput.value);
        }
        
        // Add any additional parameters
        Object.keys(additionalParams).forEach(key => {
            if (additionalParams[key] !== null && additionalParams[key] !== undefined && additionalParams[key] !== '') {
                params.append(key, additionalParams[key]);
            }
        });
        
        return params.toString();
    }

    /**
     * Make AJAX request with common headers and error handling
     * @param {string} url - Request URL
     * @param {Object} options - Request options
     */
    async makeRequest(url, options = {}) {
        const headers = {
            'X-Requested-With': 'XMLHttpRequest',
            'Content-Type': 'application/json',
            ...options.headers
        };
        
        const csrfToken = this.getCSRFToken();
        if (csrfToken) {
            headers['X-CSRFToken'] = csrfToken;
        }

        const response = await fetch(url, {
            method: 'GET',
            headers: headers,
            credentials: 'same-origin',
            ...options
        });

        // Check if we got redirected to login
        if (response.url.includes('/login/')) {
            throw new Error('Authentication required - redirected to login');
        }
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        return response.json();
    }

    /**
     * Handle pagination errors
     * @param {Error} error - Error object
     * @param {string} containerId - Container to show error in
     * @param {Function} retryFunction - Function to call on retry
     */
    handleError(error, containerId, retryFunction) {
        console.error('Pagination error:', error);
        
        const container = document.getElementById(containerId);
        if (container) {
            container.innerHTML = `
                <div style="text-align: center; padding: 40px; color: var(--error-600);">
                    <p>Error loading data. Please try again.</p>
                    <button onclick="${retryFunction}()" class="btn-primary" style="margin-top: 16px;">
                        Retry
                    </button>
                </div>`;
        }
    }
}

// Export for use in other scripts
window.PaginationManager = PaginationManager;
