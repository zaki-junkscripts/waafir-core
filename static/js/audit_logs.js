$(document).ready(function() {
    // Add animation class to cards on page load
    $('.card').addClass('animate__animated animate__fadeIn animate__faster');
    
    // Search timeout for debouncing
    let searchTimeout;
    
    // Initialize Select2 for user dropdown
    if ($('#userId').length > 0) {
        $('#userId').select2({
            theme: 'bootstrap-5',
            width: '100%',
            placeholder: 'Select users for audits',
            allowClear: true,
            closeOnSelect: false,
            minimumInputLength: 0,
            containerCssClass: 'select-input-like',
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
        // Style select2 container to match custom select design
        const container = $('#userId').next('.select2-container');
        container.find('input.select2-search__field').attr('placeholder', 'Select users for audits');
        // Ensure container resizes with multiple selections
        $('#userId').on('select2:select select2:unselect', function(){
            setTimeout(function(){
                container.find('.select2-selection').css('height', 'auto');
            }, 0);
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
            '<div class="select2-user-item d-flex align-items-center">' +
                '<div class="me-2 d-flex align-items-center justify-content-center" style="width:28px;height:28px;border-radius:50%;background:var(--text-light-600);color:var(--text-800);"><i class="bi bi-person"></i></div>' +
                '<div class="flex-grow-1">' +
                    '<div class="text-s" style="color:var(--text-950);">' + nameText + '</div>' +
                    '<div class="text-xs" style="color:var(--text-500);">' + 
                        (roleText ? '<span class="badge bg-light me-1">' + roleText + '</span>' : '') +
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
        
        // Show full name for clarity in chips
        return $('<span class="text-s"><i class="bi bi-person-circle me-1"></i>' + nameText + '</span>');
    }

    // Today's date used for validation
    const today = new Date();
    today.setHours(0, 0, 0, 0);

    // Initialize a native date picker behind the stylized component (skip if custom picker exists)
    function setupTextDatePicker(inputId) {
        const visible = document.getElementById(inputId);
        if (!visible) return;

        // If the custom date picker component has been attached (date-input.html), don't wire native picker
        const parent = visible.parentNode;
        if (parent && parent.querySelector('.date-picker')) {
            return;
        }
        // Create hidden native input
        const nativeId = `${inputId}__native`;
        let native = document.getElementById(nativeId);
        if (!native) {
            native = document.createElement('input');
            native.type = 'date';
            native.id = nativeId;
            native.style.position = 'absolute';
            native.style.opacity = '0';
            native.style.pointerEvents = 'none';
            native.style.width = '0';
            native.style.height = '0';
            native.max = new Date().toISOString().split('T')[0];
            // Insert next to visible input
            visible.parentNode.appendChild(native);
        }

        // Helper formatters
        const toDisplay = (d) => {
            const dd = String(d.getDate()).padStart(2, '0');
            const mm = String(d.getMonth() + 1).padStart(2, '0');
            const yyyy = d.getFullYear();
            return `${dd}/${mm}/${yyyy}`;
        };

        // When visible field is clicked, open native picker
        visible.addEventListener('click', function(e){
            e.preventDefault();
            // If showPicker is supported
            if (typeof native.showPicker === 'function') {
                native.showPicker();
            } else {
                // Fallback: focus native (some browsers open picker)
                native.focus();
                native.click();
            }
        });

        // Sync changes from native to visible
        native.addEventListener('change', function(){
            if (native.value) {
                const d = new Date(native.value);
                visible.value = toDisplay(d);
                // Trigger change for validation logic
                $(visible).trigger('change');
            }
        });
    }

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

    // Helper: initialize options for select-input component
    function initSelectInputOptions(id, options) {
        const ul = document.querySelector(`ul[aria-labelledby="${id}_btn"]`);
        const hidden = document.getElementById(id);
        const btn = document.getElementById(`${id}_btn`);
        const textSpan = btn ? btn.querySelector('.selected-text') : null;
        if (!ul || !hidden || !btn || !textSpan) return;

        // Clear existing
        ul.innerHTML = '';

        options.forEach(function(opt) {
            const value = Array.isArray(opt) ? opt[0] : opt.value;
            const label = Array.isArray(opt) ? opt[1] : opt.label;
            const li = document.createElement('li');
            const a = document.createElement('a');
            a.href = '#';
            a.className = 'text-l font-weight-regular dropdown-item d-flex align-items-center justify-content-between rounded-3 py-2' + (hidden.value === String(value) ? ' active' : '');
            a.setAttribute('data-value', value);
            a.style.setProperty('--active-bg', 'var(--primary-100)');
            a.innerHTML = `<span>${label}</span><i class="bx bx-check text-primary-850 ${hidden.value === String(value) ? '' : 'd-none'}"></i>`;
            a.addEventListener('click', function(e){
                e.preventDefault();
                hidden.value = String(value);
                // Toggle states
                ul.querySelectorAll('.dropdown-item').forEach(function(i){
                    i.classList.remove('active');
                    const icon = i.querySelector('.bx');
                    if (icon) icon.classList.add('d-none');
                });
                a.classList.add('active');
                const icon = a.querySelector('.bx');
                if (icon) icon.classList.remove('d-none');
                textSpan.textContent = label;
            });
            li.appendChild(a);
            ul.appendChild(li);
        });
    }

    // Helper: reset select-input to placeholder
    function resetSelectInput(id, placeholder) {
        const hidden = document.getElementById(id);
        const btn = document.getElementById(`${id}_btn`);
        const ul = document.querySelector(`ul[aria-labelledby="${id}_btn"]`);
        if (!hidden || !btn || !ul) return;
        hidden.value = '';
        const textSpan = btn.querySelector('.selected-text');
        if (textSpan) textSpan.textContent = placeholder || 'All';
        ul.querySelectorAll('.dropdown-item').forEach(function(i){
            i.classList.remove('active');
            const icon = i.querySelector('.bx');
            if (icon) icon.classList.add('d-none');
        });
    }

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
        $('#businessProfile').each(function() {
            $(this).val('').addClass('highlight-reset');
            setTimeout(() => {
                $(this).removeClass('highlight-reset');
            }, 500);
        });

        // Reset custom select-inputs
        resetSelectInput('contentType', 'All');
        resetSelectInput('action', 'All');
        
        // Clear search
        $('#auditSearch').val('').addClass('highlight-reset');
        setTimeout(() => {
            $('#auditSearch').removeClass('highlight-reset');
        }, 500);
        
        // Special handling for Select2
        if ($('#userId').length) {
            $('#userId').val(null).trigger('change');
        }
        
        // Clear dates
        $('#startDate, #endDate').val('').addClass('highlight-reset');
        // Also clear hidden native inputs if present
        const sNative = document.getElementById('startDate__native');
        const eNative = document.getElementById('endDate__native');
        if (sNative) sNative.value = '';
        if (eNative) eNative.value = '';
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

    // Parse several date formats (dd/mm/yyyy, dd-mm-yyyy, yyyy-mm-dd, mm/dd/yyyy, mm/yyyy)
    function parseFlexibleDate(value, isEnd = false) {
        if (!value) return null;
        const v = String(value).trim();
        // ISO yyyy-mm-dd or full
        if (/^\d{4}-\d{2}-\d{2}/.test(v)) {
            const d = new Date(v);
            return isNaN(d.getTime()) ? null : d;
        }
        // dd/mm/yyyy
        let m = v.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
        if (m) {
            const d = parseInt(m[1], 10);
            const mo = parseInt(m[2], 10) - 1;
            const y = parseInt(m[3], 10);
            const dt = new Date(y, mo, d);
            return (dt.getFullYear() === y && dt.getMonth() === mo && dt.getDate() === d) ? dt : null;
        }
        // dd-mm-yyyy
        m = v.match(/^(\d{1,2})-(\d{1,2})-(\d{4})$/);
        if (m) {
            const d = parseInt(m[1], 10);
            const mo = parseInt(m[2], 10) - 1;
            const y = parseInt(m[3], 10);
            const dt = new Date(y, mo, d);
            return (dt.getFullYear() === y && dt.getMonth() === mo && dt.getDate() === d) ? dt : null;
        }
        // mm/dd/yyyy
        m = v.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
        if (m) {
            const mo = parseInt(m[1], 10) - 1;
            const d = parseInt(m[2], 10);
            const y = parseInt(m[3], 10);
            const dt = new Date(y, mo, d);
            return (dt.getFullYear() === y && dt.getMonth() === mo && dt.getDate() === d) ? dt : null;
        }
        // mm/yyyy
        m = v.match(/^(\d{1,2})\/(\d{4})$/);
        if (m) {
            const mo = parseInt(m[1], 10) - 1;
            const y = parseInt(m[2], 10);
            // Use first day for start, last day for end
            const d = isEnd ? new Date(y, mo + 1, 0).getDate() : 1;
            const dt = new Date(y, mo, d);
            return isNaN(dt.getTime()) ? null : dt;
        }
        // Fallback
        const dt = new Date(v);
        return isNaN(dt.getTime()) ? null : dt;
    }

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
            const parsedStart = parseFlexibleDate(startDate.val());
            if (!parsedStart) {
                startDate.addClass('is-invalid');
                startDateError.text('Invalid start date').show();
                isValid = false;
            } else if (parsedStart > today) {
                startDate.addClass('is-invalid');
                startDateError.text('Start date cannot be in the future').show();
                isValid = false;
            }
        }

        // Validate end date
        if (endDate.val()) {
            const parsedEnd = parseFlexibleDate(endDate.val(), true);
            if (!parsedEnd) {
                endDate.addClass('is-invalid');
                endDateError.text('Invalid end date').show();
                isValid = false;
            } else if (parsedEnd > today) {
                endDate.addClass('is-invalid');
                endDateError.text('End date cannot be in the future').show();
                isValid = false;
            }
        }

        // Validate date range if both dates are set
        if (startDate.val() && endDate.val()) {
            const parsedStart = parseFlexibleDate(startDate.val());
            const parsedEnd = parseFlexibleDate(endDate.val(), true);
            if (parsedStart && parsedEnd && parsedStart > parsedEnd) {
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

    // Track current sort
    let currentSort = { field: 'timestamp', direction: 'desc' };

    // Expose sorter for header clicks
    window.sortAuditTable = function(field, event) {
        if (event) { event.preventDefault(); }
        if (currentSort.field === field) {
            currentSort.direction = currentSort.direction === 'asc' ? 'desc' : 'asc';
        } else {
            currentSort.field = field;
            currentSort.direction = 'asc';
        }
        loadAuditLogs(1);
    };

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

        // Add search if entered
        const searchQuery = $('#auditSearch').val();
        if (searchQuery && searchQuery.trim() !== '') {
            params.append('description_search', searchQuery.trim());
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
            const formattedStartDate = parseFlexibleDate(startDate);
            const formattedEndDate = parseFlexibleDate(endDate, true);
            if (formattedStartDate && formattedEndDate) {
                formattedStartDate.setHours(0, 0, 0, 0);
                formattedEndDate.setHours(23, 59, 0, 0);
            
            // Add a clear explanation in the UI about date inclusivity
            const startFormatted = formatDateForUI(formattedStartDate);
            const endFormatted = formatDateForUI(formattedEndDate);
            
            // For API, use a more precise time format with timezone offset to avoid ambiguity
                params.append('date_range', 
                    `${formatDateForAPI(formattedStartDate)} - ${formatDateForAPI(formattedEndDate)}`
                );
            }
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
                        noDataMessage.hide();

                        // Check if we're displaying the user column (for startup owners)
                        const hasUserColumn = $('#auditLogsTable thead th:contains("User")').length > 0;

                        // Client-side sort to match UI clicks
                        const sortedResults = [...response.results].sort((a, b) => {
                            const dir = currentSort.direction === 'asc' ? 1 : -1;
                            switch (currentSort.field) {
                                case 'timestamp':
                                    return (new Date(a.timestamp) - new Date(b.timestamp)) * dir;
                                case 'action':
                                    return String(a.action || '').localeCompare(String(b.action || '')) * dir;
                                case 'type':
                                    return String(a.content_type || '').localeCompare(String(b.content_type || '')) * dir;
                                case 'user':
                                    return String(a?.actor?.name || '').localeCompare(String(b?.actor?.name || '')) * dir;
                                case 'description':
                                    return String(a.object_repr || '').localeCompare(String(b.object_repr || '')) * dir;
                                default:
                                    return 0;
                            }
                        });

                        sortedResults.forEach(log => {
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
                            const actionLabel = `<span class="text-xs badge bg-${getActionBadgeColor(log.action)}">${log.action}</span>`;
                            
                            // Content type badge
                            const contentTypeBadge = `
                                <span class="text-xs badge bg-light">
                                    ${log.content_type || 'Unknown'}
                                </span>
                            `;
                            
                            // Build cells in correct order: User, Action, Timestamp, Type, Description
                            
                            // 1. User Column (first)
                            if (hasUserColumn) {
                                let businessInfo = '';
                                if (log.actor && log.actor.business) {
                                    businessInfo = `
                                        <small class="d-block text-s text-secondary-500">
                                            ${log.actor.business.name} • ${log.actor.business.role}
                                        </small>
                                    `;
                                }
                                
                                // Add masked email if available
                                let emailInfo = '';
                                if (log.actor && log.actor.masked_email) {
                                    emailInfo = `
                                        <div class="d-block text-s text-secondary-500">
                                            ${log.actor.masked_email}
                                        </div>
                                    `;
                                }
                                
                                // Add deleted user indicator
                                const isDeleted = !log.actor || log.actor.is_deleted;
                                const userNameClass = isDeleted ? 'text-decoration-line-through' : '';
                                const deletedBadge = isDeleted ? '<img src="/static/assets/images/new-icons/trash-icon-field.svg" alt="deleted" width="20" height="20" />' : '';
                                const userName = log.actor ? log.actor.name : 'Deleted User';
                                
                                row.append(`
                                    <td>
                                        <div class="d-flex align-items-center">
                                            <div class="me-3" style="width:36px;height:36px;min-width:36px;">
                                                <img src="/static/assets/images/new-icons/dummy_user.svg" alt="user" width="36" height="36" style="display:block;"/>
                                            </div>
                                            <div class="flex-grow-1">
                                                <div class="d-flex flex-column">
                                                    <span class="text-s font-weight-semibold text-secondary-950 ${userNameClass}">${userName} &nbsp; ${deletedBadge}</span>
                                                    ${emailInfo || ""}
                                                    ${businessInfo || ""}
                                                </div>
                                            </div>
                                        </div>
                                    </td>
                                `);
                            }
                            
                            // 2. Action Column (second)
                            row.append(`<td>${actionLabel}</td>`);
                            
                            // 3. Timestamp Column (third)
                            row.append(`
                                <td>
                                    <span data-bs-toggle="tooltip" data-bs-html="true" title="${tooltipHTML}" class="text-s text-secondary-500">
                                        ${formattedDate}
                                    </span>
                                </td>
                            `);
                            
                            // 4. Type Column (fourth)
                            row.append(`<td>${contentTypeBadge}</td>`);
                            
                            // Description with possible change details
                            let description = `<div class="text-s text-secondary-500">${log.object_repr || 'Deleted Object'}</div>`;
                            
                            // Add time elapsed since the action
                            const timeElapsed = getTimeElapsed(new Date(log.timestamp));
                            description += `<div class="text-xs mt-1" style="color: var(--text-25);"><small>${timeElapsed}</small></div>`;
                            
                            // For create actions
                            if (log.action.toLowerCase() === 'create') {
                                description += '<div class="mt-1">';
                                description += '<small class="text-xs" style="color: var(--success-800);"><i class="bi bi-plus-circle me-1"></i>New item created</small>';
                                description += '</div>';
                            }
                            
                            // For delete actions
                            if (log.action.toLowerCase() === 'delete') {
                                description += '<div class="mt-1">';
                                description += '<small class="text-xs" style="color: var(--error-800);"><i class="bi bi-trash me-1"></i>Item deleted</small>';
                                description += '</div>';
                            }
                            
                            // For update actions - show what changed
                            if (log.changes && log.action.toLowerCase() === 'update') {
                                try {
                                    // Parse changes if it's a string
                                    const changes = typeof log.changes === 'string' ? JSON.parse(log.changes) : log.changes;
                                    
                                    if (Object.keys(changes).length > 0) {
                                        description += '<div class="mt-1">';
                                        description += `<small class="text-xs" style="color: var(--secondary-800);"><i class="bi bi-pencil me-1"></i>${Object.keys(changes).length} field(s) modified</small>`;
                                        description += '<ul class="mb-0 ps-3 mt-1 text-xs" style="color: var(--text-25);">';
                                        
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

                        // Initialize tooltips with HTML support (Bootstrap 5)
                        if (typeof bootstrap !== 'undefined' && bootstrap.Tooltip) {
                            const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
                            tooltipTriggerList.map(function (tooltipTriggerEl) {
                                return new bootstrap.Tooltip(tooltipTriggerEl, {
                                    html: true
                                });
                            });
                        } else {
                            console.warn('Bootstrap tooltips not available');
                        }
                        
                        updatePagination(response, page);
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
    function updatePagination(response, page) {
        const pagination = $('#pagination');
        pagination.empty();

        // Debug logging (remove in production)
        // console.log('Pagination response:', response);
        // console.log('Current page:', page);
        // console.log('Response count:', response.count);

        const totalPages = Math.ceil(response.count / 20);
        const currentPage = page;
        
        // Only show pagination if there are multiple pages
        if (totalPages <= 1) {
            pagination.hide();
            return;
        }
        
        pagination.show();
        
        // Previous button
        pagination.append(`
            <li class="page-item ${currentPage === 1 ? 'disabled' : ''}">
                <a class="page-link text-s" href="#" data-page="${currentPage - 1}"><img src="/static/assets/images/new-icons/arrow-left.svg" alt="previous" style="width: 20px; height: 20px;"></a>
            </li>
        `);

        // Page numbers
        for (let i = 1; i <= totalPages; i++) {
            if (i === 1 || i === totalPages || (i >= currentPage - 2 && i <= currentPage + 2)) {
                pagination.append(`
                    <li class="page-item ${i === currentPage ? 'active' : ''}">
                        <a class="page-link text-s" href="#" data-page="${i}">${i}</a>
                    </li>
                `);
            } else if (i === currentPage - 3 || i === currentPage + 3) {
                pagination.append(`
                    <li class="page-item disabled" style="background-color: var(--text-light-600);">
                        <span class="text-s page-link">...</span>
                    </li>
                `);
            }
        }

        // Next button
        pagination.append(`
            <li class="page-item ${currentPage === totalPages ? 'disabled' : ''}">
                <a class="page-link text-s" href="#" data-page="${currentPage + 1}"><img src="/static/assets/images/new-icons/arrow-right.svg" alt="next" style="width: 20px; height: 20px;"></a>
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

    // Initialize Action select-input options (static)
    initSelectInputOptions('action', [
        ['', 'All'],
        ['create', 'Create'],
        ['update', 'Update'],
        ['delete', 'Delete']
    ]);

    // Load content types for filter (dynamic)
    $.get('/api/audit/content-types/')
        .done(function(response) {
            if (!Array.isArray(response)) {
                console.error('Invalid content types response:', response);
                return;
            }
            const opts = [['', 'All']].concat(response.map(function(type){
                return [type, type.charAt(0).toUpperCase() + type.slice(1)];
            }));
            initSelectInputOptions('contentType', opts);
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

    // Search functionality
    $('#auditSearch').on('input', function() {
        clearTimeout(searchTimeout);
        searchTimeout = setTimeout(function() {
            loadAuditLogs(1); // Reset to first page when searching
        }, 500); // Wait 500ms after user stops typing
    });
    
    // Handle Enter key press for immediate search
    $('#auditSearch').on('keydown', function(event) {
        if (event.key === 'Enter' || event.keyCode === 13) {
            event.preventDefault();
            event.stopPropagation();
            clearTimeout(searchTimeout);
            loadAuditLogs(1);
        }
    });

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

    // Enhance date inputs using native picker behind the scenes
    setupTextDatePicker('startDate');
    setupTextDatePicker('endDate');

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