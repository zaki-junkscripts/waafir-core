$(document).ready(function() {
    // Set max date to today for both date inputs
    const today = new Date().toISOString().split('T')[0];
    $('#startDate, #endDate').attr('max', today);

    // Validate dates when they change
    $('#startDate, #endDate').on('change', function() {
        validateDates();
    });

    // Reset filters button
    $('#resetFiltersButton').on('click', function() {
        resetFilters();
    });

    // Function to reset all filters
    function resetFilters() {
        // Clear all form fields
        $('#businessProfile').val('').trigger('change');
        $('#userId').val(null).trigger('change');
        $('#contentType').val('').trigger('change');
        $('#action').val('').trigger('change');
        $('#startDate').val('');
        $('#endDate').val('');
        
        // Reload audit logs with default settings
        loadAuditLogs(1);
    }

    // Handle business profile change to update user list
    $('#businessProfile').on('change', function() {
        const businessProfileId = $(this).val();
        const userSelect = $('#userId');
        
        // Save the current selection
        const currentSelections = userSelect.val() || [];
        
        // Reset user select 
        userSelect.empty();
        
        if (businessProfileId) {
            // Fetch users for this specific business profile via AJAX
            $.get(`/api/audit/businesses/${businessProfileId}/users/`)
                .done(function(response) {
                    // Add users to the dropdown
                    if (Array.isArray(response)) {
                        response.forEach(user => {
                            // Create option with data attributes
                            const option = new Option(`${user.name} (${user.role})`, user.id, false, false);
                            userSelect.append(option);
                        });
                    }
                    
                    // Try to restore the previous selection if it still exists
                    userSelect.val(currentSelections).trigger('change');
                })
                .fail(function(error) {
                    console.error('Error loading users for business profile:', error);
                });
        } else {
            // If no business profile is selected, fetch all users for all owned businesses
            $.get('/api/audit/users/team-members/')
                .done(function(response) {
                    // Add users to the dropdown
                    if (Array.isArray(response)) {
                        response.forEach(user => {
                            // Create option with business data attribute
                            const option = new Option(`${user.name} (${user.role})`, user.id, false, false);
                            // Store the business name as a data attribute
                            if (user.business) {
                                $(option).data('business', user.business);
                            }
                            userSelect.append(option);
                        });
                    }
                    
                    // Try to restore the previous selection if it still exists
                    userSelect.val(currentSelections).trigger('change');
                })
                .fail(function(error) {
                    console.error('Error loading team members:', error);
                });
        }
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
            searchButton.addClass('loading');
            
            loadAuditLogs(1)
                .then(() => {
                    setTimeout(() => {
                        searchButton.removeClass('loading');
                    }, 500);
                })
                .catch(() => {
                    searchButton.removeClass('loading');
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

        // Add business profile if selected (for startup owners)
        const businessProfileId = $('#businessProfile').val();
        if (businessProfileId) {
            params.append('business_profile', businessProfileId);
        }

        // Add user filter if selected (for startup owners)
        const userIds = $('#userId').val();
        if (userIds && userIds.length > 0) {
            // Add each user ID as a separate parameter with the same name
            userIds.forEach(userId => {
                params.append('user_id', userId);
            });
        }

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

                        // Check if we're displaying the user column (for startup owners)
                        const hasUserColumn = $('#auditLogsTable thead th:contains("User")').length > 0;

                        response.results.forEach(log => {
                            const row = $('<tr>');
                            
                            // Format timestamp
                            const timestamp = new Date(log.timestamp);
                            const formattedDate = timestamp.toLocaleString(undefined, {
                                year: 'numeric',
                                month: 'short',
                                day: 'numeric',
                                hour: '2-digit',
                                minute: '2-digit'
                            });
                            
                            // Action label with appropriate color
                            const actionLabel = `<span class="badge bg-${getActionBadgeColor(log.action)}">${log.action}</span>`;
                            
                            // Content type badge
                            const contentTypeBadge = `
                                <span class="badge bg-light text-dark">
                                    ${log.content_type || 'Unknown'}
                                </span>
                            `;
                            
                            row.append(`
                                <td>
                                    <span data-bs-toggle="tooltip" title="${timestamp.toISOString()}">
                                        ${formattedDate}
                                    </span>
                                </td>
                            `);
                            row.append(`<td>${actionLabel}</td>`);
                            row.append(`<td>${contentTypeBadge}</td>`);
                            
                            // Add user info column if it exists in the table
                            if (hasUserColumn && log.actor) {
                                let businessInfo = '';
                                if (log.actor.business) {
                                    businessInfo = `
                                        <small class="d-block text-muted">
                                            ${log.actor.business.name} • ${log.actor.business.role}
                                        </small>
                                    `;
                                }
                                
                                row.append(`
                                    <td>
                                        <div class="d-flex align-items-center">
                                            <div class="me-2">
                                                <i class="bi bi-person-circle text-secondary"></i>
                                            </div>
                                            <div>
                                                ${log.actor.name}
                                                ${businessInfo}
                                            </div>
                                        </div>
                                    </td>
                                `);
                            }
                            
                            // Description with possible change details
                            let description = `<strong>${log.object_repr || ''}</strong>`;
                            if (log.changes && log.action.includes('Update')) {
                                try {
                                    // Parse changes if it's a string
                                    const changes = typeof log.changes === 'string' ? JSON.parse(log.changes) : log.changes;
                                    
                                    if (Object.keys(changes).length > 0) {
                                        description += '<div class="mt-1">';
                                        description += '<small class="text-muted">Changed fields:</small>';
                                        description += '<ul class="mb-0 ps-3">';
                                        
                                        Object.keys(changes).forEach(field => {
                                            description += `<li><small>${field}</small></li>`;
                                        });
                                        
                                        description += '</ul></div>';
                                    }
                                } catch (e) {
                                    console.error('Error parsing changes:', e);
                                }
                            }
                            
                            row.append(`<td class="description-cell">${description}</td>`);
                            tbody.append(row);
                        });

                        // Initialize tooltips
                        $('[data-bs-toggle="tooltip"]').tooltip();
                        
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

        // Add click handlers for pagination
        $('.page-link[data-page]').on('click', function(e) {
            e.preventDefault();
            const page = $(this).data('page');
            if (page > 0 && page <= totalPages) {
                loadAuditLogs(page);
            }
        });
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

            const contentTypeSelect = $('#contentType');
            response.forEach(type => {
                contentTypeSelect.append(`<option value="${type}">${type.charAt(0).toUpperCase() + type.slice(1)}</option>`);
            });
        })
        .fail(function(error) {
            console.error('Error loading content types:', error);
        });

    // Initialize with all logs
    loadAuditLogs();
}); 