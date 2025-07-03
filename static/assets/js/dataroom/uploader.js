// File uploader state
let selectedFiles = new Map();
const MAX_FILE_SIZE = 100 * 1024 * 1024; // 100 MB (configurable)
let uploadSource = 'direct'; // 'direct' or 'dragdrop'

// Global drag state
let dragCounter = 0; // Track drag enter/leave events
let isDraggingFiles = false;

// Utility function to get cookie value
function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== "") {
        const cookies = document.cookie.split(";");
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === name + "=") {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}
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
    const uploadOptions = $('#upload-options');
    const uploadModalTitle = $('#upload-modal-title');
    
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
        uploadOptions.addClass('d-none');
        checkFileSizeLimits();
        uploadModalTitle.text('Review Files');
    } else {
        filePreview.addClass('d-none');
        uploadOptions.removeClass('d-none');
        $('#start-upload').prop('disabled', true);
        uploadModalTitle.text('Upload Files');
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
        // Analyze all relative paths to identify top-level folders
        const topLevelFolders = new Set();
        
        validFiles.forEach(file => {
            if (file.webkitRelativePath && file.webkitRelativePath.includes('/')) {
                const topLevelFolder = file.webkitRelativePath.split('/')[0];
                topLevelFolders.add(topLevelFolder);
            }
        });
        
        console.log("[DEBUG-DETAILED] Detected top-level folders:", Array.from(topLevelFolders));
        
        // Print all the paths for debugging
        console.log("[DEBUG-DETAILED] All relative paths in upload:");
        validFiles.forEach((file, index) => {
            if (file.webkitRelativePath) {
                console.log(`[DEBUG-DETAILED] File ${index}: ${file.webkitRelativePath}`);
            }
        });
        
        if (topLevelFolders.size === 1) {
            // Single folder upload - use existing logic
            const folderName = Array.from(topLevelFolders)[0];
            console.log("[DEBUG-DETAILED] Single folder upload for folder:", folderName);
            
            // If files were skipped, show a more specific notification for folder uploads
            if (skippedFiles.length > 0) {
                const fileText = skippedFiles.length === 1 ? "file" : "files";
                const folderText = `in folder "${folderName}"`;
                showNotification(`${skippedFiles.length} ${fileText} skipped due to size limit ${folderText}`, 'warning');
            }
            
            createTopLevelFolder(folderName, validFiles);
        } else if (topLevelFolders.size > 1) {
            // Multiple folders upload - process each folder separately
            console.log("[DEBUG-DETAILED] Multiple folders detected:", Array.from(topLevelFolders));
            
            // If files were skipped, show a general notification
            if (skippedFiles.length > 0) {
                const fileText = skippedFiles.length === 1 ? "file" : "files";
                showNotification(`${skippedFiles.length} ${fileText} skipped due to size limit`, 'warning');
            }
            
            uploadMultipleFolders(Array.from(topLevelFolders), validFiles);
        } else {
            // No folders detected, treat as regular files
            console.log("[DEBUG-DETAILED] No folder structure detected, treating as regular files");
            uploadFilesDirectly(validFiles);
        }
    } else {
        // Regular file upload
        console.log("[DEBUG-DETAILED] Proceeding with regular file upload");
        uploadFilesDirectly(validFiles);
    }
}

// Handle uploading multiple folders at once
function uploadMultipleFolders(folderNames, allFiles) {
    console.log("[DEBUG-DETAILED] Processing multiple folders:", folderNames);
    
    let completedFolders = 0;
    const totalFolders = folderNames.length;
    let allUploadedCount = 0;
    let allFailedCount = 0;
    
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
    
    console.log("[DEBUG-DETAILED] Files grouped by folder:");
    filesByFolder.forEach((files, folderName) => {
        console.log(`[DEBUG-DETAILED] Folder "${folderName}": ${files.length} files`);
    });
    
    // Show initial progress
    $('#upload-progress-container').removeClass('d-none');
    $('#upload-progress-list').empty();
    
    // Function to handle completion of all folders
    function handleAllFoldersComplete() {
        console.log("[DEBUG-DETAILED] All folders processed. Total uploaded:", allUploadedCount, "Total failed:", allFailedCount);
        
        if (allUploadedCount > 0) {
            let message = `${allUploadedCount} files uploaded successfully from ${totalFolders} folders`;
            if (allFailedCount > 0) {
                showNotification(message + ` (${allFailedCount} files failed)`, 'warning');
            } else {
                showNotification(message, 'success');
            }
        } else {
            showNotification('Failed to upload files from folders', 'error');
        }
        
        // Hide progress container after a delay
        setTimeout(() => {
            $('#upload-progress-container').addClass('d-none');
            $('#upload-progress-list').empty();
        }, 1000);
        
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
        
        console.log(`[DEBUG-DETAILED] Processing folder ${index + 1}/${totalFolders}: ${folderName} with ${folderFiles.length} files`);
        
        // Add progress indicator for this folder
        const filesList = folderFiles.map(file => `<li class="small text-muted">${file.webkitRelativePath || file.name}</li>`).join('');
        $('#upload-progress-list').append(`
            <div class="upload-progress-item mb-3" id="folder-${index}">
                <div class="d-flex justify-content-between align-items-center mb-1">
                    <small class="text-truncate">Creating folder: ${folderName}</small>
                    <small class="progress-percentage">...</small>
                </div>
                <div class="progress" style="height: 4px;">
                    <div class="progress-bar progress-bar-striped progress-bar-animated" role="progressbar" style="width: 100%"></div>
                </div>
                <div class="mt-1">
                    <small class="text-muted">Files (${folderFiles.length}):</small>
                    <ul class="mb-0 ps-3">
                        ${filesList}
                    </ul>
                </div>
            </div>
        `);
        
        // Create folder and upload files, then process next folder
        createTopLevelFolderWithCallback(folderName, folderFiles, (uploadedCount, failedCount) => {
            allUploadedCount += uploadedCount;
            allFailedCount += failedCount;
            completedFolders++;
            
            // Process next folder
            processNextFolder(index + 1);
        });
    }
    
    // Start processing folders
    processNextFolder(0);
}

// Create the top-level folder with callback support (for multiple folder uploads)
function createTopLevelFolderWithCallback(folderName, files, onComplete) {
    console.log("[DEBUG-DETAILED] Creating top-level folder with callback:", folderName);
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
    
    // Prepare data for folder creation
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

    // Handle failed folder creation
    function handleFolderCreationFailure(errorMessage) {
        console.log("[DEBUG-CRITICAL] Folder creation failed for", folderName);
        onComplete(0, files.length); // 0 uploaded, all failed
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
            console.log("[DEBUG-DETAILED] Folder creation response for", folderName, ":", JSON.stringify(response));
            
            if (response.status === 'success' && response.folder?.id) {
                console.log("[DEBUG-DETAILED] Folder created successfully, ID:", response.folder.id);
                uploadFilesToFolderWithCallback(files, response.folder.id, folderName, onComplete);
            } else {
                console.error("[DEBUG-DETAILED] Unexpected response format:", response);
                handleFolderCreationFailure("Failed to create folder: " + (response.message || "Unknown error"));
            }
        },
        error: function(xhr) {
            console.error("[DEBUG-DETAILED] Folder creation failed for", folderName, ". Status:", xhr.status);
            console.error("[DEBUG-DETAILED] Response text:", xhr.responseText);
            handleFolderCreationFailure("Failed to create folder: " + (xhr.responseJSON?.message || xhr.statusText || "Unknown error"));
        }
    });
}

// Create the top-level folder and then upload files (original function)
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

// Upload files to a specific folder with callback support (for multiple folder uploads)
function uploadFilesToFolderWithCallback(files, folderId, folderName, onComplete) {
    console.log("[DEBUG-DETAILED] Uploading files to folder ID with callback:", folderId);
    console.log("[DEBUG-DETAILED] Folder name:", folderName);
    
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
    
    console.log("[DEBUG-DETAILED] Files grouped by folder structure:", filesByFolder);
    console.log("[DEBUG-DETAILED] All relative paths:", relativePaths);
    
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
    const originalPathname = window.location.pathname;
    const originalFolderIdMatch = originalPathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\/?/);
    if (originalFolderIdMatch && originalFolderIdMatch[1]) {
        const originalParentId = originalFolderIdMatch[1];
        formData.append('original_parent_id', originalParentId);
        console.log(`[DEBUG-DETAILED] Adding original parent folder ID: ${originalParentId}`);
    }

    // Add current URL to help server understand context
    formData.append('current_url', window.location.pathname);
    
    console.log(`[DEBUG-DETAILED] Sending batch upload request for ${files.length} files`);
    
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
            console.log("[DEBUG-DETAILED] Batch upload successful for", folderName, ". Response:", JSON.stringify(response));
            
            if (response.success) {
                onComplete(response.uploaded_count || 0, response.failed_count || 0);
            } else {
                console.error("[DEBUG-DETAILED] Upload failed for", folderName);
                onComplete(0, files.length);
            }
        },
        error: function(xhr, status, errorThrown) {
            console.error(`[DEBUG-DETAILED] Batch upload failed for ${folderName}. Status: ${status}, Error: ${errorThrown}`);
            onComplete(0, files.length);
        }
    });
}

// Upload files to a specific folder (original function)
function uploadFilesToFolder(files, folderId, folderName) {
    console.log("[DEBUG-DETAILED] Uploading files to folder ID:", folderId);
    console.log("[DEBUG-DETAILED] Original folder name:", folderName);
    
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
    
    console.log("[DEBUG-DETAILED] Files grouped by folder structure:", filesByFolder);
    console.log("[DEBUG-DETAILED] All relative paths:", relativePaths);
    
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
    const originalPathname = window.location.pathname;
    const originalFolderIdMatch = originalPathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\/?/);
    if (originalFolderIdMatch && originalFolderIdMatch[1]) {
        const originalParentId = originalFolderIdMatch[1];
        formData.append('original_parent_id', originalParentId);
        console.log(`[DEBUG-DETAILED] Adding original parent folder ID: ${originalParentId}`);
    }

    // Add current URL to help server understand context
    formData.append('current_url', window.location.pathname);
    
    console.log(`[DEBUG-DETAILED] Sending batch upload request for ${files.length} files`);
    
    // Log form data content (excluding files for brevity)
    console.log('[DEBUG-DETAILED] FormData entries (excluding files):');
    for (const pair of formData.entries()) {
        if (pair[1] instanceof File) {
            console.log(`[DEBUG-DETAILED] Form field: ${pair[0]}, value: [File] ${pair[1].name}`);
        } else {
            console.log(`[DEBUG-DETAILED] Form field: ${pair[0]}, value: ${pair[1]}`);
        }
    }
    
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
            console.log("[DEBUG-DETAILED] Batch upload successful. Response:", JSON.stringify(response));
            
            if (response.success && response.uploaded_count > 0) {
                showNotification(`${response.uploaded_count} files uploaded to Folder: ${folderName}`, "success");
                
                if (response.failed_count > 0) {
                    console.log("[DEBUG-DETAILED] Some files failed:", response.failed_files);
                    showNotification(`Note: ${response.failed_count} files failed to upload`, "warning");
                }
            } else {
                showNotification("Failed to upload files", "error");
                if (response.failed_files) {
                    console.error("[DEBUG-DETAILED] Failed files:", response.failed_files);
                }
            }
            
            // Hide progress container after a delay
            setTimeout(() => {
                $('#upload-progress-container').addClass('d-none');
                $('#upload-progress-list').empty();
            }, 1000);
            
            // Update storage information in header
            if (typeof window.updateStorageConfig === 'function') {
                window.updateStorageConfig();
                console.log("[DEBUG-DETAILED] Storage configuration updated after batch upload");
            }
            
            // Trigger storage update event
            $(document).trigger('storageUpdated');
            
            // Refresh document list
            refreshDocumentList();
        },
        error: function(xhr, status, errorThrown) {
            console.error(`[DEBUG-DETAILED] Batch upload failed. Status: ${status}, Error: ${errorThrown}`);
            console.error(`[DEBUG-DETAILED] Error response:`, xhr.responseText);
            
            try {
                const errorResponse = JSON.parse(xhr.responseText);
                console.error(`[DEBUG-DETAILED] Parsed error:`, JSON.stringify(errorResponse));
                
                if (errorResponse.failed_files && errorResponse.failed_files.length > 0) {
                    console.error(`[DEBUG-DETAILED] Failed files:`, errorResponse.failed_files);
                }
            } catch (e) {
                console.error(`[DEBUG-DETAILED] Could not parse error response`);
            }
            
            showNotification("Upload failed", "error");
            
            // Hide progress container
            $('#upload-progress-container').addClass('d-none');
            $('#upload-progress-list').empty();
        }
    });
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
                
                // Update storage information in header
                if (typeof window.updateStorageConfig === 'function') {
                    window.updateStorageConfig();
                    console.log("[DEBUG-DETAILED] Storage configuration updated after direct upload");
                }
                
                // Trigger storage update events
                $(document).trigger('uploadComplete');
                $(document).trigger('storageUpdated');
                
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

    // Handle dropped items globally (show modal after processing)
    function handleDroppedItemsGlobally(items) {
        console.log("[DEBUG] Handling dropped items globally:", items.length);
        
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
                                console.log("[DEBUG] Single file globally:", file.name);
                                allFiles.push(file);
                                resolve();
                            });
                        }));
                    } else if (entry.isDirectory) {
                        // Handle directory
                        console.log("[DEBUG] Directory detected globally:", entry.name);
                        promises.push(readDirectory(entry, entry.name, allFiles));
                    }
                }
            }
        }
        
        // Wait for all files to be processed
        Promise.all(promises).then(() => {
            console.log("[DEBUG] All dropped items processed globally. Total files:", allFiles.length);
            
            if (allFiles.length > 0) {
                // Clear any existing files first
                selectedFiles.clear();
                
                // Add each file with unique ID
                allFiles.forEach(file => {
                    const fileId = generateUniqueId();
                    selectedFiles.set(fileId, file);
                    console.log("[DEBUG] Added file globally:", file.name, "ID:", fileId);
                });
                
                // Show modal with files preserved and update preview
                FileUploader.showUploadModal(true);
                updateFilePreview();
            } else {
                console.log("[DEBUG] No files found in globally dropped items");
                showNotification('No files found in the dropped folder', 'warning');
            }
        }).catch((error) => {
            console.error("[DEBUG] Error processing globally dropped items:", error);
            showNotification('Error processing dropped items', 'error');
        });
    }
    
    // Process files globally (show modal after processing)
    function processFilesGlobally(files) {
        console.log("[DEBUG] Processing files globally:", files.length);
        
        if (!files || files.length === 0) {
            console.log("[DEBUG] No files to process globally");
            return;
        }
        
        // Clear any existing files first
        selectedFiles.clear();
        
        // Add each file with unique ID
        Array.from(files).forEach(file => {
            const fileId = generateUniqueId();
            selectedFiles.set(fileId, file);
            console.log("[DEBUG] Added file globally:", file.name, "ID:", fileId);
        });
        
        // Show modal with files preserved and update preview
        FileUploader.showUploadModal(true);
        updateFilePreview();
    }

    // Handle dropped items (files and folders) using DataTransferItem API
    function handleDroppedItems(items) {
        console.log("[DEBUG] Handling dropped items:", items.length);
        
        const allFiles = [];
        const promises = [];
        
        // Show loading indicator
        uploadLoading.removeClass('d-none');
        uploadOptions.addClass('d-none');
        
        for (let i = 0; i < items.length; i++) {
            const item = items[i];
            
            if (item.kind === 'file') {
                const entry = item.webkitGetAsEntry();
                
                if (entry) {
                    if (entry.isFile) {
                        // Handle single file
                        promises.push(new Promise((resolve) => {
                            entry.file((file) => {
                                console.log("[DEBUG] Single file:", file.name);
                                allFiles.push(file);
                                resolve();
                            });
                        }));
                    } else if (entry.isDirectory) {
                        // Handle directory
                        console.log("[DEBUG] Directory detected:", entry.name);
                        promises.push(readDirectory(entry, entry.name, allFiles));
                    }
                }
            }
        }
        
        // Wait for all files to be processed
        Promise.all(promises).then(() => {
            console.log("[DEBUG] All dropped items processed. Total files:", allFiles.length);
            
            // Log all collected files for debugging
            console.log("[DEBUG] All collected files:");
            allFiles.forEach((file, index) => {
                console.log(`[DEBUG] File ${index}: ${file.name}, webkitRelativePath: ${file.webkitRelativePath || 'none'}`);
            });
            
            if (allFiles.length > 0) {
                // Hide loading and process files
                uploadLoading.addClass('d-none');
                processFiles(allFiles, 'dragdrop');
            } else {
                console.log("[DEBUG] No files found in dropped items");
                uploadLoading.addClass('d-none');
                uploadOptions.removeClass('d-none');
                showNotification('No files found in the dropped folder', 'warning');
            }
        }).catch((error) => {
            console.error("[DEBUG] Error processing dropped items:", error);
            uploadLoading.addClass('d-none');
            uploadOptions.removeClass('d-none');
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
                    <div id="global-drag-overlay" class="global-drag-overlay">
                        <div class="global-drag-overlay-message">
                            <i class="bi bi-cloud-upload-fill"></i>
                            Drop files anywhere to uploads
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
            console.log("[DEBUG] Files dropped globally on the page");
            
            // Process the dropped files first, then show modal
            if (e.dataTransfer.items) {
                console.log("[DEBUG] Processing", e.dataTransfer.items.length, "dropped items globally");
                handleDroppedItemsGlobally(e.dataTransfer.items);
            } else {
                const droppedFiles = e.dataTransfer.files;
                if (droppedFiles && droppedFiles.length > 0) {
                    console.log("[DEBUG] Processing", droppedFiles.length, "dropped files globally (fallback)");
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
            
            console.log("[DEBUG] Files dropped on dropzone");
            
            // Use DataTransferItem API for better folder support
            if (e.dataTransfer.items) {
                handleDroppedItems(e.dataTransfer.items);
            } else {
                // Fallback for older browsers
                const droppedFiles = e.dataTransfer.files;
                if (droppedFiles && droppedFiles.length > 0) {
                    console.log("[DEBUG] Processing", droppedFiles.length, "dropped files (dropzone fallback)");
                    processFiles(droppedFiles, 'dragdrop');
                }
            }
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
        
        // Clean up any lingering global drag overlay
        $('#global-drag-overlay').remove();
        dragCounter = 0;
        isDraggingFiles = false;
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
    showUploadModal: function(preserveFiles = false) {
        console.log("[DEBUG] Showing upload modal, preserveFiles:", preserveFiles);
        
        // Reset state (but preserve files if requested)
        if (!preserveFiles) {
            selectedFiles.clear();
        }
        
        $('#file-upload-input, #folder-upload-input').val('');
        
        /*Show appropriate sections based on whether we have files*/
        if (selectedFiles.size > 0) {
            $('#upload-options').addClass('d-none');
            $('#file-preview').removeClass('d-none');
            $('#upload-modal-title').text('Review Files');
        } else {
            $('#upload-options').removeClass('d-none');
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