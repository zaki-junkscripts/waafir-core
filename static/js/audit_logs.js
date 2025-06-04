$(document).ready(function() {
    // Add animation class to cards on page load
    $('.card').addClass('animate__animated animate__fadeIn animate__faster');
    
    // Initialize Select2 for user dropdown
    if ($('#userId').length > 0) {
        $('#userId').select2({
            theme: 'bootstrap-5',
            width: '100%',
            placeholder: 'Search users...',
            allowClear: true,
            closeOnSelect: false,
            minimumInputLength: 0,
            templateResult: formatUserResult,
            templateSelection: formatUserSelection,
            language: {
                noResults: function() {
                    return '<div class="p-2 text-center">No users found</div>';
                },
                searching: function() {
                    return '<div class="p-2 text-center"><i class="bi bi-search me-2"></i>Searching...</div>';
                }
            },
            escapeMarkup: function(markup) {
                return markup;
            }
        });
        
        // Load team members for startup owners
        loadTeamMembers();
    }

    // Format user in dropdown list with modern styling
    function formatUserResult(user) {
        if (!user.id) return user.text; // For placeholder
        
        // Extract business from the data if available
        let business = '';
        let role = '';
        
        // Parse the name and role from text if possible
        let nameText = user.text;
        let roleText = '';
        
        if (user.text.includes('(') && user.text.includes(')')) {
            const parts = user.text.split('(');
            nameText = parts[0].trim();
            roleText = parts[1].replace(')', '').trim();
        }
        
        if ($(user.element).data('business')) {
            business = $(user.element).data('business');
        }
        
        // Create element with user info using our custom class
        return $(
            '<div class="select2-user-item">' +
                '<div class="avatar">' +
                    '<i class="bi bi-person"></i>' +
                '</div>' +
                '<div class="user-details">' +
                    '<div class="user-name">' + nameText + '</div>' +
                    '<div class="user-meta">' + 
                        (roleText ? '<span class="badge bg-light text-dark me-1">' + roleText + '</span>' : '') +
                        (business ? '<small>' + business + '</small>' : '') +
                    '</div>' +
                '</div>' +
            '</div>'
        );
    }
    
    // Format user in selection area - more compact for pills
    function formatUserSelection(user) {
        if (!user.id) return user.text;
        
        // Extract just the name (without role) for a more compact display
        let nameText = user.text;
        if (user.text.includes('(')) {
            nameText = user.text.split('(')[0].trim();
        }
        
        // Display just first name or first part of name to save space
        let shortName = nameText.split(' ')[0];
        
        return $('<span><i class="bi bi-person-circle me-1"></i>' + shortName + '</span>');
    }

    // Set max date to today for both date inputs
    const today = new Date().toISOString().split('T')[0];
    $('#startDate, #endDate').attr('max', today);

    // Add animation to form controls on focus
    $('.form-control, .form-select').on('focus', function() {
        $(this).addClass('shadow-sm');
    }).on('blur', function() {
        $(this).removeClass('shadow-sm');
    });

    // Add feedback animation when filters change
    $('.form-select').on('change', function() {
        const element = $(this);
        element.addClass('highlight-change');
        setTimeout(function() {
            element.removeClass('highlight-change');
        }, 500);
    });

    // Validate dates when they change
    $('#startDate, #endDate').on('change', function() {
        validateDates();
    });

    // Reset filters button
    $('#resetFiltersButton').on('click', function() {
        // Add a subtle animation to the button
        $(this).addClass('animate-button');
        setTimeout(() => {
            $(this).removeClass('animate-button');
        }, 300);
        
        resetFilters();
    });

    // Function to reset all filters
    function resetFilters() {
        // Clear all form fields with animation
        $('#businessProfile, #contentType, #action').each(function() {
            $(this).val('').addClass('highlight-reset');
            setTimeout(() => {
                $(this).removeClass('highlight-reset');
            }, 500);
        });
        
        // Clear description search
        $('#descriptionSearch').val('').addClass('highlight-reset');
        setTimeout(() => {
            $('#descriptionSearch').removeClass('highlight-reset');
        }, 500);
        
        // Special handling for Select2
        if ($('#userId').length) {
            $('#userId').val(null).trigger('change');
        }
        
        // Clear dates
        $('#startDate, #endDate').val('').addClass('highlight-reset');
        setTimeout(() => {
            $('#startDate, #endDate').removeClass('highlight-reset');
        }, 500);
        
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

        // Add description search if entered
        const descriptionSearch = $('#descriptionSearch').val();
        if (descriptionSearch && descriptionSearch.trim() !== '') {
            params.append('description_search', descriptionSearch.trim());
        }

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
            formattedEndDate.setHours(23, 59, 0, 0);
            
            // Add a clear explanation in the UI about date inclusivity
            const startFormatted = formatDateForUI(formattedStartDate);
            const endFormatted = formatDateForUI(formattedEndDate);
            
            // For API, use a more precise time format with timezone offset to avoid ambiguity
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
                            
                            // Format for display with timezone indicator
                            const formattedDate = timestamp.toLocaleString(undefined, {
                                year: 'numeric',
                                month: 'short',
                                day: 'numeric',
                                hour: '2-digit',
                                minute: '2-digit',
                                timeZoneName: 'short' // Show timezone abbreviation
                            });
                            
                            // Create a more detailed tooltip with both UTC and local time
                            const tooltipText = `🌐 UTC: ${timestamp.toISOString().replace('T', ' ').substr(0, 19)}
🏠 Local: ${timestamp.toLocaleString(undefined, {
    year: 'numeric', 
    month: 'long', 
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    timeZoneName: 'long'
})}`;
                            
                            // Format the tooltip HTML to ensure proper display of multilines
                            const tooltipHTML = tooltipText.replace(/\n/g, '<br>');
                            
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
                                    <span data-bs-toggle="tooltip" data-bs-html="true" title="${tooltipHTML}">
                                        ${formattedDate}
                                    </span>
                                </td>
                            `);
                            row.append(`<td>${actionLabel}</td>`);
                            row.append(`<td>${contentTypeBadge}</td>`);
                            
                            // Add user info column if it exists in the table
                            if (hasUserColumn) {
                                let businessInfo = '';
                                if (log.actor && log.actor.business) {
                                    businessInfo = `
                                        <small class="d-block text-muted">
                                            ${log.actor.business.name} • ${log.actor.business.role}
                                        </small>
                                    `;
                                }
                                
                                // Add masked email if available
                                let emailInfo = '';
                                if (log.actor && log.actor.masked_email) {
                                    emailInfo = `
                                        <small class="d-block text-muted">
                                            <i class="bi bi-envelope"></i> ${log.actor.masked_email}
                                        </small>
                                    `;
                                }
                                
                                // Add deleted user indicator
                                const isDeleted = !log.actor || log.actor.is_deleted;
                                const userNameClass = isDeleted ? 'text-decoration-line-through text-muted' : '';
                                const deletedBadge = isDeleted ? '<span class="badge bg-danger ms-2">Deleted</span>' : '';
                                const userName = log.actor ? log.actor.name : 'Deleted User';
                                
                                row.append(`
                                    <td>
                                        <div class="d-flex align-items-start">
                                            <div class="me-2">
                                                <i class="bi bi-person-circle ${isDeleted ? 'text-danger' : 'text-secondary'}"></i>
                                            </div>
                                            <div class="flex-grow-1">
                                                <div class="d-flex align-items-center">
                                                    <span class="${userNameClass}">${userName}</span>${deletedBadge}
                                                </div>
                                                ${emailInfo}
                                                ${businessInfo}
                                            </div>
                                        </div>
                                    </td>
                                `);
                            }
                            
                            // Description with possible change details
                            let description = `<strong>${log.object_repr || 'Deleted Object'}</strong>`;
                            
                            // Add time elapsed since the action
                            const timeElapsed = getTimeElapsed(new Date(log.timestamp));
                            description += `<div class="text-muted mt-1"><small>${timeElapsed}</small></div>`;
                            
                            // For create actions
                            if (log.action.toLowerCase() === 'create') {
                                description += '<div class="mt-1">';
                                description += '<small class="text-success"><i class="bi bi-plus-circle me-1"></i>New item created</small>';
                                description += '</div>';
                            }
                            
                            // For delete actions
                            if (log.action.toLowerCase() === 'delete') {
                                description += '<div class="mt-1">';
                                description += '<small class="text-danger"><i class="bi bi-trash me-1"></i>Item deleted</small>';
                                description += '</div>';
                            }
                            
                            // For update actions - show what changed
                            if (log.changes && log.action.toLowerCase() === 'update') {
                                try {
                                    // Parse changes if it's a string
                                    const changes = typeof log.changes === 'string' ? JSON.parse(log.changes) : log.changes;
                                    
                                    if (Object.keys(changes).length > 0) {
                                        description += '<div class="mt-1">';
                                        description += `<small class="text-warning"><i class="bi bi-pencil me-1"></i>${Object.keys(changes).length} field(s) modified</small>`;
                                        description += '<ul class="mb-0 ps-3 mt-1">';
                                        
                                        Object.keys(changes).forEach(field => {
                                            // Format field name to be more readable
                                            const readableField = field.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
                                            
                                            // Get values
                                            let oldValue = null;
                                            let newValue = null;
                                            
                                            // Handle different change formats
                                            if (Array.isArray(changes[field]) && changes[field].length === 2) {
                                                [oldValue, newValue] = changes[field];
                                            } else if (changes[field] && typeof changes[field] === 'object' && 'old' in changes[field] && 'new' in changes[field]) {
                                                oldValue = changes[field].old;
                                                newValue = changes[field].new;
                                            }
                                            
                                            // Format values for display
                                            const formatValue = (val) => {
                                                if (val === null || val === undefined || val === '') {
                                                    return '<em class="text-muted">empty</em>';
                                                }
                                                
                                                if (val === true) return '<span class="badge bg-success">Yes</span>';
                                                if (val === false) return '<span class="badge bg-danger">No</span>';
                                                
                                                // Handle objects or arrays
                                                if (typeof val === 'object') {
                                                    if (Array.isArray(val)) {
                                                        if (val.length === 0) return '<em class="text-muted">empty array</em>';
                                                        return `<span class="badge bg-secondary">${val.length} items</span>`;
                                                    }
                                                    return '<span class="badge bg-secondary">Object</span>';
                                                }
                                                
                                                const strVal = String(val);
                                                // Check if it's a date
                                                if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(strVal)) {
                                                    try {
                                                        return new Date(strVal).toLocaleString();
                                                    } catch (e) {
                                                        // If it's not a valid date, just return the string
                                                    }
                                                }
                                                
                                                return strVal.substring(0, 50) + (strVal.length > 50 ? '...' : '');
                                            };
                                            
                                            // Create description line with old and new values
                                            if (oldValue !== null && newValue !== null) {
                                                description += `<li><small><strong>${readableField}:</strong> ${formatValue(oldValue)} → ${formatValue(newValue)}</small></li>`;
                                            } else {
                                                description += `<li><small><strong>${readableField}</strong> was changed</small></li>`;
                                            }
                                        });
                                        
                                        description += '</ul></div>';
                                    }
                                } catch (e) {
                                    console.error('Error parsing changes:', e);
                                    description += '<div class="mt-1 text-danger"><small>Error parsing changes</small></div>';
                                }
                            }
                            
                            row.append(`<td class="description-cell">${description}</td>`);
                            tbody.append(row);
                            
                            // Add expand button to description cells with overflow content
                            setTimeout(() => {
                                const cell = row.find('.description-cell')[0];
                                if (cell && cell.scrollHeight > 150) {
                                    const expandBtn = $('<span class="description-expand">Show more</span>');
                                    $(cell).append(expandBtn);
                                    
                                    expandBtn.on('click', function(e) {
                                        e.stopPropagation();
                                        if ($(cell).hasClass('expanded')) {
                                            $(cell).removeClass('expanded');
                                            $(this).text('Show more');
                                        } else {
                                            $(cell).addClass('expanded');
                                            $(this).text('Show less');
                                        }
                                    });
                                }
                            }, 100);
                        });

                        // Initialize tooltips with HTML support
                        $('[data-bs-toggle="tooltip"]').tooltip({
                            html: true,
                            template: '<div class="tooltip" role="tooltip"><div class="tooltip-arrow"></div><div class="tooltip-inner"></div></div>'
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

    // Function to load team members
    function loadTeamMembers() {
        $.get('/api/audit/users/team-members/')
            .done(function(response) {
                const userSelect = $('#userId');
                // Clear existing options
                userSelect.empty();
                
                if (Array.isArray(response)) {
                    response.forEach(function(user) {
                        // Create option with data attributes
                        const option = new Option(user.name + ' (' + user.role + ')', user.id, false, false);
                        // Add business as data attribute if available
                        if (user.business) {
                            $(option).data('business', user.business);
                        }
                        userSelect.append(option);
                    });
                    // Trigger change to update Select2
                    userSelect.trigger('change');
                }
            })
            .fail(function(error) {
                console.error('Error loading team members:', error);
            });
    }

    // Initialize with all logs
    loadAuditLogs();

    // Function to format date for UI display
    function formatDateForUI(date) {
        if (!date) return '';
        return date.toLocaleDateString('en-US', {
            year: 'numeric',
            month: 'short',
            day: 'numeric'
        });
    }

    // Function to get human-readable time elapsed
    function getTimeElapsed(date) {
        const now = new Date();
        const diffMs = now - date;
        const diffSec = Math.floor(diffMs / 1000);
        const diffMin = Math.floor(diffSec / 60);
        const diffHour = Math.floor(diffMin / 60);
        const diffDay = Math.floor(diffHour / 24);
        const diffMonth = Math.floor(diffDay / 30);
        const diffYear = Math.floor(diffMonth / 12);

        if (diffYear > 0) return diffYear + (diffYear === 1 ? ' year ago' : ' years ago');
        if (diffMonth > 0) return diffMonth + (diffMonth === 1 ? ' month ago' : ' months ago');
        if (diffDay > 0) return diffDay + (diffDay === 1 ? ' day ago' : ' days ago');
        if (diffHour > 0) return diffHour + (diffHour === 1 ? ' hour ago' : ' hours ago');
        if (diffMin > 0) return diffMin + (diffMin === 1 ? ' minute ago' : ' minutes ago');
        return 'Just now';
    }
}); 