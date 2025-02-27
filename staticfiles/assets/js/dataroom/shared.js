let currentDocumentId = null;

window.showDocumentReview = function(documentId, documentName) {
    currentDocumentId = documentId;
    const modal = new bootstrap.Modal('#document-review-modal');
    
    // Update modal title
    $('.document-name').text(documentName);
    
    // Show modal
    modal.show();
    
    // Load document details
    $.get(`/dataroom/document/${documentId}/details/`)
        .done(function(data) {
            $('.version-number').text(data.version);
            $('.last-modified').text(new Date(data.last_modified).toLocaleString());
            
            // Load document preview based on type
            loadDocumentPreview(data.preview_url, data.document_type);
        })
        .fail(function() {
            showNotification('Failed to load document details');
        });
};

function loadDocumentPreview(previewUrl, documentType) {
    const container = $('.document-preview-container');
    
    if (!previewUrl) {
        container.html('<div class="d-flex align-items-center justify-content-center h-100"><p class="text-muted">Preview not available</p></div>');
        return;
    }

    if (documentType.startsWith('image/')) {
        container.html(`<img src="${previewUrl}" class="img-fluid" alt="Document preview">`);
    } else if (documentType === 'application/pdf') {
        container.html(`<iframe src="${previewUrl}" width="100%" height="100%" frameborder="0"></iframe>`);
    } else {
        container.html('<div class="d-flex align-items-center justify-content-center h-100"><p class="text-muted">Preview not available for this file type</p></div>');
    }
}

function downloadCurrentDocument() {
    if (currentDocumentId) {
        downloadDocument(currentDocumentId);
    }
}

function downloadDocument(documentId) {
    $.get(`/dataroom/document/${documentId}/download/`)
        .done(function(data) {
            window.location.href = data.download_url;
        })
        .fail(function() {
            showNotification('Failed to download document');
        });
}

function showNotification(message, type = 'error') {
    const toast = $('#notification-toast');
    const toastBody = toast.find('.toast-body');
    const icon = toastBody.find('i');
    
    // Update toast content
    toastBody.find('#toast-message').text(message);
    
    // Update icon and color based on type
    if (type === 'success') {
        icon.removeClass('bi-exclamation-circle text-danger')
            .addClass('bi-check-circle text-success');
    } else {
        icon.removeClass('bi-check-circle text-success')
            .addClass('bi-exclamation-circle text-danger');
    }
    
    // Show the toast
    const bsToast = new bootstrap.Toast(toast);
    bsToast.show();
}

// Handle invitation acceptance/rejection
function acceptInvitation(documentId) {
    $.ajax({
        url: `/dataroom/document/${documentId}/accept-invitation/`,
        method: 'POST',
        headers: {
            'X-CSRFToken': getCookie('csrftoken')
        },
        success: function(response) {
            showNotification('Invitation accepted successfully', 'success');
            // Reload the page to show updated status
            window.location.reload();
        },
        error: function() {
            showNotification('Failed to accept invitation');
        }
    });
}

function rejectInvitation(documentId) {
    $.ajax({
        url: `/dataroom/document/${documentId}/reject-invitation/`,
        method: 'POST',
        headers: {
            'X-CSRFToken': getCookie('csrftoken')
        },
        success: function(response) {
            showNotification('Invitation rejected', 'success');
            // Reload the page to remove the rejected document
            window.location.reload();
        },
        error: function() {
            showNotification('Failed to reject invitation');
        }
    });
}

// Handle document sharing
function showShareModal(documentId, documentName) {
    currentDocumentId = documentId;
    const modal = new bootstrap.Modal('#share-document-modal');
    
    // Reset form
    $('#share-email').val('');
    $('input[type="checkbox"]').not('#can-view').prop('checked', false);
    
    // Update modal title to include document name
    $('#share-document-modal-label').html(`
        <i class="bi bi-share me-2"></i>
        Share "${documentName}"
    `);
    
    modal.show();
}

function shareDocument() {
    const email = $('#share-email').val().trim();
    if (!email) {
        showNotification('Please enter an email address');
        return;
    }

    const permissions = {
        email: email,
        can_download: $('#can-download').is(':checked'),
        can_print: $('#can-print').is(':checked'),
        can_edit: $('#can-edit').is(':checked'),
        can_share: $('#can-share').is(':checked'),
        can_screenshot: $('#can-screenshot').is(':checked')
    };

    $.ajax({
        url: `/dataroom/document/${currentDocumentId}/share/`,
        method: 'POST',
        headers: {
            'X-CSRFToken': getCookie('csrftoken'),
            'Content-Type': 'application/json'
        },
        data: JSON.stringify(permissions),
        success: function(response) {
            const message = response.is_new_user 
                ? 'Document shared successfully. An invitation has been sent to the user.'
                : 'Document shared successfully. The user has been notified.';
            showNotification(message, 'success');
            const modal = bootstrap.Modal.getInstance('#share-document-modal');
            if (modal) modal.hide();
        },
        error: function(xhr) {
            const message = xhr.responseJSON?.error || 'Failed to share document';
            showNotification(message);
        }
    });
}

// Handle document favorites
function toggleFavorite(documentId) {
    $.ajax({
        url: `/dataroom/document/${documentId}/toggle-favorite/`,
        method: 'POST',
        headers: {
            'X-CSRFToken': getCookie('csrftoken')
        },
        success: function(response) {
            const btn = $(`.favorite-btn[data-document-id="${documentId}"]`);
            const icon = btn.find('i');
            
            if (response.is_favorite) {
                icon.removeClass('bi-star').addClass('bi-star-fill text-warning');
                btn.attr('title', 'Remove from favorites');
            } else {
                icon.removeClass('bi-star-fill text-warning').addClass('bi-star');
                btn.attr('title', 'Add to favorites');
            }
            
            // Reinitialize tooltips
            $('[data-bs-toggle="tooltip"]').tooltip();
        },
        error: function() {
            showNotification('Failed to update favorite status');
        }
    });
}

// Helper function to get CSRF token from cookies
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

// Initialize tooltips when document is ready
$(function() {
    $('[data-bs-toggle="tooltip"]').tooltip();
}); 