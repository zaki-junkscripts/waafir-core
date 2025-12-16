// Initialize state if it doesn't exist yet
if (!window.state) {
    window.state = {
        currentDocumentId: null,
        currentDocumentName: null,
        versionFileToUpload: null,
        documentPermissions: {},
        currentUserId: null, // Will be set from template
        shareModal: null
    };
}

// Create a reliable global variable to store the file
// This won't be affected by state resets between modal changes
var currentFileToUpload = null;

// Global debugging variables to track file persistence
var DEBUG_FILE_STORAGE = null;
var DEBUG_FILE_NAME = null;
var DEBUG_LAST_ACTION = "";

// Track uploads and errors
var UPLOAD_ATTEMPTS = 0;
var UPLOAD_ERRORS = [];

function storeFileGlobally(file) {
    if (!file) {
        return false;
    }
    
    DEBUG_FILE_STORAGE = file;
    DEBUG_FILE_NAME = file.name;
    
    return true;
}

function downloadCurrentDocument() {
    if (window.state.currentDocumentId) {
        downloadDocument(window.state.currentDocumentId);
    }
}

function downloadDocument(documentId) {
    $.get(`/dataroom/document/${documentId}/download/`)
        .done(function(response) {
            if (response && response.download_url) {
                window.open(response.download_url, '_blank');
            } else {
                showNotification('Download URL not available', 'error');
            }
        })
        .fail(function() {
            showNotification('Failed to get download URL', 'error');
        });
}

// Lightweight modern toast (top-right) keeping the same API
(function initModernToastOnce() {
    if (window.__modernToastReady) return;
    window.__modernToastReady = true;
    const style = document.createElement('style');
    style.id = 'modern-toast-styles';
    style.textContent = `
    .modern-toaster{position:fixed;top:30px;right:16px;z-index:2000;display:flex;flex-direction:column;gap:8px;pointer-events:none}
    .modern-toast{min-width:280px;max-width:420px;display:flex;align-items:flex-start;gap:10px;border-radius:12px;padding:10px 12px;color:#0b1a13;box-shadow:0 8px 24px rgba(16,24,40,.1),0 2px 8px rgba(16,24,40,.06);pointer-events:auto;transform:translateX(16px);opacity:0;transition:transform .2s ease,opacity .2s ease}
    .modern-toast.show{transform:translateX(0);opacity:1}
    .modern-toast.success{background: var(--success-600);}
    .modern-toast.error{background: var(--error-600)}
    .modern-toast.info {background: var(--blue-900) !important;}
    .modern-toast.warning{background: var(--secondary-500)}
    .modern-toast .icon{width:24px;height:24px;display:flex;align-items:center;justify-content:center;border-radius:999px;background:#fff}
    .modern-toast.success .icon{color: var(--success-600)}
    .modern-toast.error .icon{color: var(--error-600, #991b1b)}
    .modern-toast.warning .icon{color: var(--text-light-25)}
    .modern-toast .msg{flex:1;font-family:var(--font-family-primary, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial);font-size:12px;font-weight:500;white-space:normal;word-wrap:break-word;line-height:1.4}
    .modern-toast .close{border:0;background:transparent;color:var(--text-light-25);opacity:.6;cursor:pointer;padding:4px;border-radius:8px}
    .modern-toast .close:hover{opacity:1;background:rgba(0,0,0,.05)}
    `;
    document.head.appendChild(style);
    const container = document.createElement('div');
    container.className = 'modern-toaster';
    container.id = 'modern-toaster';
    document.body.appendChild(container);
})();

function showNotification(message, type = 'error') {
    const container = document.getElementById('modern-toaster');
    if (!container) return; // safety
    const toast = document.createElement('div');
    toast.className = `modern-toast ${type}`;
    const icon = document.createElement('div');
    icon.className = 'icon';
    icon.innerHTML = type === 'success' ? '<i class="bi bi-check-lg"></i>' : type === 'warning' ? '<i class="bi bi-exclamation-lg"></i>' : '<i class="bi bi-x-lg"></i>';
    const msg = document.createElement('div');
    msg.className = 'msg text-s';
    msg.style.color = 'var(--text-light-25)';
    msg.innerHTML = String(message || '').replace(/\n/g,'<br>');
    const close = document.createElement('button');
    close.className = 'close';
    close.style.color = 'var(--text-light-25)';
    close.setAttribute('aria-label','Close');
    close.innerHTML = '<i class="bi bi-x"></i>';
    close.onclick = () => {
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 200);
    };
    toast.appendChild(icon);
    toast.appendChild(msg);
    toast.appendChild(close);
    container.appendChild(toast);
    // trigger animation
    requestAnimationFrame(() => toast.classList.add('show'));
    // auto-hide after delay
    const delayMs = 5000;
    setTimeout(() => close.click(), delayMs);
}

// Convenience functions for success and error toasts
function showSuccessToast(message) {
    showNotification(message, 'success');
}

function showErrorToast(message) {
    showNotification(message, 'error');
}

// Global CSRF error handler - automatically reloads page on CSRF failures
(function setupCSRFErrorHandler() {
    if (window.__csrfHandlerSetup) return;
    window.__csrfHandlerSetup = true;
    
    // Handle jQuery AJAX errors
    if (typeof $ !== 'undefined' && $.ajaxSetup) {
        $(document).ajaxError(function(event, xhr, settings, thrownError) {
            // Check if it's a 403 CSRF error
            if (xhr.status === 403) {
                try {
                    const response = JSON.parse(xhr.responseText);
                    if (response.reload === true) {
                        console.log('CSRF token expired. Reloading page...');
                        window.location.reload();
                        return;
                    }
                } catch (e) {
                    // If response is not JSON, check if it's HTML with reload script
                    if (xhr.responseText && xhr.responseText.includes('Refreshing...')) {
                        // The HTML response will handle the reload
                        return;
                    }
                }
            }
        });
    }
    
    // Handle fetch API errors globally
    const originalFetch = window.fetch;
    window.fetch = function(...args) {
        return originalFetch.apply(this, args)
            .then(response => {
                // Check for 403 CSRF errors
                if (response.status === 403) {
                    // Try to parse JSON response
                    return response.clone().json()
                        .then(data => {
                            if (data.reload === true) {
                                console.log('CSRF token expired. Reloading page...');
                                window.location.reload();
                                return response; // Return original response
                            }
                            return response;
                        })
                        .catch(() => {
                            // If not JSON, check if it's HTML
                            return response.clone().text().then(text => {
                                if (text.includes('Refreshing...')) {
                                    // The HTML response will handle the reload
                                    return response;
                                }
                                return response;
                            });
                        });
                }
                return response;
            });
    };
})();

// Handle invitation acceptance/rejection
function acceptInvitation(documentId) {
    $.ajax({
        url: `/dataroom/document/${documentId}/accept-invitation/`,
        method: 'POST',
        headers: {
            'X-CSRFToken': getCookie('csrftoken')
        },
        success: function(data) {
            showNotification('Invitation accepted successfully', 'success');
            setTimeout(() => location.reload(), 1000);
        },
        error: function() {
            showNotification('Failed to accept invitation', 'error');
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
        success: function(data) {
            showNotification('Invitation rejected successfully', 'success');
            setTimeout(() => location.reload(), 1000);
        },
        error: function() {
            showNotification('Failed to reject invitation', 'error');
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
            const iconI = btn.find('i');
            const iconImg = btn.find('img');

            // Update icon based on element type (<i> or <img>)
            if (iconImg.length) {
                const filled = '/static/assets/images/new-icons/star-filled.svg';
                const empty = '/static/assets/images/new-icons/star-black.svg';
                iconImg.attr('src', response.is_favorite ? filled : empty);
                iconImg.attr('alt', response.is_favorite ? 'Remove from favorites' : 'Add to favorites');
            } else if (iconI.length) {
                if (response.is_favorite) {
                    iconI.removeClass('bi-star').addClass('bi-star-fill text-warning');
                } else {
                    iconI.removeClass('bi-star-fill text-warning').addClass('bi-star');
                }
            }

            // Update tooltip title immediately
            const newTitle = response.is_favorite ? 'Remove from favorites' : 'Add to favorites';
            btn.attr('title', newTitle).attr('data-bs-original-title', newTitle);

            // Refresh tooltip instance (Bootstrap 5)
            try {
                if (window.bootstrap && bootstrap.Tooltip) {
                    const instance = bootstrap.Tooltip.getInstance(btn[0]);
                    if (instance) instance.dispose();
                    new bootstrap.Tooltip(btn[0]);
                } else if ($.fn.tooltip) {
                    // Fallback if jQuery plugin is present
                    btn.tooltip('dispose').tooltip();
                }
            } catch (e) {
                // no-op if tooltip library not available
            }
        },
        error: function() {
            showNotification('Failed to update favorite status');
        }
    });
}

// Initialize tooltips when document is ready
$(function() {
    $('[data-bs-toggle="tooltip"]').tooltip();
});

// Handle document actions
window.printDocument = function(documentId) {
    // First check if we have print permission
    $.get(`/dataroom/document/${documentId}/check-print-permission/`)
        .done(function(data) {
            // Show document review modal first
            showDocumentReview(documentId, data.document_name);
            
            // Get the preview container
            const previewContainer = $('.document-preview-container');
            
            // Add loading indicator without clearing existing content
            const loadingIndicator = $('<div class="position-absolute w-100 h-100 d-flex align-items-center justify-content-center bg-white bg-opacity-75" style="top: 0; left: 0; z-index: 1000;"><div class="text-center"><div class="spinner-border text-primary" role="status"></div><p class="mt-2">Loading document for printing...</p></div></div>');
            previewContainer.append(loadingIndicator);

            // Load document details to get preview URL and document type
            $.get(`/dataroom/document/${documentId}/details/`)
                .done(function(documentData) {
                    if (!documentData.preview_url) {
                        loadingIndicator.remove();
                        showNotification('Document preview not available for printing');
                        return;
                    }

                    // Function to handle print after document is loaded
                    const triggerPrint = () => {
                        loadingIndicator.remove();
                        setTimeout(() => {
                            window.print();
                        }, 500);
                    };

                    // Check if preview is already loaded
                    const existingPreview = previewContainer.find('iframe, img');
                    if (existingPreview.length > 0) {
                        // Preview already exists, just trigger print
                        triggerPrint();
                        return;
                    }

                    if (documentData.document_type.startsWith('image/')) {
                        // For images
                        const img = $('<img>', {
                            src: documentData.preview_url,
                            class: 'img-fluid',
                            alt: 'Document preview'
                        });
                        previewContainer.append(img);
                        
                        if (img[0].complete) {
                            triggerPrint();
                        } else {
                            img.on('load', triggerPrint);
                        }
                    } else if (documentData.document_type === 'application/pdf') {
                        // For PDFs
                        const iframe = $('<iframe>', {
                            src: documentData.preview_url,
                            style: 'width: 100%; height: 500px; border: none;'
                        });
                        previewContainer.append(iframe);
                        
                        iframe.on('load', function() {
                            if (this.contentDocument?.readyState === 'complete') {
                                triggerPrint();
                            }
                        });
                    } else {
                        // For other document types that might be previewable
                        if (documentData.watermarked_url) {
                            const iframe = $('<iframe>', {
                                src: documentData.watermarked_url,
                                style: 'width: 100%; height: 500px; border: none;'
                            });
                            previewContainer.append(iframe);
                            
                            iframe.on('load', function() {
                                triggerPrint();
                            });
                        } else {
                            loadingIndicator.remove();
                            showNotification('Document preview not available for this file type');
                            setTimeout(() => {
                                window.print();
                            }, 500);
                        }
                    }
                })
                .fail(function() {
                    loadingIndicator.remove();
                    showNotification('Failed to load document details');
                });
        })
        .fail(function(xhr) {
            const errorMessage = xhr.responseJSON?.error || 'Failed to check print permissions';
            showNotification(errorMessage, 'error');
        });
};

window.showShareModal = function(documentId, documentName) {
    // First fetch document details to get permissions
    $.get(`/dataroom/document/${documentId}/details/`)
        .done(function(details) {
            // Compare IDs as strings to avoid type issues
            const isOwner = String(details.owner_id) === String(window.state.currentUserId);
            
            // Set permissions with defaults if not provided
            const permissions = {
                can_edit: details.can_edit || false,
                can_download: details.can_download || false,
                can_share: details.can_share || false,
                can_print: details.can_print || false,
                is_owner: isOwner
            };
            window.state.documentPermissions = permissions;
            
            // Check permissions after we have them
            const canShare = permissions.can_share;
            const isOwnerPerm = permissions.is_owner;
            
            if (!canShare && !isOwnerPerm) {
                const reason = !canShare ? "share permission denied" : "not the owner";
                showNotification(`You don't have permission to share this document (${reason})`, "error");
                return;
            }
            
            window.state.currentDocumentId = documentId;
            window.state.currentDocumentName = documentName;
            
            // Set the document ID in the hidden input
            $('#share-document-id').val(documentId);
            
            // Update modal title and document name
            $('.document-name').text(documentName);
            
            // Clear previous inputs
            $('#share-email').val('');
            $('#share-permissions input[type="checkbox"]').prop('checked', false);
            $('#share-error').addClass('d-none');
            
            // Show the modal
            if (!window.state.shareModal) {
                window.state.shareModal = new bootstrap.Modal('#share-document-modal');
            }
            window.state.shareModal.show();
        })
        .fail(function(xhr) {
            const errorMessage = xhr.responseJSON?.error || "Failed to load document details";
            showNotification(errorMessage, "error");
        });
};

// Version history functionality - now handled by version_history.html modal

function loadVersionHistory(documentId) {
    $.get(`/dataroom/document/${documentId}/versions/`)
        .done(function(data) {
            
            // Add detailed logging to debug version data structure
            if (data.versions && data.versions.length > 0) {
                const firstVersion = data.versions[0];
            }
            
            // Hide loading state
            $("#version-loading").addClass("d-none");
            
            const $versionList = $("#version-list");
            
            if (!data.versions || data.versions.length === 0) {
                $("#version-empty").removeClass("d-none");
                $versionList.addClass("d-none");
                return;
            }
            
            // Update archive note to inform about both archived and unarchived versions
            if (data.document_archived) {
                $("#archive-note").removeClass("d-none");
                $("#archive-note span").text("This document has been archived. Both archived and unarchived versions are shown here. Uploading a new version will unarchive this document.");
            } else {
                $("#archive-note").addClass("d-none");
            }
            
            // Populate version list
            $versionList.html(
                data.versions
                    .map(
                        (version, index) => {
                            const isLatest = index === 0;
                            const isArchived = version.archived;
                            
                            // Get the uploader name with fallback options
                            let uploaderName = "Unknown user";
                            if (version.uploaded_by_name) {
                                uploaderName = version.uploaded_by_name;
                            } else if (version.uploaded_by) {
                                uploaderName = `User #${version.uploaded_by}`;
                            }
                            
                            return `
                            <div class="p-3 border-bottom position-relative ${isLatest ? 'bg-light' : ''} ${isArchived ? 'bg-light-subtle' : ''}">
                                <div class="d-flex justify-content-between align-items-start">
                                    <div>
                                        <div class="d-flex align-items-center">
                                            <div class="rounded-circle ${isLatest ? 'bg-primary' : isArchived ? 'bg-secondary' : 'bg-light'} p-2 me-3">
                                                <i class="bi ${isArchived ? 'bi-archive' : 'bi-clock-history'} ${isLatest ? 'text-white' : isArchived ? 'text-white' : 'text-muted'}"></i>
                                            </div>
                                            <div>
                                                <div class="d-flex align-items-center gap-2">
                                                    <span class="fw-semibold">Version ${version.version_number}</span>
                                                    ${isLatest ? '<span class="badge bg-primary">Latest</span>' : ''}
                                                    ${isArchived ? '<span class="badge bg-secondary">Archived</span>' : ''}
                                                </div>
                                                <div class="text-muted small">by ${version.uploaded_by_name || `User #${version.uploaded_by}` || 'Unknown user'}</div>
                                                <div class="text-muted small">${new Date(version.upload_timestamp).toLocaleString()}</div>
                                            </div>
                                        </div>
                                        ${version.description ? `
                                            <div class="mt-3">
                                                <p class="mb-0 text-muted">${version.description}</p>
                                            </div>
                                        ` : ''}
                                    </div>
                                    <div class="ms-3 d-flex gap-2">
                                        ${window.state.documentPermissions.can_download ? `
                                            <button onclick="downloadVersion('${version.id}')" 
                                                    class="btn btn-light btn-sm rounded-3">
                                                <i class="bi bi-download me-2"></i>
                                                Download
                                            </button>
                                        ` : ''}
                                        ${isArchived && (window.state.documentPermissions.can_edit || window.state.documentPermissions.is_owner) ? `
                                            <button onclick="unarchiveVersion('${version.id}')" 
                                                    class="btn btn-outline-success btn-sm rounded-3">
                                                <i class="bi bi-arrow-return-left me-2"></i>
                                                Unarchive
                                            </button>
                                        ` : ''}
                                    </div>
                                </div>
                            </div>
                            `;
                        }
                    )
                    .join("")
            );
            
            // Show the version list
            $versionList.removeClass("d-none");
        })
        .fail(function(xhr) {
            $("#version-loading").addClass("d-none");
            $("#version-empty").removeClass("d-none").html('<p class="text-danger">Error loading version history</p>');
            const errorMessage = xhr.responseJSON?.error || "Failed to load version history";
            showNotification(errorMessage, "error");
        });
}

window.hideVersionHistory = function() {
    const modal = bootstrap.Modal.getInstance("#version-history-modal");
    if (modal) {
        modal.hide();
        window.state.currentDocumentId = null;
        window.state.currentDocumentName = null;
    }
};

// Modified version upload functionality
window.showVersionDescriptionModal = function(file) {
    
    if (!file) {
        showErrorToast("Error: No file selected. Please try again.");
        return;
    }
    
    UPLOAD_ATTEMPTS++;
    
    // Store in all possible places
    storeFileGlobally(file);
    window.state.versionFileToUpload = file;
    currentFileToUpload = file;
    
    // Check if document ID exists
    if (!window.state.currentDocumentId) {
        showErrorToast("Error: Document ID not found. Please try again.");
        return;
    }
    
    // Close version history modal
    const versionModal = bootstrap.Modal.getInstance("#version-history-modal");
    if (versionModal) versionModal.hide();
    
    // Update display with file info
    updateFileDisplay();
    
    // Open description modal
    const modal = new bootstrap.Modal("#version-description-modal");
    modal.show();
};

function updateFileDisplay() {
    const file = window.state.versionFileToUpload;
    const $fileInfo = $("#file-info-container");
    const $noFile = $("#no-file-container");
    const $uploadBtn = $("#upload-version-btn");

    if (file) {
        $fileInfo.removeClass("d-none");
        $noFile.addClass("d-none");
        $uploadBtn.prop("disabled", false);

        $("#selected-file-name").text(file.name);
        $("#selected-file-type").text(file.type || "Unknown type");

        // Update icon based on file type
        const $icon = $("#file-type-icon");
        $icon.removeClass().addClass("bi");
        if (file.type && file.type.startsWith("image/")) {
            $icon.addClass("bi-file-image text-primary");
        } else if (file.type === "application/pdf") {
            $icon.addClass("bi-file-pdf text-danger");
        } else if (file.type && file.type.includes("word")) {
            $icon.addClass("bi-file-word text-primary");
        } else if (file.type && (file.type.includes("excel") || file.type.includes("spreadsheet"))) {
            $icon.addClass("bi-file-excel text-success");
        } else if (file.type && (file.type.includes("presentation") || file.type.includes("powerpoint"))) {
            $icon.addClass("bi-file-ppt text-warning");
        } else {
            $icon.addClass("bi-file-earmark text-primary");
        }
    } else {
        $fileInfo.addClass("d-none");
        $noFile.removeClass("d-none");
        $uploadBtn.prop("disabled", true);
    }

    $("#version-upload-error").addClass("d-none");
    $("#version-description").val("");
}

window.changeVersionFile = function() {
    const input = document.createElement("input");
    input.type = "file";
    input.onchange = function() {
        if (this.files && this.files[0]) {
            window.state.versionFileToUpload = this.files[0];
            currentFileToUpload = this.files[0]; // Also store in reliable global variable
            updateFileDisplay();
        }
    };
    input.click();
};

window.removeVersionFile = function() {
    window.state.versionFileToUpload = null;
    currentFileToUpload = null; // Also clear from reliable global variable
    updateFileDisplay();
};

// Directly handle file upload with simplified approach
window.directUploadVersion = function() {
    
    // Get file from all possible sources
    let uploadFile = DEBUG_FILE_STORAGE || window.state.versionFileToUpload || currentFileToUpload;
    
    if (!uploadFile) {
        UPLOAD_ERRORS.push("No file found for upload");
        
        // Show diagnostic information
        let errorInfo = "Diagnostic information:\n";
        errorInfo += `- Last action: ${DEBUG_LAST_ACTION}\n`;
        errorInfo += `- Debug file name: ${DEBUG_FILE_NAME || "none"}\n`;
        errorInfo += `- Upload attempts: ${UPLOAD_ATTEMPTS}\n`;
        errorInfo += `- Errors: ${UPLOAD_ERRORS.length > 0 ? UPLOAD_ERRORS.join(", ") : "none"}`;
        
        showErrorToast("Error: No file selected for upload. Please try again.\n\n" + errorInfo);
        return;
    }
    
    if (!window.state.currentDocumentId) {
        showErrorToast("Error: Document ID missing. Please try again.");
        return;
    }
    
    // Disable button and show loading
    $("#upload-version-btn").prop("disabled", true)
        .html('<span class="spinner-border spinner-border-sm me-2" role="status"></span>Uploading...');
    
    // Get description
    const description = $("#version-description").val().trim();
    
    // Create form data
    const formData = new FormData();
    formData.append("file", uploadFile);
    formData.append("description", description);
    
    // Log the actual form data
    
    // Send AJAX request
    $.ajax({
        url: `/dataroom/document/${window.state.currentDocumentId}/upload-version/`,
        method: "POST",
        headers: {
            "X-CSRFToken": getCookie("csrftoken")
        },
        data: formData,
        processData: false,
        contentType: false,
        success: function(response) {
            
            // First, ensure the modal is properly closed - force close with jQuery
            $("#version-description-modal").modal("hide");
            
            // Then try the bootstrap way as well
            try {
                const modal = bootstrap.Modal.getInstance(document.getElementById("version-description-modal"));
                if (modal) {
                    modal.hide();
                }
            } catch(e) {
                showNotification("Error closing modal with Bootstrap:", e);
            }
            
            // Handle transactions if needed
            if (response.has_transactions && response.transactions && response.transactions.length > 0) {
                
                // Store transaction info
                window.state.documentVersionInfo = {
                    documentId: response.document_id,
                    newVersion: response.version,
                    transactions: response.transactions
                };
                
                // Show transaction modal
                showVersionHistory(window.state.currentDocumentId);
            } else {
                showNotification("New version uploaded successfully", "success");
                showVersionHistory(window.state.currentDocumentId);
            }
        },
        error: function(xhr) {
            
            $("#upload-version-btn").prop("disabled", false).html('Upload Version');
            
            const errorMsg = xhr.responseJSON && xhr.responseJSON.error 
                ? xhr.responseJSON.error 
                : "Failed to upload new version";
                
            $("#version-upload-error").text(errorMsg).removeClass("d-none");
            showNotification(errorMsg, "error");
            
            UPLOAD_ERRORS.push(errorMsg);
        },
        complete: function() {
            $("#upload-version-btn").prop("disabled", false).html('Upload Version');
            
            // Double check that the modal is closed
            setTimeout(function() {
                if ($("#version-description-modal").hasClass("show")) {
                    $("#version-description-modal").modal("hide");
                    $(".modal-backdrop").remove();
                }
            }, 500);
        }
    });
};
window.downloadVersion = function(versionId) {
    window.location.href = `/dataroom/version/${versionId}/download/`;
};

// Function to unarchive a specific version
function unarchiveVersion(versionId) {
    if (!versionId) return;
    
    $.ajax({
        url: `/dataroom/version/${versionId}/unarchive/`,
        method: 'POST',
        headers: {
            'X-CSRFToken': getCookie('csrftoken')
        },
        beforeSend: function() {
            // Disable the button and show loading state
            $(`button[onclick="unarchiveVersion('${versionId}')"]`).prop('disabled', true).html('<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>Unarchiving...');
        },
        success: function(data) {
            if (data.success) {
                showNotification('Version unarchived successfully!', 'success');
                
                // If the document itself was unarchived, we should refresh the page
                if (data.document_unarchived) {
                    setTimeout(() => {
                        window.location.reload();
                    }, 1000);
                } else {
                    // Otherwise just reload the version history
                    loadVersionHistory(window.state.currentDocumentId);
                }
            } else if (data.error) {
                showNotification(data.error, 'error');
                // Re-enable the button
                $(`button[onclick="unarchiveVersion('${versionId}')"]`).prop('disabled', false).html('<i class="bi bi-arrow-return-left me-2"></i>Unarchive');
            }
        },
        error: function() {
            showNotification('Failed to unarchive version', 'error');
            // Re-enable the button
            $(`button[onclick="unarchiveVersion('${versionId}')"]`).prop('disabled', false).html('<i class="bi bi-arrow-return-left me-2"></i>Unarchive');
        }
    });
}
