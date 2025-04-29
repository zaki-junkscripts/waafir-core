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

function debug_log(message, obj) {
    console.log(`%c[DEBUG] ${message}`, "color: blue; font-weight: bold;", obj || "");
    DEBUG_LAST_ACTION = message;
}

function storeFileGlobally(file) {
    if (!file) {
        debug_log("Attempted to store null file!");
        return false;
    }
    
    DEBUG_FILE_STORAGE = file;
    DEBUG_FILE_NAME = file.name;
    debug_log(`Stored file globally: ${file.name}`, file);
    
    // Double-check after storage
    setTimeout(() => {
        if (DEBUG_FILE_STORAGE) {
            debug_log(`File still in global storage: ${DEBUG_FILE_NAME}`);
        } else {
            debug_log("WARNING: File disappeared from global storage!");
        }
    }, 100);
    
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

// Version history functionality
window.showVersionHistory = function(documentId) {
    console.log("Opening version history modal for document:", documentId);
    
    // Save the current file reference if it exists
    const previousFileReference = currentFileToUpload;
    
    window.state.currentDocumentId = documentId;
    
    // Reset and show loading state
    $("#version-loading").removeClass("d-none");
    $("#version-empty").addClass("d-none");
    $("#version-list").addClass("d-none").html('');
    
    // Show the modal first
    const modal = new bootstrap.Modal("#version-history-modal");
    modal.show();
    
    // Get document details first to check permissions and set name
    console.log("Fetching document details...");
    $.get(`/dataroom/document/${documentId}/details/`)
        .done(function(details) {
            console.log("Document details received:", details);
            // Set document details in state
            window.state.currentDocumentName = details.name;
            
            // Set permissions with defaults if not provided
            window.state.documentPermissions = {
                can_edit: details.can_edit || false,
                can_download: details.can_download || false,
                can_share: details.can_share || false,
                can_print: details.can_print || false,
                is_owner: String(details.owner_id) === String(window.state.currentUserId)
            };
            
            // Update document name in modals
            $(".document-name").text(details.name);
            
            // Show/hide upload button based on edit permission or ownership
            if (window.state.documentPermissions.can_edit || window.state.documentPermissions.is_owner) {
                $(".upload-version-btn").removeClass("d-none");
            } else {
                $(".upload-version-btn").addClass("d-none");
            }
            
            // Restore file reference if it was saved
            if (previousFileReference) {
                console.log("Restoring file reference in showVersionHistory:", previousFileReference.name);
                currentFileToUpload = previousFileReference;
                window.state.versionFileToUpload = previousFileReference;
            }
            
            // Load versions
            loadVersionHistory(documentId);
        })
        .fail(function(xhr) {
            console.error("Failed to load document details:", xhr);
            $("#version-loading").addClass("d-none");
            $("#version-empty").removeClass("d-none").html('<p class="text-danger">Error loading document details</p>');
            const errorMessage = xhr.responseJSON?.error || "Failed to load document details";
            showNotification(errorMessage, "error");
        });
};

function loadVersionHistory(documentId) {
    console.log("Loading version history for document:", documentId);
    $.get(`/dataroom/document/${documentId}/versions/`)
        .done(function(data) {
            console.log("Version history data received:", data);
            // Hide loading state
            $("#version-loading").addClass("d-none");
            
            const $versionList = $("#version-list");
            
            if (!data.versions || data.versions.length === 0) {
                console.log("No versions found");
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
            console.error("Failed to load version history:", xhr);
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
    debug_log("showVersionDescriptionModal called", file);
    
    if (!file) {
        debug_log("No file provided to modal!");
        alert("Error: No file selected. Please try again.");
        return;
    }
    
    UPLOAD_ATTEMPTS++;
    debug_log(`Upload attempt #${UPLOAD_ATTEMPTS}`);
    
    // Store in all possible places
    storeFileGlobally(file);
    window.state.versionFileToUpload = file;
    currentFileToUpload = file;
    
    // Check if document ID exists
    if (!window.state.currentDocumentId) {
        debug_log("NO DOCUMENT ID FOUND");
        alert("Error: Document ID not found. Please try again.");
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
    console.log("updateFileDisplay with file:", file);
    const $fileInfo = $("#file-info-container");
    const $noFile = $("#no-file-container");
    const $uploadBtn = $("#upload-version-btn");

    if (file) {
        console.log("File found, updating display for:", file.name);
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
        console.log("No file found, showing empty state");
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
            console.log("File changed to:", currentFileToUpload.name);
            updateFileDisplay();
        }
    };
    input.click();
};

window.removeVersionFile = function() {
    window.state.versionFileToUpload = null;
    currentFileToUpload = null; // Also clear from reliable global variable
    console.log("File removed from all storage locations");
    updateFileDisplay();
};

// Directly handle file upload with simplified approach
window.directUploadVersion = function() {
    debug_log("directUploadVersion called");
    
    // Get file from all possible sources
    let uploadFile = DEBUG_FILE_STORAGE || window.state.versionFileToUpload || currentFileToUpload;
    
    // Log file presence
    debug_log("File check:", {
        "DEBUG_FILE_STORAGE": DEBUG_FILE_STORAGE ? DEBUG_FILE_STORAGE.name : "missing",
        "window.state.versionFileToUpload": window.state.versionFileToUpload ? window.state.versionFileToUpload.name : "missing",
        "currentFileToUpload": currentFileToUpload ? currentFileToUpload.name : "missing"
    });
    
    if (!uploadFile) {
        debug_log("NO FILE FOUND FOR UPLOAD!");
        UPLOAD_ERRORS.push("No file found for upload");
        
        // Show diagnostic information
        let errorInfo = "Diagnostic information:\n";
        errorInfo += `- Last action: ${DEBUG_LAST_ACTION}\n`;
        errorInfo += `- Debug file name: ${DEBUG_FILE_NAME || "none"}\n`;
        errorInfo += `- Upload attempts: ${UPLOAD_ATTEMPTS}\n`;
        errorInfo += `- Errors: ${UPLOAD_ERRORS.length > 0 ? UPLOAD_ERRORS.join(", ") : "none"}`;
        
        alert("Error: No file selected for upload. Please try again.\n\n" + errorInfo);
        return;
    }
    
    if (!window.state.currentDocumentId) {
        debug_log("NO DOCUMENT ID!");
        alert("Error: Document ID missing. Please try again.");
        return;
    }
    
    debug_log(`Proceeding with upload of file: ${uploadFile.name}`);
    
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
    debug_log("Form data created with file", uploadFile);
    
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
            debug_log("Upload succeeded!", response);
            
            // First, ensure the modal is properly closed - force close with jQuery
            $("#version-description-modal").modal("hide");
            
            // Then try the bootstrap way as well
            try {
                const modal = bootstrap.Modal.getInstance(document.getElementById("version-description-modal"));
                if (modal) {
                    debug_log("Closing version description modal using Bootstrap instance");
                    modal.hide();
                }
            } catch(e) {
                debug_log("Error closing modal with Bootstrap:", e);
            }
            
            // Handle transactions if needed
            if (response.has_transactions && response.transactions && response.transactions.length > 0) {
                debug_log("Document has transactions", response.transactions);
                
                // Store transaction info
                window.state.documentVersionInfo = {
                    documentId: response.document_id,
                    newVersion: response.version,
                    transactions: response.transactions
                };
                
                // Show transaction modal
                showTransactionVersionUpdateModal(response);
            } else {
                debug_log("No transactions for document");
                showNotification("New version uploaded successfully", "success");
                showVersionHistory(window.state.currentDocumentId);
            }
        },
        error: function(xhr) {
            debug_log("Upload failed!", xhr);
            
            $("#upload-version-btn").prop("disabled", false).html('Upload Version');
            
            const errorMsg = xhr.responseJSON && xhr.responseJSON.error 
                ? xhr.responseJSON.error 
                : "Failed to upload new version";
                
            $("#version-upload-error").text(errorMsg).removeClass("d-none");
            showNotification(errorMsg, "error");
            
            UPLOAD_ERRORS.push(errorMsg);
        },
        complete: function() {
            debug_log("Upload request complete");
            $("#upload-version-btn").prop("disabled", false).html('Upload Version');
            
            // Double check that the modal is closed
            setTimeout(function() {
                if ($("#version-description-modal").hasClass("show")) {
                    debug_log("Modal still showing after completion - forcing close");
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
        error: function(xhr) {
            const errorMessage = xhr.responseJSON?.error || 'Failed to unarchive version';
            showNotification(errorMessage, 'error');
            // Re-enable the button
            $(`button[onclick="unarchiveVersion('${versionId}')"]`).prop('disabled', false).html('<i class="bi bi-arrow-return-left me-2"></i>Unarchive');
        }
    });
}

window.unarchiveVersion = unarchiveVersion;

// Initialize components
$(function() {
    // Handle version upload modal events
    $('#version-description-modal').on('hidden.bs.modal', function() {
        console.log("Version description modal hidden");
        // We now keep the file to upload in case the user comes back
        // Don't reset window.state.versionFileToUpload here
        
        // Show version history modal again if we still have a document selected
        if (window.state.currentDocumentId) {
            showVersionHistory(window.state.currentDocumentId);
        }
    });

    // Handle version upload through the hidden input in version history modal
    $(document).on('change', '#version-upload', function(e) {
        console.log("File selected via #version-upload input");
        if (this.files && this.files[0]) {
            console.log("File detected:", this.files[0].name);
            showVersionDescriptionModal(this.files[0]);
        } else {
            console.error("No files found in the input");
        }
    });
    
    // Ensure we explicitly bind the click handler for the upload button
    $(document).on('click', '#upload-version-btn', function() {
        proceedWithVersionUpload();
    });

    // Handle share form submission
    $('#share-form').on('submit', function(e) {
        e.preventDefault();
        
        const documentId = $('#share-document-id').val();
        const email = $('#share-email').val();
        const permissions = {
            can_edit: $('#can-edit').is(':checked'),
            can_share: $('#can-share').is(':checked'),
            can_download: $('#can-download').is(':checked'),
            can_print: $('#can-print').is(':checked')
        };

        // Disable submit button
        const submitBtn = $(this).find('button[type="submit"]');
        submitBtn.prop('disabled', true);

        $.ajax({
            url: `/dataroom/document/${documentId}/share/`,
            method: 'POST',
            headers: {
                'X-CSRFToken': getCookie('csrftoken'),
                'Content-Type': 'application/json'
            },
            data: JSON.stringify({
                users: [email],
                permissions: permissions
            }),
            success: function(data) {
                showNotification('Document shared successfully', 'success');
                if (window.state.shareModal) {
                    window.state.shareModal.hide();
                } else {
                    // Fallback in case the modal instance isn't stored
                    const modalElement = document.getElementById('share-document-modal');
                    if (modalElement) {
                        const bsModal = bootstrap.Modal.getInstance(modalElement);
                        if (bsModal) {
                            bsModal.hide();
                        } else {
                            $(modalElement).modal('hide');
                        }
                    }
                }
            },
            error: function(xhr) {
                const errorMessage = xhr.responseJSON?.error || 'Failed to share document';
                $('#share-error')
                    .removeClass('d-none')
                    .find('.error-message')
                    .text(errorMessage);
            },
            complete: function() {
                submitBtn.prop('disabled', false);
            }
        });
    });

    $('#share-document-modal').on('hidden.bs.modal', function() {
        $('#share-error').addClass('d-none');
    });
});

// Transaction version update modal functions
window.showTransactionVersionUpdateModal = function(documentData) {
    console.log("Showing transaction update modal with data:", documentData);
    
    // Set the new version number in the modal
    $("#new-version-number").text(documentData.version);
    
    // Clear previous transaction list
    $("#transaction-list").empty();
    
    // Add transactions to the selection list
    documentData.transactions.forEach(function(transaction) {
        console.log("Adding transaction to list:", transaction);
        const transactionHtml = `
            <div class="form-check mb-2">
                <input class="form-check-input transaction-checkbox" type="checkbox" 
                       name="selected_transactions" 
                       id="transaction-${transaction.id}" 
                       value="${transaction.id}" checked>
                <label class="form-check-label" for="transaction-${transaction.id}">
                    <strong>${transaction.name || transaction.id}</strong>
                    <p class="text-muted small mb-0">Currently using version ${transaction.current_version}</p>
                </label>
            </div>
        `;
        $("#transaction-list").append(transactionHtml);
    });
    
    // Show the modal
    console.log("Opening transaction update modal");
    $("#transaction-version-update-modal").modal("show");
    
    // Set initial state of transaction selection container
    updateTransactionSelectionVisibility();
    
    // Add event listeners to radio buttons
    $('input[name="update-type"]').change(updateTransactionSelectionVisibility);
}

function updateTransactionSelectionVisibility() {
    const selectedType = $('input[name="update-type"]:checked').val();
    if (selectedType === "selected") {
        $("#transaction-selection-container").removeClass("d-none");
    } else {
        $("#transaction-selection-container").addClass("d-none");
    }
}

// Handle transaction update confirmation
$(document).on("click", "#confirm-transaction-updates", function() {
    console.log("Transaction update confirmation clicked");
    const updateType = $('input[name="update-type"]:checked').val();
    console.log("Update type:", updateType);
    
    // Create FormData for the request
    const formData = new FormData();
    formData.append("update_transactions", "true");
    formData.append("update_type", updateType);
    formData.append("description", "");  // Add empty description
    
    // If specific transactions are selected, add them to the form data
    if (updateType === "selected") {
        $('.transaction-checkbox:checked').each(function() {
            formData.append("selected_transactions[]", $(this).val());
        });
    }
    
    // Try to get the file from all possible sources
    let fileToUse = currentFileToUpload;
    
    if (!fileToUse) {
        console.log("No file in global variable for transaction update, checking state");
        fileToUse = window.state.versionFileToUpload;
    }
    
    if (!fileToUse) {
        console.log("Still no file, checking version-upload input");
        const versionUploadInput = document.getElementById('version-upload');
        if (versionUploadInput && versionUploadInput.files && versionUploadInput.files[0]) {
            console.log("Found file in input:", versionUploadInput.files[0].name);
            fileToUse = versionUploadInput.files[0];
        }
    }
    
    if (!fileToUse) {
        console.error("No file available for transaction updates - tried all sources");
        showNotification("Error: No file available for transaction updates", "error");
        return;
    }
    
    console.log("File for transaction update:", fileToUse.name);
    
    // Add file to upload
    formData.append("file", fileToUse);
    
    // Get the document ID from the transaction info
    const documentId = window.state.documentVersionInfo?.documentId;
    if (!documentId) {
        console.error("No document ID found for transaction updates");
        showNotification("Error: Document ID not found", "error");
        return;
    }
    
    // Disable button and show loading indicator
    $("#confirm-transaction-updates").prop("disabled", true).html('<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>Updating...');
    
    console.log("Sending transaction update request for document:", documentId);
    
    // Send request to update transactions
    $.ajax({
        url: `/dataroom/document/${documentId}/upload-version/`,
        method: "POST",
        headers: {
            "X-CSRFToken": getCookie("csrftoken")
        },
        data: formData,
        processData: false,
        contentType: false,
        success: function(response) {
            console.log("Transaction update response:", response);
            $("#transaction-version-update-modal").modal("hide");
            
            // Show success message
            let msg;
            if (updateType === "all") {
                msg = "Document version updated in all transactions";
            } else if (updateType === "selected") {
                const count = $('.transaction-checkbox:checked').length;
                msg = `Document version updated in ${count} selected transaction(s)`;
            } else {
                msg = "No transaction versions were updated";
            }
            
            showNotification(msg, "success");
            
            // If we were updating a version of a document that's already opened, refresh the version history
            if (window.state.currentDocumentId) {
                showVersionHistory(window.state.currentDocumentId);
            } else {
                // Otherwise refresh the full dataroom view
                if (typeof refreshDataroomView === 'function') {
                    refreshDataroomView();
                } else {
                    // Fallback to reloading the page if the refresh function isn't available
                    window.location.reload();
                }
            }
            
            // Now it's safe to clear all file references
            window.state.versionFileToUpload = null;
            currentFileToUpload = null;
        },
        error: function(xhr) {
            const errorMsg = xhr.responseJSON && xhr.responseJSON.error 
                ? xhr.responseJSON.error 
                : "Failed to update transactions";
                
            showNotification(errorMsg, "error");
        },
        complete: function() {
            // Reset button state
            $("#confirm-transaction-updates").prop("disabled", false).html('Confirm Updates');
        }
    });
});

function handleInitialDocumentUploadResponse(response) {
    // Clear any previous error messages
    $("#upload-error").addClass("d-none");
    
    // If document has transactions linked to it
    if (response.has_transactions && response.transactions && response.transactions.length > 0) {
        // Store document info for later use
        window.state.documentVersionInfo = {
            documentId: response.document_id,
            newVersion: response.version,
            transactions: response.transactions
        };
        
        // Show the transaction update modal
        showTransactionVersionUpdateModal(response);
    } else {
        // No transactions linked, just show success notification
        showNotification("Document uploaded successfully", "success");
        
        // Refresh file list or perform other actions based on your app's logic
        if (typeof refreshDataroomView === 'function') {
            refreshDataroomView();
        } else {
            // Fallback refresh logic if the function doesn't exist
            window.location.reload();
        }
    }
}

// Function to handle document upload form submission
$(document).on("submit", "#upload-form", function(e) {
    e.preventDefault();
    
    const formData = new FormData(this);
    const fileInput = document.querySelector("#file-upload");
    
    if (!fileInput.files || fileInput.files.length === 0) {
        $("#upload-error").text("Please select a file to upload").removeClass("d-none");
        return;
    }
    
    $("#upload-btn").prop("disabled", true).html('<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>Uploading...');
    $("#upload-error").addClass("d-none");
    
    $.ajax({
        url: "/dataroom/upload/",
        method: "POST",
        data: formData,
        processData: false,
        contentType: false,
        headers: {
            "X-CSRFToken": getCookie("csrftoken")
        },
        success: function(response) {
            // If the response indicates the file is a new version of an existing document
            if (response.is_new_version) {
                showNotification("New version uploaded successfully", "success");
            } else if (response.has_transactions) {
                // Handle transactions update for the uploaded document
                handleInitialDocumentUploadResponse(response);
            } else {
                showNotification("Document uploaded successfully", "success");
            }
            
            // Clear the file input
            fileInput.value = "";
            
            // Refresh the dataroom view to show the new document
            if (typeof refreshDataroomView === 'function') {
                refreshDataroomView();
            }
        },
        error: function(xhr) {
            const errorMsg = xhr.responseJSON && xhr.responseJSON.error 
                ? xhr.responseJSON.error 
                : "Failed to upload document";
                
            $("#upload-error").text(errorMsg).removeClass("d-none");
            showNotification(errorMsg, "error");
        },
        complete: function() {
            $("#upload-btn").prop("disabled", false).html('Upload');
        }
    });
}); 