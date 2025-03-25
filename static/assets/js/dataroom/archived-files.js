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
    searchTimeout: null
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
    const modal = new bootstrap.Modal("#unarchive-confirmation-modal");
    modal.show();
}

/**
 * Handle PDF viewer opening
 * @param {Event} e - The click event
 * @param {string} url - The URL of the document to view
 * @returns {boolean} - Whether to continue with default link behavior
 */
function handleDocumentPreview(e, url) {
    // Check if this is a PDF file (based on URL)
    const isPdf = url.includes('/document/') && 
                  (url.toLowerCase().includes('.pdf') || 
                   url.includes('content-type=application%2Fpdf'));
    
    if (isPdf) {
        e.preventDefault();
        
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
    return true;
}

/**
 * Confirm unarchive action and send request to server
 */
function confirmUnarchive() {
    if (!window.itemToUnarchive) return;

    // Disable the unarchive button to prevent multiple submissions
    $('#unarchive-confirmation-modal button.btn-primary').prop('disabled', true).html('<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> Processing...');

    $.ajax({
        url: `/dataroom/document/${window.itemToUnarchive}/unarchive/`,
        method: "POST",
        headers: {
            "X-CSRFToken": getCookie("csrftoken"),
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
            
            // Only close the modal if we explicitly need to, but keep it open on errors
            // so users can try again
        },
        complete: function() {
            // Clear the itemToUnarchive reference only if no error
            if (!$('#unarchive-confirmation-modal button.btn-primary').prop('disabled')) {
                window.itemToUnarchive = null;
            }
        },
    });
}

// For PDF.js viewer iframe to window communication
window.addEventListener('message', function(e) {
    // Handle messages from PDF.js viewer iframe if needed
    if (e.data && e.data.type === 'pdf_loaded') {
        console.log('PDF loaded successfully in viewer');
    }
});

// Document ready handler - initialize everything
$(function() {
    // Initialize tooltips
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    const tooltipList = tooltipTriggerList.map(function (tooltipTriggerEl) {
        return new bootstrap.Tooltip(tooltipTriggerEl);
    });
    
    // Initialize unarchive triggers
    $(".unarchive-trigger").on("click", function(e) {
        e.preventDefault();
        const itemId = $(this).data("item-id");
        showUnarchiveConfirmation(itemId);
    });
    
    // Attach any common handlers from shared.js if needed
    if (typeof window.downloadDocument === 'function') {
        $('.download-document-btn').on('click', function() {
            const documentId = $(this).data('document-id');
            window.downloadDocument(documentId);
        });
    }
    
    // Override document preview links
    $(document).on('click', '.document-preview-link', function(e) {
        const url = $(this).attr('href');
        return handleDocumentPreview(e, url);
    });
    
    console.log("Archived files page initialized successfully");
}); 