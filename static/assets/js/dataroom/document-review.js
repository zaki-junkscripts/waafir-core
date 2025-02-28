let currentDocumentId = null;

window.showDocumentReview = function(documentId, documentName) {
    currentDocumentId = documentId;
    const modal = new bootstrap.Modal('#document-review-modal');
    
    // Update modal title
    $('.document-name').text(documentName);
    
    // Hide buttons by default
    $('.download-btn').addClass('d-none');
    $('.upload-version-btn').addClass('d-none');
    
    // Show modal
    modal.show();
    
    // Load document details
    $.get(`/dataroom/document/${documentId}/details/`)
        .done(function(data) {
            $('.version-number').text(data.version);
            $('.last-modified').text(new Date(data.last_modified).toLocaleString());
            
            // Show/hide buttons based on permissions
            if (data.permissions) {
                if (data.permissions.can_download) {
                    $('.download-btn').removeClass('d-none');
                }
                if (data.permissions.can_edit) {
                    $('.upload-version-btn').removeClass('d-none');
                }
            }
            
            // Load document preview based on type
            loadDocumentPreview(data.preview_url, data.document_type);
        })
        .fail(function() {
            showNotification('Failed to load document details', 'error');
        });
};

window.downloadCurrentDocument = function() {
    if (currentDocumentId) {
        window.location.href = `/dataroom/document/${currentDocumentId}/download/`;
    }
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