$(document).ready(function() {
    // Set max date to today for both date inputs
    const today = new Date().toISOString().split('T')[0];
    $('#startDate, #endDate').attr('max', today);

    // Validate dates when they change
    $('#startDate, #endDate').on('change', function() {
        validateDates();
    });

    // Validate dates
    function validateDates() {
        const startDate = $('#startDate');
        const endDate = $('#endDate');
        const startDateError = $('#startDateError');
        const endDateError = $('#endDateError');
        
        // Reset validation state
        startDate.removeClass('is-invalid');
        endDate.removeClass('is-invalid');
        startDateError.hide();
        endDateError.hide();

        let isValid = true;

        // Validate start date
        if (startDate.val()) {
            if (new Date(startDate.val()) > new Date(today)) {
                startDate.addClass('is-invalid');
                startDateError.text('Start date cannot be in the future').show();
                isValid = false;
            }
        }

        // Validate end date
        if (endDate.val()) {
            if (new Date(endDate.val()) > new Date(today)) {
                endDate.addClass('is-invalid');
                endDateError.text('End date cannot be in the future').show();
                isValid = false;
            }
        }

        // Validate date range if both dates are set
        if (startDate.val() && endDate.val()) {
            if (new Date(startDate.val()) > new Date(endDate.val())) {
                endDate.addClass('is-invalid');
                endDateError.text('End date must be after start date').show();
                isValid = false;
            }
        }

        return isValid;
    }

    // Handle form submission
    $('#filterForm').on('submit', function(e) {
        e.preventDefault();
        if (validateDates()) {
            const searchButton = $('#searchButton');
            const loadingSpinner = searchButton.find('.loading-spinner');
            const buttonContent = searchButton.find('.button-content');
            
            // Show loading state
            buttonContent.hide();
            loadingSpinner.removeClass('d-none');
            
            loadAuditLogs(1)
                .then(() => {
                    setTimeout(() => {
                        // Hide loading state
                        loadingSpinner.addClass('d-none');
                        buttonContent.show();
                    }, 500);
                })
                .catch(() => {
                    // Hide loading state on error too
                    loadingSpinner.addClass('d-none');
                    buttonContent.show();
                });
        }
    });

    // Format date for display
    function formatDate(dateStr) {
        if (!dateStr) return '';
        const date = new Date(dateStr);
        return date.toLocaleString('en-US', {
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
            hour12: false
        }).replace(',', '');
    }

    // Function to format date for API
    function formatDateForAPI(dateStr) {
        if (!dateStr) return '';
        const date = new Date(dateStr);
        return date.toLocaleString('en-US', {
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
            hour12: false
        }).replace(',', '');
    }

    // Function to load audit logs
    function loadAuditLogs(page = 1) {
        const startDate = $('#startDate').val();
        const endDate = $('#endDate').val();
        
        // Create the params object
        const params = new URLSearchParams({
            page: page,
            content_type: $('#contentType').val(),
            action: $('#action').val()
        });

        // Add date range if both dates are provided
        if (startDate && endDate) {
            const formattedStartDate = new Date(startDate);
            formattedStartDate.setHours(0, 0, 0, 0);
            
            const formattedEndDate = new Date(endDate);
            formattedEndDate.setHours(23, 59, 59, 999);
            
            params.append('date_range', 
                `${formatDateForAPI(formattedStartDate)} - ${formatDateForAPI(formattedEndDate)}`
            );
        }

        return new Promise((resolve, reject) => {
            $.get(`/api/audit/logs/?${params.toString()}`)
                .done(function(response) {
                    if (!response || !response.results) {
                        console.error('Invalid response format:', response);
                        reject('Invalid response format');
                        return;
                    }

                    const tbody = $('#auditLogsBody');
                    const table = $('#auditLogsTable');
                    const noDataMessage = $('#noDataMessage');
                    const pagination = $('#pagination');
                    
                    tbody.empty();

                    if (response.results.length === 0) {
                        // Show no data message and hide table and pagination
                        table.hide();
                        pagination.hide();
                        noDataMessage.show();
                    } else {
                        // Show table and pagination, hide no data message
                        table.show();
                        pagination.show();
                        noDataMessage.hide();

                        response.results.forEach(log => {
                            const row = $('<tr>');
                            row.append(`<td>${formatDate(log.timestamp)}</td>`);
                            row.append(`<td><span class="badge bg-${getActionBadgeColor(log.action)}">${log.action}</span></td>`);
                            row.append(`<td>${log.content_type || ''}</td>`);
                            row.append(`<td class="description-cell">${log.description || 'No description available'}</td>`);
                            tbody.append(row);
                        });

                        updatePagination(response);
                    }
                    resolve(response);
                })
                .fail(function(error) {
                    console.error('Error loading audit logs:', error);
                    // Show error message in the grid
                    const tbody = $('#auditLogsBody');
                    const table = $('#auditLogsTable');
                    const noDataMessage = $('#noDataMessage');
                    const pagination = $('#pagination');

                    tbody.empty();
                    table.hide();
                    pagination.hide();
                    noDataMessage.html(`
                        <i class="bi bi-exclamation-triangle text-warning" style="font-size: 2rem;"></i>
                        <p class="text-muted mb-0 mt-2">Error loading audit logs. Please try again.</p>
                    `).show();
                    reject(error);
                });
        });
    }

    // Function to update pagination
    function updatePagination(response) {
        const pagination = $('#pagination');
        pagination.empty();

        const totalPages = Math.ceil(response.count / 20);
        const currentPage = parseInt(new URLSearchParams(window.location.search).get('page')) || 1;

        // Previous button
        pagination.append(`
            <li class="page-item ${currentPage === 1 ? 'disabled' : ''}">
                <a class="page-link" href="#" data-page="${currentPage - 1}">Previous</a>
            </li>
        `);

        // Page numbers
        for (let i = 1; i <= totalPages; i++) {
            if (i === 1 || i === totalPages || (i >= currentPage - 2 && i <= currentPage + 2)) {
                pagination.append(`
                    <li class="page-item ${i === currentPage ? 'active' : ''}">
                        <a class="page-link" href="#" data-page="${i}">${i}</a>
                    </li>
                `);
            } else if (i === currentPage - 3 || i === currentPage + 3) {
                pagination.append(`
                    <li class="page-item disabled">
                        <span class="page-link">...</span>
                    </li>
                `);
            }
        }

        // Next button
        pagination.append(`
            <li class="page-item ${currentPage === totalPages ? 'disabled' : ''}">
                <a class="page-link" href="#" data-page="${currentPage + 1}">Next</a>
            </li>
        `);
    }

    // Function to get badge color based on action
    function getActionBadgeColor(action) {
        switch (action.toLowerCase()) {
            case 'create':
                return 'success';
            case 'update':
                return 'warning';
            case 'delete':
                return 'danger';
            default:
                return 'secondary';
        }
    }

    // Load content types for filter
    $.get('/api/audit/content-types/')
        .done(function(response) {
            if (!Array.isArray(response)) {
                console.error('Invalid content types response:', response);
                return;
            }
            const select = $('#contentType');
            response.forEach(type => {
                if (type) {
                    select.append(`<option value="${type}">${type}</option>`);
                }
            });
        })
        .fail(function(error) {
            console.error('Error loading content types:', error);
        });

    // Event handlers
    $(document).on('click', '.pagination .page-link', function(e) {
        e.preventDefault();
        const page = $(this).data('page');
        if (page) {
            loadAuditLogs(page);
        }
    });

    // Initial load
    loadAuditLogs();
}); 