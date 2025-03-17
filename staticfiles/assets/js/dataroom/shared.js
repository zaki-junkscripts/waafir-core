// Initialize state if it doesn't exist yet
if (!window.state) {
    window.state = {
        currentDocumentId: null,
        currentDocumentName: null,
        versionFileToUpload: null,
        documentPermissions: {},
        currentUserId: null // Will be set from template
    };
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
    console.group('Share Modal Flow');
    console.log('1. Function called with:', { documentId, documentName });
    console.log('2. Initial state:', { ...window.state });

    // First fetch document details to get permissions
    console.log('3. Fetching document details...');
    $.get(`/dataroom/document/${documentId}/details/`)
        .done(function(details) {
            console.log('4. Got document details:', details);
            console.log('5. Current user ID:', window.state.currentUserId);
            console.log('6. Owner ID:', details.owner_id);
            console.log('7. Types:', {
                currentUserId: typeof window.state.currentUserId,
                ownerId: typeof details.owner_id
            });
            
            // Compare IDs as strings to avoid type issues
            const isOwner = String(details.owner_id) === String(window.state.currentUserId);
            
            console.log('8. ID Comparison:', {
                ownerId: details.owner_id,
                currentUserId: window.state.currentUserId,
                isEqual: isOwner
            });
            
            // Set permissions with defaults if not provided
            const permissions = {
                can_edit: details.can_edit || false,
                can_download: details.can_download || false,
                can_share: details.can_share || false,
                can_print: details.can_print || false,
                is_owner: isOwner
            };
            window.state.documentPermissions = permissions;
            
            console.log('9. Calculated permissions:', permissions);
            
            // Check permissions after we have them
            const canShare = permissions.can_share;
            const isOwnerPerm = permissions.is_owner;
            
            console.log('10. Permission check:', {
                canShare,
                isOwner: isOwnerPerm,
                willAllow: canShare || isOwnerPerm
            });
            
            if (!canShare && !isOwnerPerm) {
                const reason = !canShare ? "share permission denied" : "not the owner";
                console.log('11. Access denied:', { reason });
                console.groupEnd();
                showNotification(`You don't have permission to share this document (${reason})`, "error");
                return;
            }
            
            console.log('11. Access granted - proceeding with modal');
            
            window.state.currentDocumentId = documentId;
            window.state.currentDocumentName = documentName;
            
            console.log('12. Updated state:', { ...window.state });
            
            // Set the document ID in the hidden input
            $('#share-document-id').val(documentId);
            
            // Update modal title and document name
            $('.document-name').text(documentName);
            
            // Clear previous inputs
            $('#share-email').val('');
            $('#share-permissions input[type="checkbox"]').prop('checked', false);
            $('#share-error').addClass('d-none');
            
            console.log('13. Showing modal');
            // Show the modal
            const modal = new bootstrap.Modal('#share-document-modal');
            modal.show();
            console.log('14. Modal shown');
            console.groupEnd();
        })
        .fail(function(xhr) {
            console.group('API Error Details');
            console.error('XHR object:', xhr);
            console.error('Response:', xhr.responseJSON);
            console.error('Status:', xhr.status);
            console.groupEnd();
            console.groupEnd();
            
            const errorMessage = xhr.responseJSON?.error || "Failed to load document details";
            showNotification(errorMessage, "error");
        });
};

// Version history functionality
window.showVersionHistory = function(documentId) {
    window.state.currentDocumentId = documentId;
    
    // Reset and show loading state
    $("#version-loading").removeClass("d-none");
    $("#version-empty").addClass("d-none");
    $("#version-list").addClass("d-none").html('');
    
    // Show the modal first
    const modal = new bootstrap.Modal("#version-history-modal");
    modal.show();
    
    // Get document details first to check permissions and set name
    $.get(`/dataroom/document/${documentId}/details/`)
        .done(function(details) {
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
            
            // Load versions
            loadVersionHistory(documentId);
        })
        .fail(function(xhr) {
            $("#version-loading").addClass("d-none");
            const errorMessage = xhr.responseJSON?.error || "Failed to load document details";
            showNotification(errorMessage, "error");
            hideVersionHistory();
        });
};

function loadVersionHistory(documentId) {
    $.get(`/dataroom/document/${documentId}/versions/`)
        .done(function(data) {
            // Hide loading state
            $("#version-loading").addClass("d-none");
            
            const $versionList = $("#version-list");
            
            if (!data.versions || data.versions.length === 0) {
                $("#version-empty").removeClass("d-none");
                $versionList.addClass("d-none");
                return;
            }
            
            // Populate version list
            $versionList.html(
                data.versions
                    .map(
                        (version, index) => `
                            <div class="p-3 border-bottom position-relative ${index === 0 ? 'bg-light' : ''}">
                                <div class="d-flex justify-content-between align-items-start">
                                    <div>
                                        <div class="d-flex align-items-center">
                                            <div class="rounded-circle ${index === 0 ? 'bg-primary' : 'bg-light'} p-2 me-3">
                                                <i class="bi bi-clock-history ${index === 0 ? 'text-white' : 'text-muted'}"></i>
                                            </div>
                                            <div>
                                                <div class="d-flex align-items-center gap-2">
                                                    <span class="fw-semibold">Version ${version.version_number}</span>
                                                    ${index === 0 ? '<span class="badge bg-primary">Latest</span>' : ''}
                                                </div>
                                                <div class="text-muted small">by ${version.uploaded_by}</div>
                                                <div class="text-muted small">${new Date(version.upload_timestamp).toLocaleString()}</div>
                                            </div>
                                        </div>
                                        ${version.description ? `
                                            <div class="mt-3">
                                                <p class="mb-0 text-muted">${version.description}</p>
                                            </div>
                                        ` : ''}
                                    </div>
                                    <div class="ms-3">
                                        ${window.state.documentPermissions.can_download ? `
                                            <button onclick="downloadVersion('${version.id}')" 
                                                    class="btn btn-light btn-sm rounded-3">
                                                <i class="bi bi-download me-2"></i>
                                                Download
                                            </button>
                                        ` : ''}
                                    </div>
                                </div>
                            </div>
                        `
                    )
                    .join("")
            );
            
            // Show the version list
            $versionList.removeClass("d-none");
        })
        .fail(function(xhr) {
            $("#version-loading").addClass("d-none");
            $("#version-empty").removeClass("d-none");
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

// Version upload functionality
window.showVersionDescriptionModal = function(file) {
    if (!window.state.currentDocumentId || (!window.state.documentPermissions.can_edit && !window.state.documentPermissions.is_owner)) {
        showNotification("You don't have permission to upload new versions", "error");
        return;
    }
    
    if (file) {
        window.state.versionFileToUpload = file;
    }
    
    const versionModal = bootstrap.Modal.getInstance("#version-history-modal");
    if (versionModal) versionModal.hide();
    
    updateFileDisplay();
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
        if (file.type.startsWith("image/")) {
            $icon.addClass("bi-file-image text-primary");
        } else if (file.type === "application/pdf") {
            $icon.addClass("bi-file-pdf text-danger");
        } else if (file.type.includes("word")) {
            $icon.addClass("bi-file-word text-primary");
        } else if (file.type.includes("excel") || file.type.includes("spreadsheet")) {
            $icon.addClass("bi-file-excel text-success");
        } else if (file.type.includes("presentation") || file.type.includes("powerpoint")) {
            $icon.addClass("bi-file-ppt text-warning");
        } else {
            $icon.addClass("bi-file-earmark text-primary");
        }
    } else {
        $fileInfo.addClass("d-none");
        $noFile.removeClass("d-none");
        $uploadBtn.prop("disabled", true);
    }

    $("#version-upload-error").addClass("d-none").find(".error-message").text("");
    $("#version-description").val("");
}

window.changeVersionFile = function() {
    const input = document.createElement("input");
    input.type = "file";
    input.onchange = function() {
        if (this.files && this.files[0]) {
            window.state.versionFileToUpload = this.files[0];
            updateFileDisplay();
        }
    };
    input.click();
};

window.removeVersionFile = function() {
    window.state.versionFileToUpload = null;
    updateFileDisplay();
};

window.proceedWithVersionUpload = function() {
    if (!window.state.versionFileToUpload || !window.state.currentDocumentId) {
        showNotification("No file selected for upload", "error");
        return;
    }

    const description = $("#version-description").val().trim();
    const formData = new FormData();
    formData.append("file", window.state.versionFileToUpload);
    formData.append("description", description);

    $("#upload-version-btn").prop("disabled", true);
    $("#version-upload-error").addClass("d-none");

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
            if (response.error) {
                $("#version-upload-error")
                    .removeClass("d-none")
                    .find(".error-message")
                    .text(response.error);
                $("#upload-version-btn").prop("disabled", false);
            } else {
                showNotification("New version uploaded successfully!", "success");
                const modal = bootstrap.Modal.getInstance("#version-description-modal");
                if (modal) modal.hide();
                
                // Refresh version history
                showVersionHistory(window.state.currentDocumentId);
            }
        },
        error: function(xhr) {
            const errorMessage = xhr.responseJSON?.error || "Failed to upload new version";
            $("#version-upload-error")
                .removeClass("d-none")
                .find(".error-message")
                .text(errorMessage);
            $("#upload-version-btn").prop("disabled", false);
        }
    });
};

window.downloadVersion = function(versionId) {
    window.location.href = `/dataroom/version/${versionId}/download/`;
};

// Initialize components
$(function() {
    // Handle version upload modal events
    $('#version-description-modal').on('hidden.bs.modal', function() {
        window.state.versionFileToUpload = null;
        updateFileDisplay();
        
        // Show version history modal again if we still have a document selected
        if (window.state.currentDocumentId) {
            showVersionHistory(window.state.currentDocumentId);
        }
    });

    // Handle version upload through the hidden input in version history modal
    $('#version-upload').on('change', function(e) {
        if (this.files && this.files[0]) {
            showVersionDescriptionModal(this.files[0]);
        }
    });

    // Handle share form submission
    $('#share-form').on('submit', function(e) {
        e.preventDefault();
        console.group('Share Form Submission');
        
        const documentId = $('#share-document-id').val();
        const email = $('#share-email').val();
        const permissions = {
            can_edit: $('#can-edit').is(':checked'),
            can_share: $('#can-share').is(':checked'),
            can_download: $('#can-download').is(':checked'),
            can_print: $('#can-print').is(':checked')
        };

        console.log('1. Form data:', {
            documentId,
            email,
            permissions
        });

        // Disable submit button
        const submitBtn = $(this).find('button[type="submit"]');
        submitBtn.prop('disabled', true);
        console.log('2. Submit button disabled');

        console.log('3. Sending share request...');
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
                console.log('4. Share request successful:', data);
                showNotification('Document shared successfully', 'success');
                const modal = bootstrap.Modal.getInstance('#share-document-modal');
                modal.hide();
                console.log('5. Modal hidden');
                console.groupEnd();
            },
            error: function(xhr) {
                console.group('Share Request Error');
                console.error('XHR object:', xhr);
                console.error('Response:', xhr.responseJSON);
                console.error('Status:', xhr.status);
                console.groupEnd();
                
                const errorMessage = xhr.responseJSON?.error || 'Failed to share document';
                $('#share-error')
                    .removeClass('d-none')
                    .find('.error-message')
                    .text(errorMessage);
                console.log('4. Error shown to user:', errorMessage);
                console.groupEnd();
            },
            complete: function() {
                submitBtn.prop('disabled', false);
                console.log('5. Submit button re-enabled');
            }
        });
    });

    $('#share-document-modal').on('hidden.bs.modal', function() {
        console.log('Share modal hidden - clearing error state');
        $('#share-error').addClass('d-none');
    });
}); 