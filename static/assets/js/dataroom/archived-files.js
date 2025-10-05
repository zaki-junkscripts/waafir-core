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
 * Show unarchive confirmation modal
 * @param {string|number} itemId - ID of the item to unarchive
 */
function showUnarchiveConfirmation(itemId) {
    window.itemToUnarchive = itemId;
    window.state.versionToUnarchive = null;
    
    // Update modal title and content
    $("#unarchiveConfirmationModalLabel").text("Unarchive Item");
    $(".modal-body p:first").text("Are you sure you want to unarchive this item? It will be restored to its original location in the dataroom.");
    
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
                    
                    // Remove the row from the archived list instead of reloading
                    const row = $(`.file-list-table tbody tr`).filter(function(){
                        return $(this).find('button[onclick*="showUnarchiveConfirmation"]').attr('onclick').includes(window.itemToUnarchive);
                    }).first();
                    
                    if (row.length) {
                        row.fadeOut(300, function() {
                            $(this).remove();
                        });
                    }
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

// showVersionHistory function removed - now handled by version_history.html modal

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

}); 