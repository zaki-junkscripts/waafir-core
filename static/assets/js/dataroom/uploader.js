// File uploader state
let selectedFiles = new Map();
// MAX_FILE_SIZE will be set dynamically from dataroom configuration
// Falls back to 10MB default if UPLOAD_CONFIG is not available
let MAX_FILE_SIZE = 10 * 1024 * 1024; // Default 10MB fallback
let uploadSource = 'direct'; // 'direct' or 'dragdrop'
let lastCreatedFolder = null; // Track the last created folder for auto-selection

// Global drag state
let dragCounter = 0; // Track drag enter/leave events
let isDraggingFiles = false;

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

// Sync MAX_FILE_SIZE from UPLOAD_CONFIG (set by main.js)
function syncMaxFileSize() {
    // Check if UPLOAD_CONFIG is available (set by main.js)
    if (typeof window.UPLOAD_CONFIG !== 'undefined' && window.UPLOAD_CONFIG.MAX_FILE_SIZE) {
        MAX_FILE_SIZE = window.UPLOAD_CONFIG.MAX_FILE_SIZE;
    }
}

// Get the current max file size limit from dataroom configuration
function getMaxFileSize() {
    // Sync first to ensure we have the latest value
    syncMaxFileSize();
    return MAX_FILE_SIZE;
}

// Validate file size
function validateFileSize(file) {
    const maxSize = getMaxFileSize();
    return file.size <= maxSize;
}

// Display error for files exceeding size limit - DISABLED: backend handles validation
function checkFileSizeLimits() {
    let hasErrors = false;
    const maxSize = getMaxFileSize();
    
    if (selectedFiles.size === 0) {
        $('#size-error-message').addClass('d-none');
        updateUploadButton(false);
        return false;
    }
    
    selectedFiles.forEach(file => {
        if (file.size > maxSize) {
            hasErrors = true;
        }
    });
    
    if (hasErrors) {
        $('#size-error-message').removeClass('d-none');
        // Update error message with current limit - find the message div within the alert banner
        const maxSizeFormatted = formatFileSize(maxSize);
        const errorMsg = $('#size-error-message');
        if (errorMsg.length) {
            // Find the message div within the alert banner component
            const messageDiv = errorMsg.find('.flex-grow-1.text-s');
            if (messageDiv.length) {
                messageDiv.text(`One or more files exceed the maximum size limit of ${maxSizeFormatted}`);
            } else {
                // Fallback: if structure is different, update the whole content
                errorMsg.find('.alert').find('div').first().text(`One or more files exceed the maximum size limit of ${maxSizeFormatted}`);
            }
        }
        updateUploadButton(false);
    } else {
        $('#size-error-message').addClass('d-none');
        updateUploadButton(true);
    }
    
    return !hasErrors;
}

// Update upload button state
function updateUploadButton(enabled) {
    const container = $('#upload-button-container');
    if (enabled) {
        container.html(`
            <button type="button" class="text-xl form-button d-block w-100 border-0 primary-form-button" id="start-upload">
                <span style="color: var(--text-light-25);">Upload</span>
            </button>
        `);
    } else {
        container.html(`
            <button type="button" class="disabled--form-button d-block w-100 border-0 disabled-form-button" disabled>
                <span class="text-xl" style="color: var(--text-light-25);">Upload</span>
            </button>
        `);
    }
}

// File preview update function
function updateFilePreview() {
    const filesList = $('#selected-files-list');
    const filePreview = $('#file-preview');
    const uploadOptions = $('#upload-options');
    const uploadModalTitle = $('#upload-modal-title');
    
    filesList.empty();

    if (selectedFiles.size > 0) {
        selectedFiles.forEach((file, id) => {
            const isValidSize = validateFileSize(file);
            const sizeClass = isValidSize ? 'text-muted' : 'text-danger';
            const sizeWarning = isValidSize ? '' : ' (exceeds limit)';
            
            filesList.append(`
                <div class="mb-2 ${!isValidSize ? 'border-danger' : ''}" style="border-radius: 12px; border: 1px solid var(--text-light-975);">
                    <div class="p-3">
                        <div class="d-flex align-items-center">
                            <div class="d-flex align-items-center justify-content-center me-3" style="width: 36px; height: 36px; background: var(--success-25); border-radius: 8px;">
                                <i class="bi ${getFileIcon(file)}" style="color: var(--primary-850); font-size: 16px;"></i>
                            </div>
                            <div class="flex-grow-1">
                                <div class="text-s font-weight-semibold text-secondary-950 mb-1">${file.webkitRelativePath || file.name}</div>
                                <div class="text-xs font-weight-regular text-secondary-500">${formatFileSize(file.size)}${sizeWarning}</div>
                            </div>
                            <button type="button" class="btn btn-link p-0 remove-file" data-file-id="${id}" style="color: var(--text-950);">
                                <img src="/static/assets/images/new-icons/x.svg" alt="delete">
                            </button>
                        </div>
                    </div>
                </div>
            `);
        });
        
        filePreview.removeClass('d-none');
        uploadOptions.addClass('d-none');
        checkFileSizeLimits();
        uploadModalTitle.text('Review Files');
    } else {
        filePreview.addClass('d-none');
        uploadOptions.removeClass('d-none');
        updateUploadButton(false);
        uploadModalTitle.text('Upload Files');
    }
}

// File upload function
function uploadFiles(files) {
    if (!files.length) {
        return;
    }

    
    // No frontend validation - backend will handle all size checks
    const allFiles = Array.from(files);
    const validFiles = allFiles; // All files are considered valid, backend will validate
    const skippedFiles = []; // No files skipped on frontend

    
    // Check if this is a folder upload
    const isFolderUpload = validFiles.some(file => file.webkitRelativePath && file.webkitRelativePath.includes('/'));
    
    if (isFolderUpload) {
        // Analyze all relative paths to identify top-level folders
        const topLevelFolders = new Set();
        
        validFiles.forEach(file => {
            if (file.webkitRelativePath && file.webkitRelativePath.includes('/')) {
                const topLevelFolder = file.webkitRelativePath.split('/')[0];
                topLevelFolders.add(topLevelFolder);
            }
        });
        
        if (topLevelFolders.size === 1) {
            // Single folder upload - use existing logic
            const folderName = Array.from(topLevelFolders)[0];
            
            // If files were skipped, show a more specific notification for folder uploads
            if (skippedFiles.length > 0) {
                const fileText = skippedFiles.length === 1 ? "file" : "files";
                const folderText = `in folder "${folderName}"`;
                showNotification(`${skippedFiles.length} ${fileText} skipped due to size limit ${folderText}`, 'warning');
            }
            
            createTopLevelFolder(folderName, validFiles);
        } else if (topLevelFolders.size > 1) {
            // If files were skipped, show a general notification
            if (skippedFiles.length > 0) {
                const fileText = skippedFiles.length === 1 ? "file" : "files";
                showNotification(`${skippedFiles.length} ${fileText} skipped due to size limit`, 'warning');
            }
            
            uploadMultipleFolders(Array.from(topLevelFolders), validFiles);
        } else {
            // No folders detected, treat as regular files
            uploadFilesDirectly(validFiles);
        }
    } else {
        // Regular file upload
        uploadFilesDirectly(validFiles);
    }
}

// Handle uploading multiple folders at once
function uploadMultipleFolders(folderNames, allFiles) {
    
    let completedFolders = 0;
    const totalFolders = folderNames.length;
    let allUploadedCount = 0;
    let allFailedCount = 0;
    let allFailedFiles = [];
    // Group files by their top-level folder
    const filesByFolder = new Map();
    folderNames.forEach(folderName => {
        filesByFolder.set(folderName, []);
    });
    
    allFiles.forEach(file => {
        if (file.webkitRelativePath && file.webkitRelativePath.includes('/')) {
            const topLevelFolder = file.webkitRelativePath.split('/')[0];
            if (filesByFolder.has(topLevelFolder)) {
                filesByFolder.get(topLevelFolder).push(file);
            }
        }
    });
    
    // Show initial progress
    $('#upload-progress-container').removeClass('d-none');
    pinProgressContainer(true);
    $('#upload-progress-list').empty();
    
    // Function to handle completion of all folders
    function handleAllFoldersComplete() {
        // Helper function to format failed files with their error messages
        function formatFailedFiles(failedFiles) {
            if (!failedFiles || failedFiles.length === 0) {
                return '';
            }
            
            const displayFiles = failedFiles.slice(0, 5);
            const remainingCount = failedFiles.length - displayFiles.length;
            
            let formattedErrors = displayFiles.map(file => {
                const fileName = file.name || 'Unknown file';
                const errorMsg = file.error || 'Unknown error';
                return `${fileName}: ${errorMsg}`;
            }).join('<br>');
            
            if (remainingCount > 0) {
                formattedErrors += `<br>... and ${remainingCount} more file${remainingCount > 1 ? 's' : ''}`;
            }
            
            return formattedErrors;
        }
        
        if (allUploadedCount > 0) {
            let message = `${allUploadedCount} file${allUploadedCount > 1 ? 's' : ''} uploaded from ${totalFolders} folder${totalFolders > 1 ? 's' : ''}`;
            if (allFailedCount > 0) {
                // Show details of failed files with error messages
                if (allFailedFiles && allFailedFiles.length > 0) {
                    const failedDetails = formatFailedFiles(allFailedFiles);
                    showNotification(message + `<br><br>${allFailedCount} file${allFailedCount > 1 ? 's' : ''} failed:<br>${failedDetails}`, 'warning');
                } else {
                    showNotification(message + `<br><br>${allFailedCount} file${allFailedCount > 1 ? 's' : ''} failed`, 'warning');
                }
            } else {
                showNotification(message, 'success');
            }
        } else if (allFailedCount > 0) {
            // All files failed
            let errorMessage = `All ${allFailedCount} file${allFailedCount > 1 ? 's' : ''} failed to upload`;
            if (allFailedFiles && allFailedFiles.length > 0) {
                const failedDetails = formatFailedFiles(allFailedFiles);
                errorMessage += `:<br>${failedDetails}`;
            }
            showNotification(errorMessage, 'error');
        }
        
        // Hide progress container after a delay
        setTimeout(() => {
            $('#upload-progress-container').addClass('d-none');
            $('#upload-progress-list').empty();
            pinProgressContainer(false);
        }, 1000);
        
        // Auto-expand and select the last created folder
        if (lastCreatedFolder && typeof window.expandAndSelectFolder === 'function') {
            window.expandAndSelectFolder(lastCreatedFolder.id, lastCreatedFolder.name);
            lastCreatedFolder = null; // Clear after use
        }
        
        // Update storage and refresh document list
        if (typeof window.updateStorageConfig === 'function') {
            window.updateStorageConfig();
        }
        $(document).trigger('storageUpdated');
        refreshDocumentList();
    }
    
    // Process each folder sequentially to avoid overwhelming the server
    function processNextFolder(index) {
        if (index >= folderNames.length) {
            handleAllFoldersComplete();
            return;
        }
        
        const folderName = folderNames[index];
        const folderFiles = filesByFolder.get(folderName);
        
        // Add progress indicator for this folder
        const filesList = folderFiles.map(file => `<li class="small text-muted">${file.webkitRelativePath || file.name}</li>`).join('');
        $('#upload-progress-list').append(`
            <div class="upload-progress-item mb-3 text-s font-weight-regular text-secondary-950" id="folder-${index}">
                <div class="d-flex justify-content-between align-items-center mb-1">
                    <small class="text-truncate">Creating folder: ${folderName}</small>
                    <small class="progress-percentage">...</small>
                </div>
                <div class="progress" style="height: 8px; background-color: var(--primary-25);">
                    <div class="progress-bar progress-bar-striped progress-bar-animated" role="progressbar" style="width: 100%; background-color: var(--primary-850);"></div>
                </div>
                <div class="mt-1">
                    <small class="text-s font-weight-regular text-secondary-950">Files (${folderFiles.length}):</small>
                    <ul class="mb-0 ps-3">
                        ${filesList}
                    </ul>
                </div>
            </div>
        `);
        
        // Create folder and upload files, then process next folder
        createTopLevelFolderWithCallback(folderName, folderFiles, (uploadedCount, failedCount, failedFiles, errorMessage) => {
            allUploadedCount += uploadedCount;
            allFailedCount += failedCount;
            completedFolders++;
            allFailedFiles = allFailedFiles.concat(failedFiles);
            if (errorMessage) {
                showNotification(errorMessage, "error");
            }
            // Process next folder
            processNextFolder(index + 1);
        });
    }
    
    // Start processing folders
    processNextFolder(0);
}

// Create the top-level folder with callback support (for multiple folder uploads)
function createTopLevelFolderWithCallback(folderName, files, onComplete) {
    
    let parentFolderId = null;
    
    // First check if we have a tracked folder context (from file explorer)
    if (window.currentFolderId) {
        parentFolderId = window.currentFolderId;
    } else {
        // Fallback to URL detection for direct folder navigation
        const pathname = window.location.pathname;
        const folderIdRegex = /\/dataroom\/folders\/([a-f0-9-]+)\/?/;
        const folderIdMatch = pathname.match(folderIdRegex);
        
        if (folderIdMatch && folderIdMatch[1]) {
            parentFolderId = folderIdMatch[1];
        }
    } 
    
    // Prepare data for folder creation
    const data = {
        folder_name: folderName
    };
    
    // Add parent folder ID if we have one
    if (parentFolderId) {
        data.folder_id = parentFolderId;
    } 
    

    // Handle failed folder creation
    function handleFolderCreationFailure(errorMessage) {
        onComplete(0, files.length, [], errorMessage); // 0 uploaded, all failed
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
            
            if (response.status === 'success' && response.folder?.id) {
                
                // Store folder info for auto-selection after upload completes
                lastCreatedFolder = {
                    id: response.folder.id,
                    name: folderName
                };
                
                uploadFilesToFolderWithCallback(files, response.folder.id, folderName, onComplete);
            } else {
                handleFolderCreationFailure("Failed to create folder: " + (response.message || "Unknown error"));
            }
        },
        error: function(xhr) {
            handleFolderCreationFailure("Failed to create folder: " + (xhr.responseJSON?.message || xhr.statusText || "Unknown error"));
        }
    });
}

// Create the top-level folder and then upload files (original function)
function createTopLevelFolder(folderName, files) {
    
    let parentFolderId = null;
    
    // First check if we have a tracked folder context (from file explorer)
    if (window.currentFolderId) {
        parentFolderId = window.currentFolderId;
    } else {
        // Fallback to URL detection for direct folder navigation
        const pathname = window.location.pathname;
        const folderIdRegex = /\/dataroom\/folders\/([a-f0-9-]+)\/?/;
        const folderIdMatch = pathname.match(folderIdRegex);
        
        if (folderIdMatch && folderIdMatch[1]) {
            parentFolderId = folderIdMatch[1];
        }
    } 
    
    // Show upload progress
    $('#upload-progress-container').removeClass('d-none');
    pinProgressContainer(true);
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
    } else {
        showNotification("Creating folder at root level", "success");
    }
    

    // Handle failed folder creation - abort the entire operation
    function handleFolderCreationFailure(errorMessage) {
        showNotification(errorMessage || "Folder creation failed. Upload operation cancelled.", "error");
        
        // Hide progress indicators
        $('#upload-progress-container').addClass('d-none');
        $('#upload-progress-list').empty();
        pinProgressContainer(false);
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
            
            if (response.status === 'success' && response.folder?.id) {
                
                // Store folder info for auto-selection after upload completes
                lastCreatedFolder = {
                    id: response.folder.id,
                    name: folderName
                };
                
                uploadFilesToFolder(files, response.folder.id, folderName);
            } else {
                const errorMessage = "Failed to create folder: " + (response.message || "Unknown error");
                handleFolderCreationFailure(errorMessage);
            }
        },
        error: function(xhr) {
            const errorMessage = "Failed to create folder: " + (xhr.responseJSON?.message || xhr.statusText || "Unknown error");
            handleFolderCreationFailure(errorMessage);
        }
    });
}

// Upload files to a specific folder with callback support (for multiple folder uploads)
function uploadFilesToFolderWithCallback(files, folderId, folderName, onComplete) {
    // Group files by their folder structure and create a batch upload
    const filesByFolder = new Map();
    const relativePaths = [];
    
    files.forEach(file => {
        if (file.webkitRelativePath) {
            const relativePath = file.webkitRelativePath;
            relativePaths.push(relativePath);
            
            // Parse the folder structure
            const pathParts = relativePath.split('/');
            const folderPath = pathParts.slice(1, -1).join('/'); // Exclude root folder and filename
            
            if (!filesByFolder.has(folderPath)) {
                filesByFolder.set(folderPath, []);
            }
            filesByFolder.get(folderPath).push({
                file: file,
                relativePath: relativePath
            });
        } else {
            // For files without relative path
            if (!filesByFolder.has('')) {
                filesByFolder.set('', []);
            }
            filesByFolder.get('').push({
                file: file,
                relativePath: file.name
            });
        }
    });
    
    // Create a single FormData with all files and their structure information
    const formData = new FormData();
    
    // Add all files
    files.forEach(file => {
        formData.append('file', file);
    });
    
    // Add all relative paths
    relativePaths.forEach(path => {
        formData.append('relative_paths', path);
    });
    
    // Add folder structure information
    formData.append('top_level_folder_id', folderId);
    formData.append('top_level_folder_name', folderName);
    formData.append('is_folder_upload', 'true');
    formData.append('preserve_structure', 'true');
    
    // Get the original parent folder ID where we started from
    let originalParentId = null;
    
    // First check if we have a tracked folder context (from file explorer)
    if (window.currentFolderId) {
        originalParentId = window.currentFolderId;
    } else {
        // Fallback to URL detection for direct folder navigation
        const originalPathname = window.location.pathname;
        const originalFolderIdMatch = originalPathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\/?/);
        if (originalFolderIdMatch && originalFolderIdMatch[1]) {
            originalParentId = originalFolderIdMatch[1];
        }
    }
    
    if (originalParentId) {
        formData.append('original_parent_id', originalParentId);
    }

    // Add current URL to help server understand context
    formData.append('current_url', window.location.pathname);
    
    // Send the batch upload request
    $.ajax({
        url: '/dataroom/document/upload/',
        type: 'POST',
        headers: {
            "X-CSRFToken": getCookie("csrftoken"),
        },
        data: formData,
        processData: false,
        contentType: false,
        success: function(response) {
            const uploadedCount = response.uploaded_count || 0;
            const failedCount = response.failed_count || 0;
            
            // If no files were uploaded, delete the empty folder
            if (uploadedCount === 0 && files.length > 0) {
                deleteEmptyFolder(folderId, folderName);
            }
            
            if (response.success) {
                onComplete(uploadedCount, failedCount, response.failed_files || []);
            } else {
                onComplete(0, files.length, response.failed_files);
            }
        },
        error: function(xhr, status, errorThrown) {
            // If upload request failed completely, delete the empty folder
            deleteEmptyFolder(folderId, folderName);
            onComplete(0, files.length, xhr.responseJSON?.failed_files || []);
        }
    });
}

// Delete empty folder if all uploads failed
function deleteEmptyFolder(folderId, folderName) {
    if (!folderId) return;
    
    $.ajax({
        url: `/dataroom/document/${folderId}/permanently-delete/`,
        method: "POST",
        headers: {
            "X-CSRFToken": getCookie("csrftoken"),
        },
        success: function(data) {
            if (data.success) {
                console.log(`Empty folder "${folderName}" has been permanently deleted due to failed uploads`);
            }
        },
        error: function(xhr) {
            console.error(`Failed to delete empty folder "${folderName}":`, xhr.responseJSON?.error || xhr.statusText);
        }
    });
}

// Upload files to a specific folder (original function)
function uploadFilesToFolder(files, folderId, folderName) {
    // Update progress display
    $('#upload-progress-list').empty();
    
    // Create progress items for each file
    files.forEach(file => {
        const progressId = 'progress-' + Math.random().toString(36).substr(2, 9);
        const displayPath = file.webkitRelativePath || file.name;
        
        $("#upload-progress-list").append(`
            <div class="upload-progress-item mb-3 text-s font-weight-regular text-secondary-950" id="${progressId}">
                <div class="d-flex justify-content-between align-items-center mb-1">
                    <small class="text-truncate">${displayPath}</small>
                    <small class="progress-percentage">0%</small>
                </div>
                 <div class="progress" style="height: 8px; background-color: var(--primary-25);">
                    <div class="progress-bar" role="progressbar" style="width: 0%; background-color: var(--primary-850);"></div>
                </div>
            </div>
        `);
    });
    
    // Group files by their folder structure and create a batch upload
    const filesByFolder = new Map();
    const relativePaths = [];
    
    files.forEach(file => {
        if (file.webkitRelativePath) {
            const relativePath = file.webkitRelativePath;
            relativePaths.push(relativePath);
            
            // Parse the folder structure
            const pathParts = relativePath.split('/');
            const folderPath = pathParts.slice(1, -1).join('/'); // Exclude root folder and filename
            
            if (!filesByFolder.has(folderPath)) {
                filesByFolder.set(folderPath, []);
            }
            filesByFolder.get(folderPath).push({
                file: file,
                relativePath: relativePath
            });
        } else {
            // For files without relative path
            if (!filesByFolder.has('')) {
                filesByFolder.set('', []);
            }
            filesByFolder.get('').push({
                file: file,
                relativePath: file.name
            });
        }
    });
    
    // Create a single FormData with all files and their structure information
    const formData = new FormData();
    
    // Add all files
    files.forEach(file => {
        formData.append('file', file);
    });
    
    // Add all relative paths
    relativePaths.forEach(path => {
        formData.append('relative_paths', path);
    });
    
    // Add folder structure information
    formData.append('top_level_folder_id', folderId);
    formData.append('top_level_folder_name', folderName);
    formData.append('is_folder_upload', 'true');
    formData.append('preserve_structure', 'true');
    
    // Get the original parent folder ID where we started from
    let originalParentId = null;
    
    // First check if we have a tracked folder context (from file explorer)
    if (window.currentFolderId) {
        originalParentId = window.currentFolderId;
    } else {
        // Fallback to URL detection for direct folder navigation
        const originalPathname = window.location.pathname;
        const originalFolderIdMatch = originalPathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\/?/);
        if (originalFolderIdMatch && originalFolderIdMatch[1]) {
            originalParentId = originalFolderIdMatch[1];
        }
    }
    
    if (originalParentId) {
        formData.append('original_parent_id', originalParentId);
    }

    // Add current URL to help server understand context
    formData.append('current_url', window.location.pathname);
    
    // Send the batch upload request
    $.ajax({
        url: '/dataroom/document/upload/',
        type: 'POST',
        headers: {
            "X-CSRFToken": getCookie("csrftoken"),
        },
        data: formData,
        processData: false,
        contentType: false,
        xhr: function() {
            const xhr = new window.XMLHttpRequest();
            xhr.upload.addEventListener('progress', function(e) {
                if (e.lengthComputable) {
                    const percent = Math.round((e.loaded / e.total) * 100);
                    // Update progress bar for all files
                    $('.upload-progress-item').each(function() {
                        $(this).find('.progress-bar').css('width', percent + '%');
                        $(this).find('.progress-percentage').text(percent + '%');
                    });
                }
            }, false);
            return xhr;
        },
        success: function(response) {
            // Helper function to format failed files with their error messages
            function formatFailedFiles(failedFiles) {
                if (!failedFiles || failedFiles.length === 0) {
                    return '';
                }
                
                const displayFiles = failedFiles.slice(0, 5);
                const remainingCount = failedFiles.length - displayFiles.length;
                
                let formattedErrors = displayFiles.map(file => {
                    const fileName = file.name || 'Unknown file';
                    const errorMsg = file.error || 'Unknown error';
                    return `${fileName}: ${errorMsg}`;
                }).join('<br>');
                
                if (remainingCount > 0) {
                    formattedErrors += `<br>... and ${remainingCount} more file${remainingCount > 1 ? 's' : ''}`;
                }
                
                return formattedErrors;
            }
            
            const uploadedCount = response.uploaded_count || 0;
            const failedCount = response.failed_count || 0;
              
            if (response.success && uploadedCount > 0) {
                // Show success message for uploaded files
                showNotification(`${uploadedCount} file${uploadedCount > 1 ? 's' : ''} uploaded to Folder: ${folderName}`, "success");
                
                // If there were failed files, show detailed error information
                if (failedCount > 0 && response.failed_files && response.failed_files.length > 0) {
                    let message = response.message;
                    if (!message || !message.includes('Failed files')) {
                        const failedDetails = formatFailedFiles(response.failed_files);
                        message = `Failed files:<br>${failedDetails}`;
                    }
                    showNotification(message, "warning");
                }
            } else {
                // All files failed or no files uploaded
                let errorMessage = 'Failed to upload files';
                
                if (response.failed_files && response.failed_files.length > 0) {
                    // Use backend message if available and contains error details
                    if (response.message && response.message.includes('Failed files')) {
                        errorMessage = response.message;
                    } else {
                        // Construct detailed error message from failed_files
                        const failedDetails = formatFailedFiles(response.failed_files);
                        errorMessage = `All ${response.failed_files.length} file${response.failed_files.length > 1 ? 's' : ''} failed to upload:<br>${failedDetails}`;
                    }
                } else if (response.message) {
                    errorMessage = response.message;
                }
                
                showNotification(errorMessage, "error");
                
                // If no files were uploaded, delete the empty folder
                if (uploadedCount === 0 && files.length > 0) {
                    deleteEmptyFolder(folderId, folderName);
                }
            }
            
            // Hide progress container after a delay
            setTimeout(() => {
                $('#upload-progress-container').addClass('d-none');
                $('#upload-progress-list').empty();
                pinProgressContainer(false);
            }, 1000);
            
            // Update storage information in header
            if (typeof window.updateStorageConfig === 'function') {
                window.updateStorageConfig();
            }
            
            // Trigger storage update event
            $(document).trigger('storageUpdated');
            
            // Auto-expand and select the last created folder (only if uploads succeeded)
            if (uploadedCount > 0 && lastCreatedFolder && typeof window.expandAndSelectFolder === 'function') {
                window.expandAndSelectFolder(lastCreatedFolder.id, lastCreatedFolder.name);
                lastCreatedFolder = null; // Clear after use
            } else if (uploadedCount === 0) {
                // Clear lastCreatedFolder if we deleted it
                lastCreatedFolder = null;
            }
            
            // Refresh document list (full file-list container to toggle empty state correctly)
            if (typeof window.loadDocuments === 'function') {
                window.loadDocuments();
            } else {
                refreshDocumentList();
            }
        },
        error: function(xhr, status, errorThrown) {
            // Helper function to format failed files with their error messages
            function formatFailedFiles(failedFiles) {
                if (!failedFiles || failedFiles.length === 0) {
                    return '';
                }
                
                const displayFiles = failedFiles.slice(0, 5);
                const remainingCount = failedFiles.length - displayFiles.length;
                
                let formattedErrors = displayFiles.map(file => {
                    const fileName = file.name || 'Unknown file';
                    const errorMsg = file.error || 'Unknown error';
                    return `${fileName}: ${errorMsg}`;
                }).join('<br>');
                
                if (remainingCount > 0) {
                    formattedErrors += `<br>... and ${remainingCount} more file${remainingCount > 1 ? 's' : ''}`;
                }
                
                return formattedErrors;
            }
            
            let errorMessage = 'Upload failed';
            
            try {
                const errorResponse = JSON.parse(xhr.responseText);
                
                if (errorResponse.message) {
                    errorMessage = errorResponse.message;
                } else if (errorResponse.error) {
                    errorMessage = errorResponse.error;
                }
                
                // If there are failed_files in the error response, format them properly
                if (errorResponse.failed_files && errorResponse.failed_files.length > 0) {
                    const failedDetails = formatFailedFiles(errorResponse.failed_files);
                    if (errorMessage === 'Upload failed' || !errorMessage.includes('Failed files')) {
                        const failedCount = errorResponse.failed_files.length;
                        errorMessage = `Upload failed. ${failedCount} file${failedCount > 1 ? 's' : ''} had errors:<br>${failedDetails}`;
                    } else if (!errorMessage.includes(failedDetails)) {
                        // Append failed details if not already in message
                        errorMessage += `<br><br>Failed files:<br>${failedDetails}`;
                    }
                }
            } catch (e) {
                showNotification("Could not parse error response", "error");
            }
            
            showNotification(errorMessage, "error");
            
            // If upload request failed completely, delete the empty folder
            deleteEmptyFolder(folderId, folderName);
            
            // Hide progress container
            $('#upload-progress-container').addClass('d-none');
            $('#upload-progress-list').empty();
            pinProgressContainer(false);
        }
    });
}

// Function for direct file upload (non-folder uploads)
function uploadFilesDirectly(files) {
    // Create FormData
    const formData = new FormData();
    
    // Append each file - use 'file' as the field name to match the API expectation
    files.forEach(file => {
        formData.append('file', file);
        
        // For folder uploads, preserve the relative path
        if (file.webkitRelativePath) {
            formData.append('relative_paths', file.webkitRelativePath);
        }
    });

    // Get current folder ID from tracked context or URL
    let parentFolderId = null;
    
    // First check if we have a tracked folder context (from file explorer)
    if (window.currentFolderId) {
        parentFolderId = window.currentFolderId;
    } else {
        // Fallback to URL detection for direct folder navigation
        const pathname = window.location.pathname;
        const folderIdRegex = /\/dataroom\/folders\/([a-f0-9-]+)\/?/;
        const folderIdMatch = pathname.match(folderIdRegex);
        
        if (folderIdMatch && folderIdMatch[1]) {
            parentFolderId = folderIdMatch[1];
        }
    }
    
    // Append folder ID if we have one
    if (parentFolderId) {
        formData.append('parent_folder_id', parentFolderId);
    } else {
        console.log('Uploading to root folder');
    } 

    // Show upload progress container
    $('#upload-progress-container').removeClass('d-none');
    pinProgressContainer(true);
    $('#upload-progress-list').empty();

    // Create progress items
    files.forEach(file => {
        const progressId = 'progress-' + Math.random().toString(36).substr(2, 9);
        const displayPath = file.webkitRelativePath || file.name;
        
        $('#upload-progress-list').append(`
            <div class="upload-progress-item mb-3 text-s font-weight-regular text-secondary-950" id="${progressId}">
                <div class="d-flex justify-content-between align-items-center mb-1">
                    <small class="text-truncate">${displayPath}</small>
                    <small class="progress-percentage">0%</small>
                </div>
                <div class="progress" style="height: 8px; background-color: var(--primary-25);">
                    <div class="progress-bar" role="progressbar" style="width: 0%; background-color: var(--primary-850);"></div>
                </div>
            </div>
        `);
    });

    // Send the upload request
    $.ajax({
        url: '/dataroom/document/upload/',
        type: 'POST',
        headers: {
            "X-CSRFToken": getCookie("csrftoken"),
        },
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
            
            // Helper function to format failed files with their error messages
            function formatFailedFiles(failedFiles) {
                if (!failedFiles || failedFiles.length === 0) {
                    return '';
                }
                
                // Limit display to first 5 files to avoid overwhelming the notification
                const displayFiles = failedFiles.slice(0, 5);
                const remainingCount = failedFiles.length - displayFiles.length;
                
                let formattedErrors = displayFiles.map(file => {
                    const fileName = file.name || 'Unknown file';
                    const errorMsg = file.error || 'Unknown error';
                    return `${fileName}: ${errorMsg}`;
                }).join('<br>');
                
                if (remainingCount > 0) {
                    formattedErrors += `<br>... and ${remainingCount} more file${remainingCount > 1 ? 's' : ''}`;
                }
                
                return formattedErrors;
            }
            
            // Handle the new response format with uploaded_files and failed_files
            if (response.success && response.uploaded_count > 0) {
                // If there were failed files, show detailed error information
                if (response.failed_count > 0 && response.failed_files && response.failed_files.length > 0) {
                    // Use backend message if available, otherwise construct our own
                    let message = response.message;
                    if (!message || !message.includes('Failed files')) {
                        const successMsg = `${response.uploaded_count} file${response.uploaded_count > 1 ? 's' : ''} uploaded successfully.`;
                        const failedDetails = formatFailedFiles(response.failed_files);
                        message = `${successMsg}<br><br>Failed files:<br>${failedDetails}`;
                    }
                    showNotification(message, 'warning');
                } else {
                    // All files succeeded
                    let message = response.message || `${response.uploaded_count} file${response.uploaded_count > 1 ? 's' : ''} uploaded successfully`;
                    showNotification(message, 'success');
                }
                
                // Hide progress indicators
                $('#upload-progress-container').addClass('d-none');
                $('#upload-progress-list').empty();
                pinProgressContainer(false);
                
                // Update storage information in header
                if (typeof window.updateStorageConfig === 'function') {
                    window.updateStorageConfig();
                }
                
                // Trigger storage update events
                $(document).trigger('uploadComplete');
                $(document).trigger('storageUpdated');
                
                // Reload documents without page refresh (support empty state swaps)
                if (typeof window.loadDocuments === 'function') {
                    window.loadDocuments();
                } else if (typeof loadDocuments === 'function') {
                    loadDocuments();
                } else {
                    refreshDocumentList();
                }
            } else {
                // All files failed or no files uploaded
                let errorMessage = 'Upload failed';
                
                if (response.failed_files && response.failed_files.length > 0) {
                    // Use backend message if available and contains error details
                    if (response.message && response.message.includes('Failed files')) {
                        errorMessage = response.message;
                    } else {
                        // Construct detailed error message from failed_files
                        const failedCount = response.failed_files.length;
                        const failedDetails = formatFailedFiles(response.failed_files);
                        errorMessage = `All ${failedCount} file${failedCount > 1 ? 's' : ''} failed to upload:<br>${failedDetails}`;
                    }
                } else if (response.message) {
                    errorMessage = response.message;
                }
                
                showNotification(errorMessage, 'error');
                $('#upload-progress-container').addClass('d-none');
                $('#upload-progress-list').empty();
                pinProgressContainer(false);
            }
        },
        error: function(xhr, status, error) {
            let errorMessage = 'Upload failed';
            
            // Helper function to format failed files with their error messages
            function formatFailedFiles(failedFiles) {
                if (!failedFiles || failedFiles.length === 0) {
                    return '';
                }
                
                const displayFiles = failedFiles.slice(0, 5);
                const remainingCount = failedFiles.length - displayFiles.length;
                
                let formattedErrors = displayFiles.map(file => {
                    const fileName = file.name || 'Unknown file';
                    const errorMsg = file.error || 'Unknown error';
                    return `${fileName}: ${errorMsg}`;
                }).join('<br>');
                
                if (remainingCount > 0) {
                    formattedErrors += `<br>... and ${remainingCount} more file${remainingCount > 1 ? 's' : ''}`;
                }
                
                return formattedErrors;
            }
            
            try {
                const errorResponse = JSON.parse(xhr.responseText);
                
                // Handle the new error response format
                if (errorResponse.message) {
                    errorMessage = errorResponse.message;
                } else if (errorResponse.error) {
                    errorMessage = errorResponse.error;
                }
                
                // If there are failed_files in the error response, format them properly
                if (errorResponse.failed_files && errorResponse.failed_files.length > 0) {
                    const failedDetails = formatFailedFiles(errorResponse.failed_files);
                    if (errorMessage === 'Upload failed' || !errorMessage.includes('Failed files')) {
                        const failedCount = errorResponse.failed_files.length;
                        errorMessage = `Upload failed. ${failedCount} file${failedCount > 1 ? 's' : ''} had errors:<br>${failedDetails}`;
                    } else if (!errorMessage.includes(failedDetails)) {
                        // Append failed details if not already in message
                        errorMessage += `<br><br>Failed files:<br>${failedDetails}`;
                    }
                }

            } catch (e) {
                showNotification("Could not parse error response", "error");
                // Fallback to the original error message
                if (xhr.responseJSON?.error) {
                    errorMessage = xhr.responseJSON.error;
                }
            }
            
            showNotification(errorMessage, 'error');
            $('#upload-progress-container').addClass('d-none');
            $('#upload-progress-list').empty();
            pinProgressContainer(false);
        }
    });
}



// Function to refresh document list when loadDocuments isn't available
window.refreshDocumentList = function() {
    
    // Get the current folder ID from tracked context or URL
    let requestUrl;
    
    // First check if we have a tracked folder context (from file explorer)
    if (window.currentFolderId) {
        requestUrl = `/dataroom/folders/${window.currentFolderId}/`;
    } else {
        // Fallback to URL detection for direct folder navigation
        const pathname = window.location.pathname;
        const folderIdMatch = pathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\//);
        if (folderIdMatch && folderIdMatch[1]) {
            // We're in a specific folder
            const folderId = folderIdMatch[1];
            requestUrl = `/dataroom/folders/${folderId}/`;
        } else {
            // We're at dataroom root
            requestUrl = `/dataroom/`;
        }
    }
    
    // Fetch the updated document list
    $.ajax({
        url: requestUrl,
        method: "GET",
        success: function(html) {
            // Replace the whole file-list container so empty state toggles correctly
            const parser = new DOMParser();
            const doc = parser.parseFromString(html, 'text/html');
            const newContainer = doc.querySelector('#file-list-container');
            const currentContainer = document.querySelector('#file-list-container');
            if (newContainer && currentContainer) {
                currentContainer.innerHTML = newContainer.innerHTML;
            } else {
                // Fallback to tbody replacement
                const newTbody = $(doc).find('tbody').html();
                if (newTbody) $('tbody').html(newTbody);
            }
            
            // Reinitialize tooltips and any other required components
            if (typeof $ !== 'undefined' && typeof $.fn.tooltip !== 'undefined') {
                $('[data-bs-toggle="tooltip"]').tooltip();
            }
            if (typeof window.reinitializeFileListEventHandlers === 'function') {
                window.reinitializeFileListEventHandlers();
            }
            
            // Reinitialize translate and summarize button handlers
            if (typeof window.WaafirDocumentTranslate !== 'undefined' && typeof window.WaafirDocumentTranslate.init === 'function') {
                window.WaafirDocumentTranslate.init();
            }
            if (typeof window.WaafirDocumentSummary !== 'undefined' && typeof window.WaafirDocumentSummary.init === 'function') {
                window.WaafirDocumentSummary.init();
            }
        },
        error: function(xhr, status, error) {
            console.error("[DEBUG] Failed to refresh document list:", error);
        }
    });
};

// Pin progress container to top-right without changing logic
function pinProgressContainer(pin) {
    const el = document.getElementById('upload-progress-container');
    if (!el) return;
    if (pin) {
        el.classList.add('upload-progress-floating');
    } else {
        el.classList.remove('upload-progress-floating');
    }
}

// Initialize file uploader
function initializeUploader() {
    
    const dropzone = $('#dropzone');
    const uploadModal = $('#upload-modal');
    const filePreview = $('#file-preview');
    const uploadOptions = $('#upload-options');
    const dropzoneMessage = $('.dropzone-message');
    const uploadLoading = $('#upload-loading');
    const fileInput = $('#file-upload-input');
    const folderInput = $('#folder-upload-input');

    // Sync max file size from dataroom configuration
    syncMaxFileSize();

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
            
        if (!files || files.length === 0) {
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

    // Handle dropped items globally (show modal after processing)
    function handleDroppedItemsGlobally(items) {
        
        const allFiles = [];
        const promises = [];
        
        for (let i = 0; i < items.length; i++) {
            const item = items[i];
            
            if (item.kind === 'file') {
                const entry = item.webkitGetAsEntry();
                
                if (entry) {
                    if (entry.isFile) {
                        // Handle single file
                        promises.push(new Promise((resolve) => {
                            entry.file((file) => {
                                allFiles.push(file);
                                resolve();
                            });
                        }));
                    } else if (entry.isDirectory) {
                        // Handle directory
                        promises.push(readDirectory(entry, entry.name, allFiles));
                    }
                }
            }
        }
        
        // Wait for all files to be processed
        Promise.all(promises).then(() => {
            
            if (allFiles.length > 0) {
                // Check if modal is already open - if so, append files instead of clearing
                const isModalOpen = $('#upload-modal').hasClass('show');
                
                if (!isModalOpen) {
                    // Clear existing files only if modal is not open
                    selectedFiles.clear();
                }
                
                // Add each file with unique ID
                allFiles.forEach(file => {
                    const fileId = generateUniqueId();
                    selectedFiles.set(fileId, file);
                });
                
                // Show modal with files preserved and update preview
                FileUploader.showUploadModal(true);
                updateFilePreview();
            } else {
                showNotification('No files found in the dropped folder', 'warning');
            }
        }).catch((error) => {
            console.error("[DEBUG] Error processing globally dropped items:", error);
            showNotification('Error processing dropped items', 'error');
        });
    }
    
    // Process files globally (show modal after processing)
    function processFilesGlobally(files) {
        
        if (!files || files.length === 0) {
            return;
        }
        
        // Check if modal is already open - if so, append files instead of clearing
        const isModalOpen = $('#upload-modal').hasClass('show');
        
        if (!isModalOpen) {
            // Clear existing files only if modal is not open
            selectedFiles.clear();
        }
        
        // Add each file with unique ID
        Array.from(files).forEach(file => {
            const fileId = generateUniqueId();
            selectedFiles.set(fileId, file);
        });
        
        // Show modal with files preserved and update preview
        FileUploader.showUploadModal(true);
        updateFilePreview();
    }

    // Handle dropped items (files and folders) using DataTransferItem API
    function handleDroppedItems(items) {
        
        const allFiles = [];
        const promises = [];
        
        // Show loading indicator (but keep file preview visible if files already exist)
        uploadLoading.removeClass('d-none');
        if (selectedFiles.size === 0) {
            uploadOptions.addClass('d-none');
        }
        
        for (let i = 0; i < items.length; i++) {
            const item = items[i];
            
            if (item.kind === 'file') {
                const entry = item.webkitGetAsEntry();
                
                if (entry) {
                    if (entry.isFile) {
                        // Handle single file
                        promises.push(new Promise((resolve) => {
                            entry.file((file) => {
                                allFiles.push(file);
                                resolve();
                            });
                        }));
                    } else if (entry.isDirectory) {
                        // Handle directory
                        promises.push(readDirectory(entry, entry.name, allFiles));
                    }
                }
            }
        }
        
        // Wait for all files to be processed
        Promise.all(promises).then(() => {
            
            if (allFiles.length > 0) {
                // Hide loading and process files (dragdrop source will append, not replace)
                uploadLoading.addClass('d-none');
                processFiles(allFiles, 'dragdrop');
            } else {
                uploadLoading.addClass('d-none');
                if (selectedFiles.size === 0) {
                    uploadOptions.removeClass('d-none');
                }
                showNotification('No files found in the dropped folder', 'warning');
            }
        }).catch((error) => {
            uploadLoading.addClass('d-none');
            if (selectedFiles.size === 0) {
                uploadOptions.removeClass('d-none');
            }
            showNotification('Error processing dropped items', 'error');
        });
    }

    // Recursively read directory contents
    function readDirectory(directoryEntry, basePath, allFiles) {
        return new Promise((resolve, reject) => {
            const reader = directoryEntry.createReader();
            
            function readEntries() {
                reader.readEntries((entries) => {
                    if (entries.length === 0) {
                        // No more entries
                        resolve();
                        return;
                    }
                    
                    const promises = [];
                    
                    entries.forEach((entry, index) => {
                        
                        if (entry.isFile) {
                            // Handle file
                            promises.push(new Promise((fileResolve) => {
                                entry.file((file) => {
                                    // Construct proper relative path using the base path and entry's full path
                                    const fullPath = entry.fullPath.substring(1); // Remove leading slash
                                            
                                    // The relative path should be the full path from the dropped root
                                    const relativePath = fullPath;
                                    
                                    // Create a new File object with the correct webkitRelativePath
                                    const fileWithPath = new File([file], file.name, {
                                        type: file.type,
                                        lastModified: file.lastModified
                                    });
                                    
                                    // Manually set the webkitRelativePath property
                                    Object.defineProperty(fileWithPath, 'webkitRelativePath', {
                                        value: relativePath,
                                        writable: false,
                                        configurable: false
                                    });
                                    
                                    allFiles.push(fileWithPath);
                                    fileResolve();
                                });
                            }));
                        } else if (entry.isDirectory) {
                            // Handle subdirectory
                            promises.push(readDirectory(entry, basePath, allFiles));
                        }
                    });
                    
                    Promise.all(promises).then(() => {
                        // Continue reading more entries (directories can have many entries)
                        readEntries();
                    }).catch(reject);
                }, reject);
            }
            
            readEntries();
        });
    }

    // Handle direct file selection
    fileInput.off('change').on('change', function() {   
        if (this.files && this.files.length > 0) {
            processFiles(this.files, 'direct');
        }
    });

    folderInput.off('change').on('change', function() {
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
        selectedFiles.delete(fileId);
        updateFilePreview();
    });

    // Clear all files
    $('#clear-all').off('click').on('click', function() {
        selectedFiles.clear();
        updateFilePreview();
        fileInput.val('');
        folderInput.val('');
    });

    // Global drag and drop setup - allow dropping anywhere on the page
    // Prevent default behavior for all drag events on the entire document
    ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
        document.addEventListener(eventName, preventDefaults, false);
    });

    // Global drag enter - detect when files are being dragged over the page
    document.addEventListener('dragenter', function(e) {
        dragCounter++;
        
        // Check if we're dragging files (not just text or other elements)
        if (e.dataTransfer && e.dataTransfer.types && e.dataTransfer.types.includes('Files')) {
            isDraggingFiles = true;
            
            // Add global drag overlay/indication
            if (!$('#global-drag-overlay').length) {
                $('body').append(`
                    <div id="global-drag-overlay" class="global-drag-overlay text-l font-weight-semibold">
                        <div class="global-drag-overlay-message d-flex align-items-center justify-content-center gap-3">
                            <img src="/static/assets/images/new-icons/folder-upload.svg" alt="upload">
                            Drop files anywhere to upload
                        </div>
                    </div>
                `);
            }
        }
    }, false);

    // Global drag over
    document.addEventListener('dragover', function(e) {
        if (isDraggingFiles) {
            e.dataTransfer.dropEffect = 'copy';
        }
    }, false);

    // Global drag leave
    document.addEventListener('dragleave', function(e) {
        dragCounter--;
        
        // Only remove overlay when we've left the entire document
        if (dragCounter === 0) {
            isDraggingFiles = false;
            $('#global-drag-overlay').remove();
        }
    }, false);

    // Global drop handler - works anywhere on the page
    document.addEventListener('drop', function(e) {
        dragCounter = 0;
        isDraggingFiles = false;
        $('#global-drag-overlay').remove();
        
        // Check if files were dropped
        if (e.dataTransfer && (e.dataTransfer.files.length > 0 || e.dataTransfer.items.length > 0)) {
            
            // Process the dropped files first, then show modal
            if (e.dataTransfer.items) {
                handleDroppedItemsGlobally(e.dataTransfer.items);
            } else {
                const droppedFiles = e.dataTransfer.files;
                if (droppedFiles && droppedFiles.length > 0) {
                    processFilesGlobally(droppedFiles);
                }
            }
        }
    }, false);

    // Specific dropzone handling (for when modal is already open)
    // Highlight dropzone on drag when modal is visible
    dropzone[0].addEventListener('dragenter', function(e) {
        if ($('#upload-modal').hasClass('show')) {
            dropzone.addClass('drag-active');
            dropzoneMessage.addClass('opacity-75');
        }
    }, false);
    
    dropzone[0].addEventListener('dragover', function(e) {
        if ($('#upload-modal').hasClass('show')) {
            dropzone.addClass('drag-active');
            dropzoneMessage.addClass('opacity-75');
        }
    }, false);
    
    // Remove dropzone highlight
    dropzone[0].addEventListener('dragleave', function(e) {
        if ($('#upload-modal').hasClass('show')) {
            dropzone.removeClass('drag-active');
            dropzoneMessage.removeClass('opacity-75');
        }
    }, false);
    
    // Handle file drop on dropzone (when modal is open)
    dropzone[0].addEventListener('drop', function(e) {
        if ($('#upload-modal').hasClass('show')) {
            dropzone.removeClass('drag-active');
            dropzoneMessage.removeClass('opacity-75');
            
            // Use DataTransferItem API for better folder support
            if (e.dataTransfer.items) {
                handleDroppedItems(e.dataTransfer.items);
            } else {
                // Fallback for older browsers
                const droppedFiles = e.dataTransfer.files;
                if (droppedFiles && droppedFiles.length > 0) {
                    processFiles(droppedFiles, 'dragdrop');
                }
            }
        }
    }, false);

    // Reset modal when closed
    uploadModal.off('hidden.bs.modal').on('hidden.bs.modal', function() {
        selectedFiles.clear();
        fileInput.val('');
        folderInput.val('');
        filePreview.addClass('d-none');
        uploadOptions.removeClass('d-none');
        uploadLoading.addClass('d-none');
        $('#upload-modal-title').text('Upload Files');
        
        // Clean up any lingering global drag overlay
        $('#global-drag-overlay').remove();
        dragCounter = 0;
        isDraggingFiles = false;
        
        // Ensure backdrop is fully removed and body state is restored
        $('.modal-backdrop').remove();
        $('body').removeClass('modal-open').css('overflow', '').css('padding-right', '');
    });

    // Handle upload button click
    $(document).off('click', '#start-upload').on('click', '#start-upload', function() {
        if (selectedFiles.size > 0) {
            const filesToUpload = Array.from(selectedFiles.values());
            const modal = bootstrap.Modal.getInstance(uploadModal[0]);
            if (modal) {
                modal.hide();
                
                // Ensure backdrop is removed
                setTimeout(() => {
                    $('.modal-backdrop').remove();
                    $('body').removeClass('modal-open').css('overflow', '').css('padding-right', '');
                }, 100);
                
                // Start upload after modal is hidden
                setTimeout(() => {
                    uploadFiles(filesToUpload);
                }, 300);
            } else {
                uploadFiles(filesToUpload);
            }
        }
    });

}

// Export FileUploader object
window.FileUploader = {
    init: function() {
        // Initialize only once
        if (!window.uploaderInitialized) {
            initializeUploader();
            window.uploaderInitialized = true;
        }
    },
    showUploadModal: function(preserveFiles = false) {
        // Reset state (but preserve files if requested)
        if (!preserveFiles) {
            selectedFiles.clear();
        }
        
        $('#file-upload-input, #folder-upload-input').val('');
        
        /*Show appropriate sections based on whether we have files*/
        if (selectedFiles.size > 0) {
            $('#upload-options').addClass('d-none');
            $('#dropzone').addClass('d-none');
            $('#file-preview').removeClass('d-none');
            $('#upload-modal-title').text('Review Files');
        } else {
            $('#upload-options').removeClass('d-none');
            $('#dropzone').removeClass('d-none');
            $('#file-preview').addClass('d-none');
            $('#upload-modal-title').text('Upload Files');
        }
        
        $('#upload-loading').addClass('d-none');
        
        // Show modal
        const modal = new bootstrap.Modal('#upload-modal');
        modal.show();
    }
};

// Initialize when document is ready
$(document).ready(function() {
    FileUploader.init();
    
    // Sync max file size when storage config is updated
    $(document).on('storageUpdated', function() {
        syncMaxFileSize();
        // Re-check file size limits if files are already selected
        if (selectedFiles.size > 0) {
            checkFileSizeLimits();
        }
    });
    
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
            modal.hide();
            // Ensure backdrop is removed
            setTimeout(() => {
                $('.modal-backdrop').remove();
                $('body').removeClass('modal-open').css('overflow', '').css('padding-right', '');
            }, 100);
        }
    });
}); 