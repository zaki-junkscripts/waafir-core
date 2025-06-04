/**
 * Archived Files JavaScript
 * Handles functionality for the archived files page
 * This is a standalone script that doesn't rely on main.js
 */

// Initialize state for the archived files page
window.state = {
    currentUserId: null, // Will be set from template
    documentPermissions: {},
    currentDocumentId: null,
    currentDocumentName: null,
    searchTimeout: null,
    versionToUnarchive: null // Track the version being unarchived
};

/**
 * Get CSRF token from cookies
 * @returns {string} CSRF token value
 */
function getCookie(name) {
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
 * Show notification toast
 * @param {string} message - Message to display
 * @param {string} type - Type of notification (success or error)
 */
function showNotification(message, type = 'error') {
    const toast = $('#notification-toast');
    const toastBody = toast.find('.toast-body');
    
    // Update toast content
    $('#toast-message').text(message);
    
    // Update header styling
    const toastHeader = toast.find('.toast-header');
    if (type === 'success') {
        toastHeader.removeClass('bg-danger text-white').addClass('bg-success text-white');
        toastHeader.find('strong').text('Success');
        toastBody.removeClass('bg-danger-subtle').addClass('bg-success-subtle');
        toastBody.find('i').removeClass('bi-exclamation-circle text-danger')
            .addClass('bi-check-circle text-success');
    } else {
        toastHeader.removeClass('bg-success text-white').addClass('bg-danger text-white');
        toastHeader.find('strong').text('Error');
        toastBody.removeClass('bg-success-subtle').addClass('bg-danger-subtle');
        toastBody.find('i').removeClass('bi-check-circle text-success')
            .addClass('bi-exclamation-circle text-danger');
    }
    
    // Show the toast with longer duration for errors
    const bsToast = new bootstrap.Toast(toast, {
        autohide: type === 'success',
        delay: type === 'success' ? 3000 : 5000 
    });
    bsToast.show();
}

/**
 * Show unarchive confirmation modal
 * @param {string|number} itemId - ID of the item to unarchive
 */
function showUnarchiveConfirmation(itemId) {
    window.itemToUnarchive = itemId;
    window.state.versionToUnarchive = null;
    
    // Update modal title and content
    $("#unarchiveConfirmationModalLabel").text("Unarchive Document");
    $(".modal-body p:first").text("Are you sure you want to unarchive this document? It will be restored to its original location in the dataroom.");
    
    // Show the checkbox for controlling version unarchive
    $('#unarchive-options').removeClass('d-none');
    
    const modal = new bootstrap.Modal("#unarchive-confirmation-modal");
    modal.show();
}

/**
 * Handle PDF viewer opening
 * @param {string} url - The URL of the document to view
 * @returns {boolean} - Whether to continue with default link behavior
 */
function handleDocumentPreview(url) {
    // Check if this is a PDF file (based on URL)
    const isPdf = url.includes('/document/') && 
                  (url.toLowerCase().includes('.pdf') || 
                   url.includes('content-type=application%2Fpdf'));
    
    if (isPdf) {
        // Show loading notification
        showNotification("Loading document viewer...", "success");
        
        // Get document ID from URL
        const match = url.match(/\/document\/([a-f0-9-]+)/i);
        const documentId = match ? match[1] : null;
        
        if (!documentId) {
            showNotification("Invalid document URL", "error");
            return false;
        }
        
        // Redirect to document preview page in dataroom
        window.location.href = `/dataroom/document/${documentId}/preview/`;
        return false;
    }
    
    // For non-PDF files, continue with default behavior
    window.location.href = url;
    return true;
}

/**
 * Show unarchive version confirmation modal
 * @param {string|number} versionId - ID of the version to unarchive
 */
function showUnarchiveVersionConfirmation(versionId) {
    window.state.versionToUnarchive = versionId;
    window.itemToUnarchive = null;
    
    // Update modal title and content
    $("#unarchiveConfirmationModalLabel").text("Unarchive Version");
    $(".modal-body p:first").text("Are you sure you want to unarchive this version? It will be restored and may become the current version of the document.");
    
    // Hide the checkbox for controlling version unarchive
    $('#unarchive-options').addClass('d-none');
    
    const modal = new bootstrap.Modal("#unarchive-confirmation-modal");
    modal.show();
}

/**
 * Confirm unarchive version action and send request to server
 */
function confirmUnarchiveVersion() {
    if (!window.state.versionToUnarchive) return;

    // Disable the unarchive button to prevent multiple submissions
    $('#unarchive-confirmation-modal button.btn-primary').prop('disabled', true).html('<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> Processing...');

    $.ajax({
        url: `/dataroom/version/${window.state.versionToUnarchive}/unarchive/`,
        method: "POST",
        headers: {
            "X-CSRFToken": getCookie("csrftoken"),
        },
        success: function(data) {
            if (data.success) {
                showNotification("Version unarchived successfully!", "success");
                
                // Close the modal
                try {
                    const modal = bootstrap.Modal.getInstance(document.getElementById('unarchive-confirmation-modal'));
                    if (modal) {
                        modal.hide();
                    } else {
                        $('#unarchive-confirmation-modal').modal('hide');
                    }
                } catch (e) {
                    console.error("Error closing modal:", e);
                }
                
                // Force close with attribute and class removal as fallback
                $('#unarchive-confirmation-modal').removeClass('show').css('display', 'none');
                $('.modal-backdrop').remove();
                $('body').removeClass('modal-open').css('padding-right', '');
                
                // Reload the page to refresh the list
                setTimeout(() => location.reload(), 1000);
            } else if (data.error) {
                showNotification(data.error, "error");
                $('#unarchive-confirmation-modal button.btn-primary').prop('disabled', false).text('Unarchive');
            }
        },
        error: function(xhr) {
            const errorMessage = xhr.responseJSON?.error || "Failed to unarchive version";
            showNotification(errorMessage, "error");
            $('#unarchive-confirmation-modal button.btn-primary').prop('disabled', false).text('Unarchive');
        },
        complete: function() {
            if (!$('#unarchive-confirmation-modal button.btn-primary').prop('disabled')) {
                window.state.versionToUnarchive = null;
            }
        },
    });
}

// Edit the confirmUnarchive function to check which type of unarchive operation to perform
function confirmUnarchive() {
    if (window.itemToUnarchive) {
        // This is a document unarchive
        const unarchiveAllVersions = $('#unarchive-all-versions').is(':checked');
        
        // Disable the unarchive button to prevent multiple submissions
        $('#unarchive-confirmation-modal button.btn-primary').prop('disabled', true).html('<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> Processing...');

        $.ajax({
            url: `/dataroom/document/${window.itemToUnarchive}/unarchive/`,
            method: "POST",
            headers: {
                "X-CSRFToken": getCookie("csrftoken"),
            },
            data: {
                unarchive_all_versions: unarchiveAllVersions
            },
            success: function(data) {
                if (data.success) {
                    showNotification("Item unarchived successfully!", "success");
                    
                    // Close the modal
                    try {
                        const modal = bootstrap.Modal.getInstance(document.getElementById('unarchive-confirmation-modal'));
                        if (modal) {
                            modal.hide();
                        } else {
                            $('#unarchive-confirmation-modal').modal('hide');
                        }
                    } catch (e) {
                        console.error("Error closing modal:", e);
                    }
                    
                    // Force close with attribute and class removal as fallback
                    $('#unarchive-confirmation-modal').removeClass('show').css('display', 'none');
                    $('.modal-backdrop').remove();
                    $('body').removeClass('modal-open').css('padding-right', '');
                    
                    // Reload the page to refresh the list
                    setTimeout(() => location.reload(), 1000);
                } else if (data.error) {
                    // Show error message and re-enable the button
                    showNotification(data.error, "error");
                    $('#unarchive-confirmation-modal button.btn-primary').prop('disabled', false).text('Unarchive');
                }
            },
            error: function(xhr) {
                // Show error and re-enable the button without reloading the page
                const errorMessage = xhr.responseJSON?.error || "Failed to unarchive item";
                showNotification(errorMessage, "error");
                $('#unarchive-confirmation-modal button.btn-primary').prop('disabled', false).text('Unarchive');
            },
            complete: function() {
                // Clear the itemToUnarchive reference only if no error
                if (!$('#unarchive-confirmation-modal button.btn-primary').prop('disabled')) {
                    window.itemToUnarchive = null;
                }
            },
        });
    } else if (window.state.versionToUnarchive) {
        // This is a version unarchive
        confirmUnarchiveVersion();
    }
}

// For PDF.js viewer iframe to window communication
window.addEventListener('message', function(e) {
    // Handle messages from PDF.js viewer iframe if needed
    if (e.data && e.data.type === 'pdf_loaded') {
        console.log('PDF loaded successfully in viewer');
    }
});

/**
 * Fetch and display document version history
 * @param {string} documentId - The ID of the document to fetch versions for
 */
function showVersionHistory(documentId) {
    // Clear previous content
    $('#version-history-table-body').empty();
    
    // Show loading spinner, hide content and errors
    $('#version-history-loading').removeClass('d-none');
    $('#version-history-content').addClass('d-none');
    $('#version-history-error').addClass('d-none');
    
    // Set modal title with loading state
    $('#versionHistoryModalLabel').text('Loading Document Version History...');
    
    // Open the modal
    const modal = new bootstrap.Modal("#version-history-modal");
    modal.show();
    
    // Fetch version history data
    $.ajax({
        url: `/dataroom/document/${documentId}/versions/`,
        method: 'GET',
        success: function(data) {
            if (data.versions && data.versions.length > 0) {
                // Update modal title with document name
                $('#versionHistoryModalLabel').text(`Version History: ${data.document_name || 'Document'}`);
                
                // Populate the table
                const tableBody = $('#version-history-table-body');
                data.versions.forEach(function(version) {
                    try {
                        const rowHtml = `
                            <tr class="${version.archived ? 'bg-light' : ''}">
                                <td>v${version.version_number}</td>
                                <td>${formatDate(version.upload_timestamp)}</td>
                                <td>${formatFileSize(version.size)}</td>
                                <td>${version.uploaded_by_name || (version.uploaded_by ? `User #${version.uploaded_by}` : 'Unknown user')}</td>
                                <td>
                                    ${version.is_current ? 
                                        '<span class="badge bg-success">Current</span>' : 
                                        ''}
                                    ${version.archived ? 
                                        '<span class="badge bg-secondary">Archived</span>' : 
                                        '<span class="badge bg-primary">Active</span>'}
                                </td>
                                <td class="text-center">
                                    <div class="d-flex justify-content-center gap-2">
                                        <a href="/dataroom/version/${version.id}/download/" class="btn btn-sm btn-outline-primary rounded-pill" data-bs-toggle="tooltip" title="Download">
                                            <i class="bi bi-download"></i>
                                        </a>
                                        ${version.archived ? 
                                            `<button type="button" class="btn btn-sm btn-outline-success rounded-pill unarchive-version-trigger" data-version-id="${version.id}" data-bs-toggle="tooltip" title="Unarchive Version">
                                                <i class="bi bi-arrow-return-left"></i>
                                            </button>` : 
                                            ''}
                                    </div>
                                </td>
                            </tr>
                        `;
                        tableBody.append(rowHtml);
                    } catch (err) {
                        console.error("Error rendering version row:", err, version);
                    }
                });
                
                // Initialize tooltips for newly added buttons
                const tooltipTriggerList = [].slice.call(document.querySelectorAll('#version-history-modal [data-bs-toggle="tooltip"]'));
                tooltipTriggerList.map(function(tooltipTriggerEl) {
                    return new bootstrap.Tooltip(tooltipTriggerEl);
                });
                
                // Add listeners for unarchive buttons in the modal
                $('#version-history-modal .unarchive-version-trigger').on('click', function() {
                    try {
                        const versionId = $(this).data('version-id');
                        // Close the history modal
                        bootstrap.Modal.getInstance(document.getElementById('version-history-modal')).hide();
                        // Show unarchive confirmation
                        showUnarchiveVersionConfirmation(versionId);
                    } catch (err) {
                        console.error("Error handling unarchive action:", err);
                        showNotification("An error occurred. Please try again.", "error");
                    }
                });
                
                // Show content, hide loading
                $('#version-history-loading').addClass('d-none');
                $('#version-history-content').removeClass('d-none');
            } else {
                // No versions or error
                showVersionHistoryError('No version history available for this document.');
            }
        },
        error: function(xhr) {
            // Handle error
            const errorMessage = xhr.responseJSON?.error || 'Failed to load version history. Please try again later.';
            showVersionHistoryError(errorMessage);
            console.error("Version history error:", xhr);
        }
    });
}

/**
 * Show error message in the version history modal
 * @param {string} message - Error message to display
 */
function showVersionHistoryError(message) {
    $('#version-history-loading').addClass('d-none');
    $('#version-history-content').addClass('d-none');
    $('#version-history-error-message').text(message);
    $('#version-history-error').removeClass('d-none');
    $('#versionHistoryModalLabel').text('Version History');
}

/**
 * Format date for display
 * @param {string} dateStr - ISO date string
 * @returns {string} Formatted date
 */
function formatDate(dateStr) {
    try {
        if (!dateStr) return 'Unknown date';
        
        const date = new Date(dateStr);
        if (isNaN(date.getTime())) return 'Invalid date';
        
        return date.toLocaleDateString('en-US', {
            year: 'numeric',
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        });
    } catch (err) {
        console.error("Error formatting date:", err, dateStr);
        return 'Date error';
    }
}

/**
 * Format file size for display
 * @param {number} bytes - Size in bytes
 * @returns {string} Formatted size
 */
function formatFileSize(bytes) {
    if (bytes === 0 || bytes === null || bytes === undefined) return 'Unknown size';
    
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

/**
 * Initialize file search functionality for archived files
 */
function initializeArchivedFileSearch($search) {
    if (!$search.length) {
        console.error('Search input not found');
        return;
    }

    const $clearBtn = $search.siblings('.clear-search');
    const $table = $($search.data('search-target'));
    const isRecursive = $search.data('search-recursive') === true;
    const viewMode = $search.data('view-mode') || 'folder';
    
    if (!$table.length) {
        console.error('Target table not found:', $search.data('search-target'));
        return;
    }

    function performArchivedSearch() {
        const searchText = $search.val().toLowerCase().trim();
        let hasResults = false;
        
        // Show/hide clear button
        $clearBtn.toggleClass('d-none', !searchText);
        
        // Remove any existing empty state first
        $table.find('.empty-state').remove();

        // If search is empty, reload the original table content
        if (!searchText) {
            window.location.reload();
            return;
        }

        if (isRecursive && searchText.length >= 2) {
            // Perform server-side search for recursive results
            $.get(`/dataroom/search-archived/?q=${encodeURIComponent(searchText)}`)
                .done(function(data) {
                    if (data.error) {
                        console.error(data.error);
                        showNotification(data.error, "error");
                        return;
                    }

                    // Clear existing table content
                    const $tbody = $table.find('tbody');
                    $tbody.empty();

                    if (data.results.length > 0) {
                        data.results.forEach(function(item) {
                            const rowHtml = `
                                <tr style="height: 60px;" ${!item.is_folder ? `ondblclick="window.open('/dataroom/document/${item.id}/preview/', '_blank')" style="cursor: pointer;"` : ''}>
                                    <td class="ps-4">
                                        <div class="d-flex align-items-center">
                                            ${item.is_folder ? `
                                                <div class="rounded-circle bg-light d-flex align-items-center justify-content-center me-3" style="width: 40px; height: 40px; min-width: 40px;">
                                                    <i class="bi bi-folder-fill" style="font-size: 18px;"></i>
                                                </div>
                                            ` : `
                                                <div class="rounded-circle bg-light d-flex align-items-center justify-content-center me-3" style="width: 40px; height: 40px; min-width: 40px;">
                                                    <i class="bi ${item.icon_class}" style="font-size: 18px;"></i>
                                                </div>
                                            `}
                                            <div>
                                                ${item.is_folder ? `
                                                    <a href="/dataroom/archived/?view=${viewMode}&folder=${item.id}" class="text-decoration-none">
                                                        <span class="fw-medium text-dark">${item.name}</span>
                                                    </a>
                                                ` : `
                                                    <span class="fw-medium text-dark">${item.name}</span>
                                                `}
                                                ${item.is_favorite ? '<i class="bi bi-star-fill text-warning ms-2"></i>' : ''}
                                                <div class="small text-muted">
                                                    ${item.is_folder ? 'Folder' : (item.type || 'Unknown Type')}
                                                </div>
                                                <div class="small text-primary">
                                                    <i class="bi bi-folder me-1"></i>${item.path}
                                                </div>
                                            </div>
                                        </div>
                                    </td>
                                    ${viewMode === 'flat' ? `
                                        <td>
                                            ${item.parent_folder_name ? `
                                                <span class="text-muted">
                                                    ${item.parent_folder_name}
                                                    ${item.parent_folder_archived ? '<span class="badge bg-warning text-dark ms-1" title="Parent folder is archived">Archived Parent</span>' : ''}
                                                </span>
                                            ` : '<span class="text-muted">Root</span>'}
                                        </td>
                                    ` : ''}
                                    <td>
                                        ${item.is_folder ? '-' : formatFileSize(item.size)}
                                    </td>
                                    <td>
                                        ${!item.is_folder && item.version ? `v${item.version}` : '-'}
                                    </td>
                                    <td>
                                        <span class="text-muted" title="${item.last_modified ? new Date(item.last_modified).toLocaleString() : 'Unknown'}">
                                            ${item.last_modified ? formatTimeAgo(item.last_modified) : 'Unknown'} ago
                                        </span>
                                    </td>
                                    <td>${item.owner}</td>
                                    <td class="text-end pe-4">
                                        <div class="btn-group">
                                            ${item.is_folder ? `
                                                <a href="/dataroom/archived/?view=${viewMode}&folder=${item.id}"
                                                   class="btn btn-light d-flex align-items-center justify-content-center"
                                                   data-bs-toggle="tooltip"
                                                   title="Open Folder"
                                                   style="width: 32px; height: 32px;">
                                                    <i class="bi bi-folder2-open" style="font-size: 14px;"></i>
                                                </a>
                                            ` : `
                                                <a href="/dataroom/document/${item.id}/preview/"
                                                   class="btn btn-light d-flex align-items-center justify-content-center"
                                                   data-bs-toggle="tooltip"
                                                   title="View Details"
                                                   style="width: 32px; height: 32px;">
                                                    <i class="bi bi-box-arrow-up-right" style="font-size: 14px;"></i>
                                                </a>
                                                <button type="button" class="btn btn-light ms-1 d-flex align-items-center justify-content-center view-history-btn" 
                                                        style="width: 32px; height: 32px;" 
                                                        data-document-id="${item.id}" 
                                                        data-bs-toggle="tooltip" 
                                                        title="View Version History">
                                                    <i class="bi bi-clock-history" style="font-size: 14px;"></i>
                                                </button>
                                            `}
                                            <button type="button" 
                                                    class="btn btn-light ms-1 d-flex align-items-center justify-content-center unarchive-trigger" 
                                                    style="width: 32px; height: 32px;" 
                                                    data-item-id="${item.id}" 
                                                    data-is-folder="${item.is_folder ? 'true' : 'false'}"
                                                    data-bs-toggle="tooltip" 
                                                    title="Unarchive">
                                                <i class="bi bi-archive" style="font-size: 16px;"></i>
                                            </button>
                                        </div>
                                    </td>
                                </tr>
                            `;
                            $tbody.append(rowHtml);
                        });

                        // Re-initialize tooltips for search results
                        const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
                        tooltipTriggerList.map(function(tooltipTriggerEl) {
                            return new bootstrap.Tooltip(tooltipTriggerEl);
                        });

                        // Re-attach event handlers for search results
                        $('.unarchive-trigger').off('click').on('click', function() {
                            const itemId = $(this).data('item-id');
                            showUnarchiveConfirmation(itemId);
                        });

                        $('.view-history-btn').off('click').on('click', function() {
                            const documentId = $(this).data('document-id');
                            showVersionHistory(documentId);
                        });

                        hasResults = true;
                    } else {
                        // Show no results message
                        const colCount = viewMode === 'flat' ? 7 : 6;
                        $tbody.html(`
                            <tr class="empty-state">
                                <td colspan="${colCount}" class="text-center py-5">
                                    <div class="text-muted">
                                        <i class="bi bi-search fs-1 d-block mb-3"></i>
                                        <p class="mb-0">No archived items found matching "${searchText}"</p>
                                        <p class="small">Try searching with different keywords</p>
                                    </div>
                                </td>
                            </tr>
                        `);
                    }
                })
                .fail(function(xhr) {
                    console.error('Search failed:', xhr);
                    showNotification('Search failed. Please try again.', "error");
                });
        } else if (searchText.length >= 2) {
            // Local search for short queries
            $table.find('tbody tr:not(.empty-state)').each(function() {
                const $row = $(this);
                const fileName = $row.find('.fw-medium.text-dark').text().toLowerCase();
                const parentFolderCol = viewMode === 'flat' ? 2 : null;
                const parentFolder = parentFolderCol ? $row.find(`td:nth-child(${parentFolderCol})`).text().toLowerCase() : '';
                const fileType = $row.find('.small.text-muted').text().toLowerCase();
                const sizeCol = viewMode === 'flat' ? 3 : 2;
                const modifiedCol = viewMode === 'flat' ? 5 : 4;
                const ownerCol = viewMode === 'flat' ? 6 : 5;
                const size = $row.find(`td:nth-child(${sizeCol})`).text().toLowerCase();
                const modified = $row.find(`td:nth-child(${modifiedCol})`).text().toLowerCase();
                const owner = $row.find(`td:nth-child(${ownerCol})`).text().toLowerCase();
                
                if (fileName.includes(searchText) || 
                    parentFolder.includes(searchText) ||
                    fileType.includes(searchText) ||
                    size.includes(searchText) ||
                    modified.includes(searchText) ||
                    owner.includes(searchText)) {
                    $row.show();
                    hasResults = true;
                } else {
                    $row.hide();
                }
            });

            // Show no results message if no matches found
            if (!hasResults) {
                const colCount = viewMode === 'flat' ? 7 : 6;
                $table.find('tbody').append(`
                    <tr class="empty-state">
                        <td colspan="${colCount}" class="text-center py-5">
                            <div class="text-muted">
                                <i class="bi bi-search fs-1 d-block mb-3"></i>
                                <p class="mb-0">No archived items found matching "${searchText}"</p>
                                <p class="small">Try searching with different keywords</p>
                            </div>
                        </td>
                    </tr>
                `);
            }
        }
    }

    // Clear search handler
    $clearBtn.on('click', function() {
        $search.val('');
        $clearBtn.addClass('d-none');
        window.location.reload();
    });

    // Search input handler with debouncing
    let searchTimeout;
    $search.on('input', function() {
        clearTimeout(searchTimeout);
        searchTimeout = setTimeout(performArchivedSearch, 300);
    });

    // Enter key handler
    $search.on('keypress', function(e) {
        if (e.which === 13) {
            e.preventDefault();
            clearTimeout(searchTimeout);
            performArchivedSearch();
        }
    });
}

/**
 * Format time ago for display
 * @param {string} dateStr - ISO date string
 * @returns {string} Formatted time ago
 */
function formatTimeAgo(dateStr) {
    try {
        if (!dateStr) return 'Unknown time';
        
        const date = new Date(dateStr);
        if (isNaN(date.getTime())) return 'Invalid time';
        
        const now = new Date();
        const diffMs = now - date;
        const diffSeconds = Math.floor(diffMs / 1000);
        const diffMinutes = Math.floor(diffSeconds / 60);
        const diffHours = Math.floor(diffMinutes / 60);
        const diffDays = Math.floor(diffHours / 24);
        
        if (diffDays > 0) {
            return `${diffDays} day${diffDays !== 1 ? 's' : ''}`;
        } else if (diffHours > 0) {
            return `${diffHours} hour${diffHours !== 1 ? 's' : ''}`;
        } else if (diffMinutes > 0) {
            return `${diffMinutes} minute${diffMinutes !== 1 ? 's' : ''}`;
        } else {
            return 'just now';
        }
    } catch (err) {
        console.error("Error formatting time ago:", err, dateStr);
        return 'Time error';
    }
}

// Document ready handler - initialize everything
$(document).ready(function() {
    // Initialize tooltips
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.map(function (tooltipTriggerEl) {
        return new bootstrap.Tooltip(tooltipTriggerEl);
    });

    // Initialize file search functionality
    const $searchInput = $('.file-search');
    if ($searchInput.length) {
        initializeArchivedFileSearch($searchInput);
    }

    // Document Preview Handler
    $('.document-preview-link').on('click', function(e) {
        e.preventDefault();
        handleDocumentPreview($(this).attr('href'));
    });

    // Regular Document/Folder Unarchive
    $('.unarchive-trigger').on('click', function() {
        const itemId = $(this).data('item-id');
        showUnarchiveConfirmation(itemId);
    });

    // Document Version Unarchive
    $('.unarchive-version-trigger').on('click', function() {
        const versionId = $(this).data('version-id');
        showUnarchiveVersionConfirmation(versionId);
    });

    // View Version History
    $('.view-history-btn').on('click', function() {
        const documentId = $(this).data('document-id');
        showVersionHistory(documentId);
    });

    // Attach any common handlers from shared.js if needed
    if (typeof window.downloadDocument === 'function') {
        $('.download-document-btn').on('click', function() {
            const documentId = $(this).data('document-id');
            window.downloadDocument(documentId);
        });
    }

    console.log("Archived files page initialized successfully");
}); 