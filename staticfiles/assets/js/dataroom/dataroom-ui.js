// // Notification function
// function showNotification(message, type = 'error') {
//     const toast = $('#notification-toast');
//     const toastBody = toast.find('.toast-body');
//     const icon = toastBody.find('i');
    
//     // Update toast content
//     toastBody.find('#toast-message').text(message);
    
//     // Update icon and color based on type
//     if (type === 'success') {
//         icon.removeClass('bi-exclamation-circle text-danger')
//             .addClass('bi-check-circle text-success');
//     } else {
//         icon.removeClass('bi-check-circle text-success')
//             .addClass('bi-exclamation-circle text-danger');
//     }
    
//     // Show the toast
//     const bsToast = new bootstrap.Toast(toast);
//     bsToast.show();
// }

// let currentDocumentId = null;

// window.showDocumentReview = function(documentId, documentName) {
//     currentDocumentId = documentId;
//     const modal = new bootstrap.Modal('#document-review-modal');
    
//     // Update modal title
//     $('.document-name').text(documentName);
    
//     // Show modal
//     modal.show();
    
//     // Load document details
//     $.get(`/dataroom/document/${documentId}/details/`)
//         .done(function(data) {
//             $('.version-number').text(data.version);
//             $('.last-modified').text(new Date(data.last_modified).toLocaleString());
            
//             // Load document preview based on type
//             loadDocumentPreview(data.preview_url, data.document_type);
//         })
//         .fail(function() {
//             showNotification('Failed to load document details');
//         });
// };

// // Add share functionality
// window.showShareModal = function(documentId, documentName) {
//     currentDocumentId = documentId;
//     const modal = new bootstrap.Modal('#share-document-modal');
    
//     // Reset form
//     $('#share-email').val('');
//     $('input[type="checkbox"]').not('#can-view').prop('checked', false);
    
//     // Update modal title to include document name
//     $('#share-document-modal-label').html(`
//         <i class="bi bi-share me-2"></i>
//         Share "${documentName}"
//     `);
    
//     modal.show();
// };

// window.shareDocument = function() {
//     const email = $('#share-email').val().trim();
//     if (!email) {
//         showNotification('Please enter an email address');
//         return;
//     }

//     const shareButton = $('#share-document-modal .btn-primary');
//     const originalText = shareButton.text();
    
//     // Disable button and show loading state
//     shareButton.prop('disabled', true)
//         .html('<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>Sharing...');

//     const permissions = {
//         email: email,
//         can_download: $('#can-download').is(':checked'),
//         can_print: $('#can-print').is(':checked'),
//         can_edit: $('#can-edit').is(':checked'),
//         can_share: $('#can-share').is(':checked'),
//         can_screenshot: $('#can-screenshot').is(':checked')
//     };

//     $.ajax({
//         url: `/api/documents/${currentDocumentId}/share/`,
//         method: 'POST',
//         headers: {
//             'X-CSRFToken': getCookie('csrftoken'),
//             'Content-Type': 'application/json'
//         },
//         data: JSON.stringify(permissions),
//         success: function(response) {
//             // Close modal first
//             const modal = bootstrap.Modal.getInstance('#share-document-modal');
//             if (modal) modal.hide();
            
//             // Show success message after modal is closed
//             const message = response.is_new_user 
//                 ? 'Document shared successfully. An invitation has been sent to the user.'
//                 : 'Document shared successfully. The user has been notified.';
//             showNotification(message, 'success');
//         },
//         error: function(xhr) {
//             const message = xhr.responseJSON?.error || 'Failed to share document';
//             showNotification(message);
//         },
//         complete: function() {
//             // Reset button state
//             shareButton.prop('disabled', false).html(originalText);
//         }
//     });
// };

// function loadDocumentPreview(previewUrl, documentType) {
//     const container = $('.document-preview-container');
    
//     if (documentType.startsWith('image/')) {
//         // Image preview
//         container.html(`
//             <img src="${previewUrl}" class="img-fluid h-100 w-100" style="object-fit: contain;">
//         `);
//     } else if (documentType === 'application/pdf') {
//         // PDF preview
//         container.html(`
//             <embed src="${previewUrl}" type="application/pdf" width="100%" height="100%">
//         `);
//     } else {
//         // Unsupported format
//         container.html(`
//             <div class="d-flex align-items-center justify-content-center h-100">
//                 <div class="text-center">
//                     <i class="bi bi-file-earmark-x display-1 text-muted mb-3"></i>
//                     <p class="mb-0">Preview not available for this file type</p>
//                     <small class="text-muted">Download the file to view its contents</small>
//                 </div>
//             </div>
//         `);
//     }
// }

// window.downloadCurrentDocument = function() {
//     if (currentDocumentId) {
//         window.location.href = `/dataroom/document/${currentDocumentId}/download/`;
//     }
// };

// // Add rename functionality
// window.showRenameModal = function(itemId, currentName) {
//     $('#rename-item-id').val(itemId);
//     $('#new-name').val(currentName);
//     const modal = new bootstrap.Modal('#rename-modal');
//     modal.show();
// };

// window.renameItem = function() {
//     const itemId = $('#rename-item-id').val();
//     const newName = $('#new-name').val().trim();
    
//     if (!newName) {
//         showNotification('New name is required');
//         return;
//     }
    
//     $.ajax({
//         url: `/dataroom/document/${itemId}/rename/`,
//         method: 'POST',
//         headers: {
//             'X-CSRFToken': getCookie('csrftoken'),
//             'Content-Type': 'application/json'
//         },
//         data: JSON.stringify({ new_name: newName }),
//         success: function(data) {
//             if (data.error) {
//                 showNotification(data.error);
//             } else {
//                 showNotification('Item renamed successfully!', 'success');
//                 setTimeout(() => location.reload(), 1000);
//             }
//         },
//         error: function() {
//             showNotification('Failed to rename item');
//         }
//     });
// }; 