// File uploader state
let selectedFiles = new Map();
const MAX_FILE_SIZE = 100 * 1024 * 1024; // 100 MB (configurable)
let uploadSource = 'direct'; // 'direct' or 'dragdrop'

// Helper functions
function generateUniqueId() {
    return Date.now() + '-' + Math.random().toString(36).substr(2, 9);
}

function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

function getFileIcon(file) {
    const extension = file.name.split('.').pop().toLowerCase();
    const iconMap = {
        pdf: 'bi-file-earmark-pdf-fill',
        doc: 'bi-file-earmark-word-fill',
        docx: 'bi-file-earmark-word-fill',
        xls: 'bi-file-earmark-excel-fill',
        xlsx: 'bi-file-earmark-excel-fill',
        ppt: 'bi-file-earmark-ppt-fill',
        pptx: 'bi-file-earmark-ppt-fill',
        png: 'bi-file-earmark-image-fill',
        jpg: 'bi-file-earmark-image-fill',
        jpeg: 'bi-file-earmark-image-fill',
        gif: 'bi-file-earmark-image-fill',
        svg: 'bi-file-earmark-image-fill',
        zip: 'bi-file-earmark-zip-fill',
        rar: 'bi-file-earmark-zip-fill',
        txt: 'bi-file-earmark-text-fill',
        csv: 'bi-file-earmark-spreadsheet-fill',
        mp3: 'bi-file-earmark-music-fill',
        mp4: 'bi-file-earmark-play-fill',
        avi: 'bi-file-earmark-play-fill'
    };
    return iconMap[extension] || 'bi-file-earmark-fill';
}

// Validate file size
function validateFileSize(file) {
    return file.size <= MAX_FILE_SIZE;
}

// Display error for files exceeding size limit
function checkFileSizeLimits() {
    let hasErrors = false;
    
    if (selectedFiles.size === 0) {
        $('#size-error-message').addClass('d-none');
        $('#start-upload').prop('disabled', true);
        return false;
    }
    
    selectedFiles.forEach(file => {
        if (file.size > MAX_FILE_SIZE) {
            hasErrors = true;
        }
    });
    
    if (hasErrors) {
        $('#size-error-message').removeClass('d-none');
        $('#start-upload').prop('disabled', true);
    } else {
        $('#size-error-message').addClass('d-none');
        $('#start-upload').prop('disabled', false);
    }
    
    return !hasErrors;
}

// File preview update function
function updateFilePreview() {
    console.log("[DEBUG] Updating file preview, files count:", selectedFiles.size);
    const filesList = $('.selected-files-list');
    const filePreview = $('#file-preview');
    
    filesList.empty();

    if (selectedFiles.size > 0) {
        selectedFiles.forEach((file, id) => {
            const isValidSize = validateFileSize(file);
            const sizeClass = isValidSize ? 'text-muted' : 'text-danger';
            const sizeWarning = isValidSize ? '' : ' (exceeds limit)';
            
            filesList.append(`
                <div class="selected-file-item p-2 border rounded mb-2 ${!isValidSize ? 'border-danger' : ''}">
                    <div class="d-flex justify-content-between align-items-center">
                        <div class="d-flex align-items-center flex-grow-1 me-3">
                            <i class="bi ${getFileIcon(file)} me-2 ${!isValidSize ? 'text-danger' : ''}"></i>
                            <div class="text-truncate">
                                <div class="text-truncate">${file.webkitRelativePath || file.name}</div>
                                <small class="${sizeClass}">${formatFileSize(file.size)}${sizeWarning}</small>
                            </div>
                        </div>
                        <button type="button" class="btn btn-light btn-sm remove-file" data-file-id="${id}">
                            <i class="bi bi-x"></i>
                        </button>
                    </div>
                </div>
            `);
        });
        
        filePreview.removeClass('d-none');
        checkFileSizeLimits();
    } else {
        filePreview.addClass('d-none');
        $('#start-upload').prop('disabled', true);
    }
}

// File upload function
function uploadFiles(files) {
    if (!files.length) {
        console.log("[DEBUG-DETAILED] No files to upload");
        return;
    }

    console.log("[DEBUG-DETAILED] Starting upload process with files count:", files.length);
    console.log("[DEBUG-DETAILED] First file name:", files[0].name);
    
    // Validate file sizes before upload and track skipped files
    const allFiles = Array.from(files);
    const validFiles = allFiles.filter(file => validateFileSize(file));
    const skippedFiles = allFiles.filter(file => !validateFileSize(file));
    
    console.log("[DEBUG-DETAILED] Valid files count:", validFiles.length);
    console.log("[DEBUG-DETAILED] Skipped files count:", skippedFiles.length);
    
    if (validFiles.length === 0) {
        showNotification('All files exceed the maximum size limit', 'error');
        return;
    }
    
    if (skippedFiles.length > 0) {
        console.log("[DEBUG-DETAILED] Skipped files due to size limit:", skippedFiles.length);
        const fileText = skippedFiles.length === 1 ? "file" : "files";
        showNotification(`${skippedFiles.length} ${fileText} skipped due to size limit`, 'warning');
    }

    console.log("[DEBUG-DETAILED] Starting upload of", validFiles.length, "files");
    
    // Check if this is a folder upload
    const isFolderUpload = validFiles.some(file => file.webkitRelativePath && file.webkitRelativePath.includes('/'));
    console.log("[DEBUG-DETAILED] Is folder upload:", isFolderUpload);
    
    if (isFolderUpload) {
        // Get the top folder name from the first file path
        const firstFile = validFiles.find(file => file.webkitRelativePath && file.webkitRelativePath.includes('/'));
        const folderName = firstFile.webkitRelativePath.split('/')[0];
        
        console.log("[DEBUG-DETAILED] Detected folder upload for folder:", folderName);
        console.log("[DEBUG-DETAILED] First file relative path:", firstFile.webkitRelativePath);
        
        // If files were skipped, show a more specific notification for folder uploads
        if (skippedFiles.length > 0) {
            const fileText = skippedFiles.length === 1 ? "file" : "files";
            const folderText = `in folder "${folderName}"`;
            showNotification(`${skippedFiles.length} ${fileText} skipped due to size limit ${folderText}`, 'warning');
        }
        
        // Print all the paths for debugging
        console.log("[DEBUG-DETAILED] All relative paths in upload:");
        validFiles.forEach((file, index) => {
            if (file.webkitRelativePath) {
                console.log(`[DEBUG-DETAILED] File ${index}: ${file.webkitRelativePath}`);
            }
        });
        
        // Create the top-level folder first, then upload all files
        createTopLevelFolder(folderName, validFiles);
    } else {
        // Regular file upload
        console.log("[DEBUG-DETAILED] Proceeding with regular file upload");
        uploadFilesDirectly(validFiles);
    }
}

// Create the top-level folder and then upload files
function createTopLevelFolder(folderName, files) {
    console.log("[DEBUG-DETAILED] Creating top-level folder:", folderName);
    console.log("[DEBUG-DETAILED] Files count:", files.length);
    
    let parentFolderId = null;
    
    // Get the current URL to detect the current folder
    const pathname = window.location.pathname;
    console.log("[DEBUG-DETAILED] Current pathname:", pathname);
    
    // Extract folder ID from URL pattern: /dataroom/folders/{id}/
    const folderIdRegex = /\/dataroom\/folders\/([a-f0-9-]+)\/?/;
    const folderIdMatch = pathname.match(folderIdRegex);
    
    if (folderIdMatch && folderIdMatch[1]) {
        parentFolderId = folderIdMatch[1];
        console.log("[DEBUG-DETAILED] Found parent folder ID in URL:", parentFolderId);
    } else {
        console.log("[DEBUG-DETAILED] No parent folder ID found - creating at root level");
    }
    
    // Show upload progress
    $('#upload-progress-container').removeClass('d-none');
    $('#upload-progress-list').empty();
    $('#upload-progress-list').append(`
        <div class="upload-progress-item mb-3">
            <div class="d-flex justify-content-between align-items-center mb-1">
                <small class="text-truncate">Creating folder: ${folderName}</small>
                <small class="progress-percentage">...</small>
            </div>
            <div class="progress" style="height: 4px;">
                <div class="progress-bar progress-bar-striped progress-bar-animated" role="progressbar" style="width: 100%"></div>
            </div>
        </div>
    `);
    
    // Prepare data for folder creation - simple approach
    const data = {
        folder_name: folderName
    };
    
    // Add parent folder ID if we have one
    if (parentFolderId) {
        data.folder_id = parentFolderId;
        console.log("[DEBUG-DETAILED] Using parent folder ID:", parentFolderId);
    } else {
        console.log("[DEBUG-DETAILED] Creating folder at root level");
    }
    
    console.log("[DEBUG-CRITICAL] Making folder creation request with data:", data);

    // Handle failed folder creation - abort the entire operation
    function handleFolderCreationFailure(errorMessage) {
        console.log("[DEBUG-CRITICAL] Folder creation failed, aborting upload operation");
        showNotification(errorMessage || "Folder creation failed. Upload operation cancelled.", "error");
        
        // Hide progress indicators
        $('#upload-progress-container').addClass('d-none');
        $('#upload-progress-list').empty();
        
        // Do NOT upload files without the folder - this prevents orphaned files
        console.log("[DEBUG-CRITICAL] Upload operation aborted to prevent orphaned files");
    }

    // Create the folder
    $.ajax({
        url: "/dataroom/folder/create/",
        method: "POST",
        headers: {
            "X-CSRFToken": getCookie("csrftoken"),
        },
        data: data,
        success: function(response) {
            console.log("[DEBUG-DETAILED] Folder creation response:", JSON.stringify(response));
            
            if (response.status === 'success' && response.folder?.id) {
                console.log("[DEBUG-DETAILED] Folder created successfully, ID:", response.folder.id);
                uploadFilesToFolder(files, response.folder.id, folderName);
            } else {
                console.error("[DEBUG-DETAILED] Unexpected response format:", response);
                const errorMessage = "Failed to create folder: " + (response.message || "Unknown error");
                handleFolderCreationFailure(errorMessage);
            }
        },
        error: function(xhr) {
            console.error("[DEBUG-DETAILED] Folder creation failed. Status:", xhr.status);
            console.error("[DEBUG-DETAILED] Response text:", xhr.responseText);
            const errorMessage = "Failed to create folder: " + (xhr.responseJSON?.message || xhr.statusText || "Unknown error");
            handleFolderCreationFailure(errorMessage);
        }
    });
}

// Upload files to a specific folder
function uploadFilesToFolder(files, folderId, folderName) {
    console.log("[DEBUG-DETAILED] Uploading files to folder ID:", folderId);
    console.log("[DEBUG-DETAILED] Original folder name:", folderName);
    
    // Add folder name with unique suffix to prevent collisions
    const uniqueFolderName = folderName + '_' + Date.now().toString().substr(-6);
    console.log("[DEBUG-DETAILED] Using unique folder name:", uniqueFolderName);
    
    // Update progress display
    $('#upload-progress-list').empty();
    
    // Create progress items for each file
    files.forEach(file => {
        const progressId = 'progress-' + Math.random().toString(36).substr(2, 9);
        const displayPath = file.webkitRelativePath || file.name;
        
        $('#upload-progress-list').append(`
            <div class="upload-progress-item mb-3" id="${progressId}">
                <div class="d-flex justify-content-between align-items-center mb-1">
                    <small class="text-truncate">${displayPath}</small>
                    <small class="progress-percentage">0%</small>
                </div>
                <div class="progress" style="height: 4px;">
                    <div class="progress-bar" role="progressbar" style="width: 0%"></div>
                </div>
            </div>
        `);
    });
    
    // Create a form data object for each file and upload them sequentially
    let uploadedCount = 0;
    let failedCount = 0;
    let totalFiles = files.length;
    
    function uploadNextFile(index) {
        if (index >= files.length) {
            // All files have been processed
            console.log("[DEBUG-DETAILED] All files processed. Uploaded:", uploadedCount, "Failed:", failedCount);
            
            if (uploadedCount > 0) {
                showNotification(`${uploadedCount} files uploaded to ${folderName}`, "success");
            } else {
                showNotification("Failed to upload files", "error");
            }
            
            // Hide progress container after a delay
            setTimeout(() => {
                $('#upload-progress-container').addClass('d-none');
                $('#upload-progress-list').empty();
            }, 1000);
            
            // Refresh document list
            refreshDocumentList();
            return;
        }
        
        const file = files[index];
        const formData = new FormData();
        
        console.log(`[DEBUG-DETAILED] Processing file ${index + 1}/${files.length}: ${file.name}`);
        
        // Add file
        formData.append('file', file);
        
        // CRITICAL: Add folder ID - this is the parent folder where the files should go
        // This folderId is the ID of the newly created folder, not the current location
        formData.append('parent_folder_id', folderId);
        console.log(`[DEBUG-DETAILED] Adding parent folder ID to request: ${folderId}`);

        // Get the original parent folder ID where we started from
        const originalPathname = window.location.pathname;
        const originalFolderIdMatch = originalPathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\/?/);
        if (originalFolderIdMatch && originalFolderIdMatch[1]) {
            const originalParentId = originalFolderIdMatch[1];
            formData.append('original_parent_id', originalParentId);
            console.log(`[DEBUG-DETAILED] Adding original parent folder ID: ${originalParentId}`);
        }

        // Add current URL to help server understand context
        formData.append('current_url', window.location.pathname);
        console.log(`[DEBUG-DETAILED] Adding current URL: ${window.location.pathname}`);

        // Add CSRF token
        const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
        formData.append('csrfmiddlewaretoken', csrfToken);
        console.log(`[DEBUG-DETAILED] CSRF token added to request: ${csrfToken ? "Yes" : "No"}`);
        
        // Add the relative path for proper file location within the folder
        if (file.webkitRelativePath) {
            // Extract the path excluding the top-level folder name
            // This is critical to maintain the proper folder structure
            const relativePath = file.webkitRelativePath;
            const pathParts = relativePath.split('/');
            
            // Always add the full relative path, let the server handle the path structure
            formData.append('relative_paths', relativePath);
            console.log(`[DEBUG-DETAILED] Adding relative path: ${relativePath}`);
            
            // Add sub-path flag for multi-level folders
            if (pathParts.length > 2) {
                formData.append('has_subfolders', 'true');
                console.log(`[DEBUG-DETAILED] File is in a subfolder: ${pathParts.slice(1, -1).join('/')}`);
            }
        }
        
        // Create a flag for folder upload
        formData.append('is_folder_upload', 'true');
        
        console.log(`[DEBUG-DETAILED] Sending upload request for file ${index + 1}/${files.length}: ${file.name}`);
        
        // Log form data content
        console.log('[DEBUG-DETAILED] FormData entries:');
        for (const pair of formData.entries()) {
            console.log(`[DEBUG-DETAILED] Form field: ${pair[0]}, value: ${pair[1]}`);
        }
        
        // Send the upload request
        $.ajax({
            url: '/dataroom/document/upload/',
            type: 'POST',
            data: formData,
            processData: false,
            contentType: false,
            xhr: function() {
                const xhr = new window.XMLHttpRequest();
                xhr.upload.addEventListener('progress', function(e) {
                    if (e.lengthComputable) {
                        const percent = Math.round((e.loaded / e.total) * 100);
                        // Update progress bar for this file
                        const progressItem = $($('.upload-progress-item')[index]);
                        progressItem.find('.progress-bar').css('width', percent + '%');
                        progressItem.find('.progress-percentage').text(percent + '%');
                    }
                }, false);
                return xhr;
            },
            beforeSend: function(xhr) {
                console.log(`[DEBUG-DETAILED] Upload request headers for file ${index + 1}:`, xhr.getAllResponseHeaders());
            },
            success: function(response) {
                console.log(`[DEBUG-DETAILED] File ${file.name} uploaded successfully. Response:`, JSON.stringify(response));
                
                // Handle both old and new response formats
                if (response.success || response.id || (response.uploaded_count && response.uploaded_count > 0)) {
                    uploadedCount++;
                    // Move to the next file
                    uploadNextFile(index + 1);
                } else if (response.failed_count && response.failed_count > 0) {
                    // File was processed but failed
                    console.error(`[DEBUG-DETAILED] File ${file.name} failed according to response:`, response.failed_files);
                    failedCount++;
                    uploadNextFile(index + 1);
                } else {
                    // Unexpected response format
                    console.error(`[DEBUG-DETAILED] Unexpected response format for file ${file.name}:`, response);
                    failedCount++;
                    uploadNextFile(index + 1);
                }
            },
            error: function(xhr, status, errorThrown) {
                console.error(`[DEBUG-DETAILED] Failed to upload ${file.name}. Status: ${status}, Error: ${errorThrown}`);
                console.error(`[DEBUG-DETAILED] Error response:`, xhr.responseText);
                
                try {
                    const errorResponse = JSON.parse(xhr.responseText);
                    console.error(`[DEBUG-DETAILED] Parsed error:`, JSON.stringify(errorResponse));
                    
                    // Check if there's specific error information for this file
                    if (errorResponse.failed_files && errorResponse.failed_files.length > 0) {
                        const fileError = errorResponse.failed_files.find(f => f.name === file.name);
                        if (fileError) {
                            console.error(`[DEBUG-DETAILED] Specific error for ${file.name}:`, fileError.error);
                        }
                    }
                } catch (e) {
                    console.error(`[DEBUG-DETAILED] Could not parse error response`);
                }
                
                failedCount++;
                // Move to the next file despite the error
                uploadNextFile(index + 1);
            }
        });
    }
    
    // Start the upload process with the first file
    console.log("[DEBUG-DETAILED] Starting sequential file uploads");
    uploadNextFile(0);
}

// Function for direct file upload (non-folder uploads)
function uploadFilesDirectly(files) {
    console.log("[DEBUG-DETAILED] Direct file upload (non-folder)");
    console.log("[DEBUG-DETAILED] Number of files:", files.length);
    
    // Create FormData
    const formData = new FormData();
    
    // Append each file - use 'file' as the field name to match the API expectation
    files.forEach(file => {
        console.log("[DEBUG-DETAILED] Adding file to form:", file.name);
        formData.append('file', file);
        
        // For folder uploads, preserve the relative path
        if (file.webkitRelativePath) {
            formData.append('relative_paths', file.webkitRelativePath);
        }
    });

    // Get current folder ID from URL - using consistent approach
    const pathname = window.location.pathname;
    console.log("[DEBUG-DETAILED] Current pathname for direct upload:", pathname);
    
    // Use consistent regex pattern for folder ID detection
    const folderIdRegex = /\/dataroom\/folders\/([a-f0-9-]+)\/?/;
    const folderIdMatch = pathname.match(folderIdRegex);
    
    if (folderIdMatch && folderIdMatch[1]) {
        const parentFolderId = folderIdMatch[1];
        formData.append('parent_folder_id', parentFolderId);
        console.log("[DEBUG-DETAILED] Added parent folder ID to direct upload:", parentFolderId);
    } else {
        console.log("[DEBUG-DETAILED] No parent folder ID found, uploading to root");
    }

    // Add CSRF token
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
    formData.append('csrfmiddlewaretoken', csrfToken);

    // Show upload progress container
    $('#upload-progress-container').removeClass('d-none');
    $('#upload-progress-list').empty();

    // Create progress items
    files.forEach(file => {
        const progressId = 'progress-' + Math.random().toString(36).substr(2, 9);
        const displayPath = file.webkitRelativePath || file.name;
        
        $('#upload-progress-list').append(`
            <div class="upload-progress-item mb-3" id="${progressId}">
                <div class="d-flex justify-content-between align-items-center mb-1">
                    <small class="text-truncate">${displayPath}</small>
                    <small class="progress-percentage">0%</small>
                </div>
                <div class="progress" style="height: 4px;">
                    <div class="progress-bar" role="progressbar" style="width: 0%"></div>
                </div>
            </div>
        `);
    });

    // Log complete form data for debugging
    console.log("[DEBUG-DETAILED] FormData entries for direct upload:");
    for (const pair of formData.entries()) {
        console.log(`[DEBUG-DETAILED] Form field: ${pair[0]}, value: ${pair[1]}`);
    }

    // Send the upload request
    $.ajax({
        url: '/dataroom/document/upload/',
        type: 'POST',
        data: formData,
        processData: false,
        contentType: false,
        xhr: function() {
            const xhr = new window.XMLHttpRequest();
            xhr.upload.addEventListener('progress', function(e) {
                if (e.lengthComputable) {
                    const percent = Math.round((e.loaded / e.total) * 100);
                    $('.upload-progress-item').each(function() {
                        $(this).find('.progress-bar').css('width', percent + '%');
                        $(this).find('.progress-percentage').text(percent + '%');
                    });
                }
            }, false);
            return xhr;
        },
        success: function(response) {
            console.log("[DEBUG-DETAILED] Upload response:", JSON.stringify(response));
            
            // Handle the new response format with uploaded_files and failed_files
            if (response.success && response.uploaded_count > 0) {
                let message = response.message || `${response.uploaded_count} files uploaded successfully`;
                
                // If there were failed files, show a warning instead of success
                if (response.failed_count > 0) {
                    showNotification(message, 'warning');
                    console.log("[DEBUG-DETAILED] Some files failed:", response.failed_files);
                } else {
                    showNotification(message, 'success');
                }
                
                // Hide progress indicators
                $('#upload-progress-container').addClass('d-none');
                $('#upload-progress-list').empty();
                
                // Trigger storage update
                $(document).trigger('uploadComplete');
                
                // Reload documents without page refresh
                console.log("[DEBUG-DETAILED] Attempting to update document listing");
                
                if (typeof window.loadDocuments === 'function') {
                    console.log("[DEBUG-DETAILED] Calling global loadDocuments function");
                    window.loadDocuments();
                } else if (typeof loadDocuments === 'function') {
                    console.log("[DEBUG-DETAILED] Calling local loadDocuments function");
                    loadDocuments();
                } else {
                    console.log("[DEBUG-DETAILED] loadDocuments function not found, using fallback refresh method");
                    refreshDocumentList();
                }
            } else {
                // All files failed or no files uploaded
                let errorMessage = response.message || 'Upload failed';
                if (response.failed_files && response.failed_files.length > 0) {
                    // Show details of failed files
                    console.error("[DEBUG-DETAILED] Failed files:", response.failed_files);
                    const failedNames = response.failed_files.map(f => f.name).join(', ');
                    errorMessage += `: ${failedNames}`;
                }
                showNotification(errorMessage, 'error');
                $('#upload-progress-container').addClass('d-none');
                $('#upload-progress-list').empty();
            }
        },
        error: function(xhr, status, error) {
            console.error('[DEBUG-DETAILED] Upload error:', error);
            console.error('[DEBUG-DETAILED] Server response:', xhr.responseText);
            
            let errorMessage = 'Upload failed';
            
            try {
                const errorResponse = JSON.parse(xhr.responseText);
                console.error('[DEBUG-DETAILED] Parsed error response:', JSON.stringify(errorResponse));
                
                // Handle the new error response format
                if (errorResponse.message) {
                    errorMessage = errorResponse.message;
                } else if (errorResponse.error) {
                    errorMessage = errorResponse.error;
                }
                
                // If there are failed_files in the error response, show details
                if (errorResponse.failed_files && errorResponse.failed_files.length > 0) {
                    console.error('[DEBUG-DETAILED] Failed files in error:', errorResponse.failed_files);
                }
                
            } catch (e) {
                console.error('[DEBUG-DETAILED] Could not parse error response');
                // Fallback to the original error message
                if (xhr.responseJSON?.error) {
                    errorMessage = xhr.responseJSON.error;
                }
            }
            
            showNotification(errorMessage, 'error');
            $('#upload-progress-container').addClass('d-none');
            $('#upload-progress-list').empty();
        }
    });
}

// Function to refresh document list when loadDocuments isn't available
function refreshDocumentList() {
    console.log("[DEBUG] Using fallback method to refresh document list");
    
    // Get the current folder ID from URL
    const pathname = window.location.pathname;
    let requestUrl;
    
    // Check if we're in a folder view
    const folderIdMatch = pathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\//);
    if (folderIdMatch && folderIdMatch[1]) {
        // We're in a specific folder
        const folderId = folderIdMatch[1];
        requestUrl = `/dataroom/folders/${folderId}/`;
        console.log("[DEBUG] Refreshing documents from folder ID:", folderId);
    } else {
        // We're at dataroom root
        requestUrl = `/dataroom/`;
        console.log("[DEBUG] Refreshing documents from dataroom root");
    }
    
    // Fetch the updated document list
    $.ajax({
        url: requestUrl,
        method: "GET",
        success: function(html) {
            console.log("[DEBUG] Document list HTML received, updating table");
            
            // Parse the HTML response
            const parser = new DOMParser();
            const doc = parser.parseFromString(html, 'text/html');
            
            // Extract the document table contents
            const newTbody = $(doc).find('tbody').html();
            
            if (newTbody) {
                // Replace the current table with the new one
                $('tbody').html(newTbody);
                
                // Reinitialize tooltips and any other required components
                if (typeof $ !== 'undefined' && typeof $.fn.tooltip !== 'undefined') {
                    $('[data-bs-toggle="tooltip"]').tooltip();
                }
                
                // Call file-list.js reinitialization if available
                if (typeof window.reinitializeFileListEventHandlers === 'function') {
                    window.reinitializeFileListEventHandlers();
                }
                
                console.log("[DEBUG] Document list refreshed successfully");
            } else {
                console.error("[DEBUG] Could not find document table in the response");
            }
        },
        error: function(xhr, status, error) {
            console.error("[DEBUG] Failed to refresh document list:", error);
        }
    });
}

// Initialize file uploader
function initializeUploader() {
    console.log("[DEBUG] Initializing uploader...");
    
    const dropzone = $('#dropzone');
    const uploadModal = $('#upload-modal');
    const filePreview = $('#file-preview');
    const uploadOptions = $('#upload-options');
    const dropzoneMessage = $('.dropzone-message');
    const uploadLoading = $('#upload-loading');
    const fileInput = $('#file-upload-input');
    const folderInput = $('#folder-upload-input');

    // Clear all initial state
    selectedFiles.clear();
    fileInput.val('');
    folderInput.val('');
    
    function preventDefaults(e) {
        e.preventDefault();
        e.stopPropagation();
    }

    // Process files function - handles both direct selection and drag-drop
    function processFiles(files, source) {
        console.log("[DEBUG] Processing files:", files.length, "Source:", source);
        
        if (!files || files.length === 0) {
            console.log("[DEBUG] No files to process");
            return;
        }
        
        // Show loading while processing
        uploadLoading.removeClass('d-none');
        uploadOptions.addClass('d-none');
        
        // If direct selection, clear previous files
        if (source === 'direct') {
            selectedFiles.clear();
        }
        
        // Add each file with unique ID
        Array.from(files).forEach(file => {
            // Generate a unique ID for this file
            const fileId = generateUniqueId();
            selectedFiles.set(fileId, file);
            console.log("[DEBUG] Added file:", file.name, "ID:", fileId);
        });
        
        // Update UI
        updateFilePreview();
        uploadLoading.addClass('d-none');
        
        // Set modal title
        $('#upload-modal-title').text(source === 'direct' ? 'Review Files' : 'Confirm Upload');
        
        // Show file preview
        if (selectedFiles.size > 0) {
            filePreview.removeClass('d-none');
        }
    }

    // Handle direct file selection
    fileInput.off('change').on('change', function() {
        console.log("[DEBUG] File input changed:", this.files.length, "files");
        if (this.files && this.files.length > 0) {
            processFiles(this.files, 'direct');
        }
    });

    folderInput.off('change').on('change', function() {
        console.log("[DEBUG] Folder input changed:", this.files.length, "files");
        if (this.files && this.files.length > 0) {
            processFiles(this.files, 'direct');
        }
    });

    // Setup button click handlers
    $('.upload-trigger').off('click').on('click', function(e) {
        e.preventDefault();
        fileInput.val('').trigger('click');
    });

    $('.upload-folder-trigger').off('click').on('click', function(e) {
        e.preventDefault();
        folderInput.val('').trigger('click');
    });

    // Handle remove file button clicks
    $(document).off('click', '.remove-file').on('click', '.remove-file', function() {
        const fileId = $(this).data('file-id');
        console.log("[DEBUG] Removing file ID:", fileId);
        selectedFiles.delete(fileId);
        updateFilePreview();
    });

    // Clear all files
    $('#clear-all').off('click').on('click', function() {
        console.log("[DEBUG] Clearing all files");
        selectedFiles.clear();
        updateFilePreview();
        fileInput.val('');
        folderInput.val('');
    });

    // Drag and drop setup
    ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
        dropzone[0].addEventListener(eventName, preventDefaults, false);
        document.body.addEventListener(eventName, preventDefaults, false);
    });

    // Highlight dropzone on drag
    dropzone[0].addEventListener('dragenter', function() {
        dropzone.addClass('drag-active');
        dropzoneMessage.addClass('opacity-75');
    }, false);
    
    dropzone[0].addEventListener('dragover', function() {
        dropzone.addClass('drag-active');
        dropzoneMessage.addClass('opacity-75');
    }, false);
    
    // Remove highlight
    dropzone[0].addEventListener('dragleave', function() {
        dropzone.removeClass('drag-active');
        dropzoneMessage.removeClass('opacity-75');
    }, false);
    
    // Handle file drop
    dropzone[0].addEventListener('drop', function(e) {
        dropzone.removeClass('drag-active');
        dropzoneMessage.removeClass('opacity-75');
        
        console.log("[DEBUG] Files dropped");
        const droppedFiles = e.dataTransfer.files;
        
        if (droppedFiles && droppedFiles.length > 0) {
            console.log("[DEBUG] Processing", droppedFiles.length, "dropped files");
            processFiles(droppedFiles, 'dragdrop');
        }
    }, false);

    // Reset modal when closed
    uploadModal.off('hidden.bs.modal').on('hidden.bs.modal', function() {
        console.log("[DEBUG] Modal hidden, resetting state");
        selectedFiles.clear();
        fileInput.val('');
        folderInput.val('');
        filePreview.addClass('d-none');
        uploadOptions.removeClass('d-none');
        uploadLoading.addClass('d-none');
        $('#upload-modal-title').text('Upload Files');
    });

    // Handle upload button click
    $('#start-upload').off('click').on('click', function() {
        console.log("[DEBUG] Start upload clicked, files:", selectedFiles.size);
        if (selectedFiles.size > 0) {
            const filesToUpload = Array.from(selectedFiles.values());
            
            // Check if this is a folder upload
            const isFolderUpload = filesToUpload.some(file => file.webkitRelativePath && file.webkitRelativePath.includes('/'));
            
            if (isFolderUpload) {
                console.log("[DEBUG] Detected folder upload");
                
                // Get the current URL to extract folder ID if any
                const pathname = window.location.pathname;
                const folderIdRegex = /\/dataroom\/folders\/([a-f0-9-]+)\/?/;
                const folderIdMatch = pathname.match(folderIdRegex);
                
                // Log detailed information for debugging
                if (folderIdMatch && folderIdMatch[1]) {
                    console.log("[DEBUG] Current location is within folder ID:", folderIdMatch[1]);
                } else {
                    console.log("[DEBUG] Current location is not within a specific folder");
                }
            }
            
            // Close modal first
            const modal = bootstrap.Modal.getInstance(uploadModal[0]);
            if (modal) {
                modal.hide();
                // Start upload after modal is hidden
                setTimeout(() => {
                    uploadFiles(filesToUpload);
                }, 300);
            } else {
                uploadFiles(filesToUpload);
            }
        }
    });

    console.log("[DEBUG] Uploader initialized successfully");
}

// Export FileUploader object
window.FileUploader = {
    init: function() {
        // Initialize only once
        if (!window.uploaderInitialized) {
            initializeUploader();
            window.uploaderInitialized = true;
            console.log("[DEBUG] FileUploader initialized");
        }
    },
    showUploadModal: function() {
        console.log("[DEBUG] Showing upload modal");
        // Reset state
        selectedFiles.clear();
        $('#file-upload-input, #folder-upload-input').val('');
        $('#upload-options').removeClass('d-none');
        $('#file-preview').addClass('d-none');
        $('#upload-loading').addClass('d-none');
        $('#upload-modal-title').text('Upload Files');
        
        // Show modal
        const modal = new bootstrap.Modal('#upload-modal');
        modal.show();
    }
};

// Initialize when document is ready
$(document).ready(function() {
    FileUploader.init();
    
    // Fix for accessibility
    $('#upload-modal').on('hide.bs.modal', function() {
        if (document.activeElement) {
            document.activeElement.blur();
        }
    });
    
    // Make sure cancel button works
    $('.cancel-upload-btn').on('click', function() {
        $(this).blur();
        const modal = bootstrap.Modal.getInstance($('#upload-modal')[0]);
        if (modal) {
            setTimeout(() => {
                modal.hide();
            }, 50);
        }
    });
}); 