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

// Handle favorite toggling
window.toggleFavorite = function (documentId) {
  $.ajax({
    url: `/dataroom/document/${documentId}/toggle-favorite/`,
    method: "POST",
    headers: {
      "X-CSRFToken": getCookie("csrftoken"),
    },
    success: function (data) {
      // Update favorite button in the list
      const listBtn = $(`.favorite-btn[data-document-id="${documentId}"]`);
      const icon = listBtn.find("i");
      if (data.is_favorite) {
        icon.removeClass("bi-star").addClass("bi-star-fill text-warning");
        listBtn.attr("title", "Remove from favorites");
      } else {
        icon.removeClass("bi-star-fill text-warning").addClass("bi-star");
        listBtn.attr("title", "Add to favorites");
      }

      // Update favorite button in the modal if it's open
      if (window.state.currentDocumentId === documentId) {
        const modalBtn = $("#document-review-modal .favorite-btn");
        const modalIcon = modalBtn.find("i");
        const modalText = modalBtn.find("span");
        if (data.is_favorite) {
          modalIcon
            .removeClass("bi-star")
            .addClass("bi-star-fill text-warning");
          modalText.text("Remove from favorites");
        } else {
          modalIcon
            .removeClass("bi-star-fill text-warning")
            .addClass("bi-star");
          modalText.text("Add to favorites");
        }
      }

      // If we're on the favorites page and unfavoriting, remove the row
      if (
        window.location.pathname.includes("/favorites/") &&
        !data.is_favorite
      ) {
        const row = listBtn.closest("tr");
        row.fadeOut(300, function () {
          row.remove();
          if ($("tbody tr").length === 0) {
            $("tbody").html(`
                            <tr>
                                <td colspan="5" class="text-center py-5">
                                    <div class="text-muted">
                                        <i class="bi bi-star display-4 d-block mb-3"></i>
                                        <p class="mb-0">No favorite documents yet</p>
                                        <small class="text-muted">Mark documents as favorites to see them here</small>
                                    </div>
                                </td>
                            </tr>
                        `);
          }
        });
      }

      // Update favorites section if it exists
      const $favoritesSection = $("#favorites-section");
      if ($favoritesSection.length) {
        loadFavorites();
      }

      // Reinitialize tooltips
      $('[data-bs-toggle="tooltip"]').tooltip();
    },
    error: function () {
      showNotification("Failed to update favorite status");
    },
  });
};

// Load favorites
function loadFavorites() {
  $.get("/dataroom/favorites/")
    .done(function (data) {
      const $favoritesList = $("#favorites-list");
      const $favoritesSection = $("#favorites-section");
      
      if (data.favorites && data.favorites.length > 0) {
        $favoritesList.html(
          data.favorites
            .map(
              (doc) => `
                    <div class="col-md-4 col-lg-3">
                        <div class="card h-100 border-0 shadow-sm">
                            <div class="card-body">
                                <div class="d-flex align-items-center mb-3">
                                    <div class="rounded-circle bg-light d-flex align-items-center justify-content-center me-3" 
                                         style="width: 40px; height: 40px;">
                                        <i class="bi ${doc.icon_class}" style="font-size: 18px;"></i>
                                    </div>
                                    <div class="text-truncate">
                                        <h6 class="mb-0 text-truncate" title="${doc.document_name}">${doc.document_name}</h6>
                                        <small class="text-muted">${doc.document_type}</small>
                                    </div>
                                </div>
                                <div class="d-flex justify-content-between align-items-center">
                                    <button onclick="showDocumentReview('${doc.id}', '${doc.document_name}')" 
                                            class="btn btn-light btn-sm">
                                        <i class="bi bi-eye me-1"></i>
                                        View
                                    </button>
                                    <button onclick="toggleFavorite('${doc.id}')" 
                                            class="btn btn-light btn-sm favorite-btn"
                                            data-document-id="${doc.id}">
                                        <i class="bi bi-star-fill text-warning"></i>
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>
                `
            )
            .join("")
        );
        
        // Show section and ensure content is visible
        $favoritesSection.removeClass("d-none").show();
        $favoritesList.show();
        
        // Update section header to show count
        $("#favorites-count").text(data.favorites.length);
      } else {
        // Show empty state
        $favoritesList.html(`
          <div class="col-12">
            <div class="text-center py-5">
              <div class="text-muted">
                <i class="bi bi-star display-4 d-block mb-3"></i>
                <p class="mb-0">No favorite documents yet</p>
                <small class="text-muted">Mark documents as favorites to see them here</small>
              </div>
            </div>
          </div>
        `);
        
        // Hide section if configured to do so
        if ($favoritesSection.data("hide-when-empty")) {
          $favoritesSection.addClass("d-none");
        } else {
          $favoritesSection.removeClass("d-none").show();
        }
        
        // Update count to zero
        $("#favorites-count").text("0");
      }
    })
    .fail(function () {
      console.error("Failed to load favorites");
      $("#favorites-section").addClass("d-none");
    });
}

// Toggle favorites section visibility
window.toggleFavoritesSection = function () {
  const $section = $("#favorites-section");
  const $content = $("#favorites-list");
  const $button = $section.find("button");
  const $icon = $button.find("i");

  if ($content.is(":visible")) {
    $content.slideUp();
    $icon.removeClass("bi-chevron-up").addClass("bi-chevron-down");
  } else {
    $content.slideDown();
    $icon.removeClass("bi-chevron-down").addClass("bi-chevron-up");
  }
};

$(function () {
  "use strict";

  // Global state
  const state = {
    currentDocumentId: null,
    searchTimeout: null,
    versionFileToUpload: null,
    canPrint: undefined,
    documentPermissions: {},
  };

  // Initialize tooltips
    $('[data-bs-toggle="tooltip"]').tooltip();

    // Initialize modals
    $('.modal').modal({
        backdrop: 'static',
        keyboard: false,
        show: false
    });

    // Initialize toasts
    $('.toast').toast({
        autohide: true,
        delay: 3000
    });

    // Initialize dropdowns that don't already have an instance
    $('[data-bs-toggle="dropdown"]').each(function() {
        if (!bootstrap.Dropdown.getInstance(this)) {
            const dropdown = new bootstrap.Dropdown(this);
            
            // Ensure dropdown is not blocked by overlays
            $(this).on('show.bs.dropdown', function() {
                $('.overlay').css('z-index', '1050');
                $(this).closest('.user-box').css('z-index', '1100');
            });
            
            // Reset z-index when dropdown is hidden
            $(this).on('hide.bs.dropdown', function() {
                $(this).closest('.user-box').css('z-index', '');
            });
        }
    });

    // Only initialize modals that don't already have an instance
  $(".modal").each(function () {
        if (!bootstrap.Modal.getInstance(this)) {
        const modal = new bootstrap.Modal(this);
    
        // Add hidden.bs.modal event handler to clean up state
        $(this).on("hidden.bs.modal", function () {
          if (this.id === "version-description-modal") {
            state.versionFileToUpload = null;
            $("#version-description").val("");
            $("#version-upload").val("");
            $("#version-upload-error")
          .addClass("d-none")
          .find(".error-message")
          .text("");
          } else if (this.id === "version-history-modal") {
            state.currentDocumentId = null;
          } else if (this.id === "create-folder-modal") {
            $("#folder-name").val("");
          } else if (this.id === "delete-confirmation-modal") {
            itemToDelete = null;
          }
        });
        }
  });

  // Only initialize tooltips that don't already have an instance
  $('[data-bs-toggle="tooltip"]').each(function() {
        if (!bootstrap.Tooltip.getInstance(this)) {
            new bootstrap.Tooltip(this);
        }
    });

  // Add global tooltip cleanup function
  window.cleanupTooltips = function() {
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(el => {
      const tooltip = bootstrap.Tooltip.getInstance(el);
      if (tooltip) {
        tooltip.dispose();
      }
    });
  };

  // Add global tooltip reinitialize function
  window.reinitializeTooltips = function() {
    // Clean up existing tooltips first
    window.cleanupTooltips();
    
    // Initialize new tooltips
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(el => {
      if (!bootstrap.Tooltip.getInstance(el)) {
        new bootstrap.Tooltip(el);
      }
    });
  };

  // Only initialize toasts that don't already have an instance
  $(".toast").each(function () {
    if (!bootstrap.Toast.getInstance(this)) {
      new bootstrap.Toast(this);
    }
  });

  // Create Folder Modal Functions
  window.showCreateFolderModal = function () {
    const $modalElement = $("#create-folder-modal");
    if (!$modalElement.length) {
      console.error("Create folder modal element not found");
      return;
    }
    let modal = bootstrap.Modal.getInstance($modalElement[0]);
    if (!modal) {
      modal = new bootstrap.Modal($modalElement[0]);
    }
    
    // Set up one-time focus handler before showing
    const focusHandler = function() {
      const folderNameInput = document.getElementById("folder-name");
      if (folderNameInput) {
        folderNameInput.value = "";
        setTimeout(function() {
          if (folderNameInput) {
            folderNameInput.focus();
            folderNameInput.select();
          }
        }, 250);
      }
      $modalElement.off("shown.bs.modal", focusHandler);
    };
    $modalElement.on("shown.bs.modal", focusHandler);
    
    modal.show();
  };

  window.hideCreateFolderModal = function () {
    const $modalElement = $("#create-folder-modal");
    if (!$modalElement.length) {
      console.error("Create folder modal element not found");
      return;
    }
    const modal = bootstrap.Modal.getInstance($modalElement[0]);
    if (modal) {
      modal.hide();
      $("#folder-name").val("");
    }
  };

  function getCurrentPath() {
    // Check for path parameter in URL (old style)
    const urlParams = new URLSearchParams(window.location.search);
    const pathParam = urlParams.get("path");
    
    if (pathParam) {
      return pathParam;
    }
    
    // Check for folder ID in URL (new style)
    // URL pattern: /dataroom/folders/{id}/
    const urlPath = window.location.pathname;
    const folderMatch = urlPath.match(/\/dataroom\/folders\/([^\/]+)\/?$/);
    
    if (folderMatch && folderMatch[1]) {
      // If we're in a specific folder view, return the folder ID
      return folderMatch[1];
    }
    
    // Default to root path
    return "/";
  }

  // Text field validator based on core/utils/validators.py validate_text_field
  // Make it globally available if not already defined (from base-ui.js)
  if (!window.validateTextField) {
    window.validateTextField = function(value, fieldType = 'general') {
      if (!value) {
        return { isValid: true, error: null };
      }
      
      // Define allowed patterns based on field type (matching Python validator)
      const allowedPatterns = {
        'name': /^[a-zA-Z\s\-\'\.]+$/,  // Letters, spaces, hyphens, apostrophes, periods
        'company_name': /^[a-zA-Z0-9\s\-\'\.\,\&]+$/,  // Letters, numbers, spaces, hyphens, apostrophes, periods, commas, ampersands
        'address': /^[a-zA-Z0-9\s\-\'\.\,\/\#]+$/,  // Letters, numbers, spaces, hyphens, apostrophes, periods, commas, slashes, hash
        'registration_number': /^[a-zA-Z0-9\s\-]+$/,  // Letters, numbers, spaces, hyphens
        'general': /^[a-zA-Z0-9\s\-\'\.\,]+$/  // Default: Letters, numbers, spaces, hyphens, apostrophes, periods, commas
      };
      
      const pattern = allowedPatterns[fieldType] || allowedPatterns['general'];
      
      if (!pattern.test(value)) {
        // Find invalid characters by checking each character against the pattern's character class
        const invalidChars = [];
        const charClassPatterns = {
          'name': /[a-zA-Z\s\-\'\.]/,
          'company_name': /[a-zA-Z0-9\s\-\'\.\,\&]/,
          'address': /[a-zA-Z0-9\s\-\'\.\,\/\#]/,
          'registration_number': /[a-zA-Z0-9\s\-]/,
          'general': /[a-zA-Z0-9\s\-\'\.\,]/
        };
        
        const charPattern = charClassPatterns[fieldType] || charClassPatterns['general'];
        
        for (let char of value) {
          if (!charPattern.test(char)) {
            if (invalidChars.indexOf(char) === -1) {
              invalidChars.push(char);
              if (invalidChars.length >= 3) break;
            }
          }
        }
        
        if (invalidChars.length > 0) {
          const invalidExamples = invalidChars.map(c => `'${c}'`).join(', ');
          return {
            isValid: false,
            error: `Invalid characters found (${invalidExamples}). Only letters, numbers, and common punctuation are allowed.`
          };
        } else {
          return {
            isValid: false,
            error: 'Invalid characters found. Only letters, numbers, and common punctuation are allowed.'
          };
        }
      }
      
      return { isValid: true, error: null };
    };
  }
  
  // Helper function to show field error
  function showFieldError(inputId, errorMessage) {
    const input = document.getElementById(inputId);
    if (!input) return;
    
    const wrapper = input.closest('.col-12') || input.parentElement;
    if (!wrapper) return;
    
    // Remove existing error
    const existingError = wrapper.querySelector('.field-error-message');
    if (existingError) {
      existingError.remove();
    }
    
    // Add error message
    const errorDiv = document.createElement('div');
    errorDiv.className = 'form-text field-error-message';
    errorDiv.style.color = 'var(--error-500)';
    errorDiv.textContent = errorMessage;
    wrapper.appendChild(errorDiv);
    
    // Add error class to input
    input.classList.add('input-border-error');
    input.classList.remove('input-border');
  }
  
  // Helper function to clear field error
  function clearFieldError(inputId) {
    const input = document.getElementById(inputId);
    if (!input) return;
    
    const wrapper = input.closest('.col-12') || input.parentElement;
    if (!wrapper) return;
    
    // Remove error message
    const errorDiv = wrapper.querySelector('.field-error-message');
    if (errorDiv) {
      errorDiv.remove();
    }
    
    // Remove error class from input
    input.classList.remove('input-border-error');
    input.classList.add('input-border');
  }

  window.createFolder = function () {
    const nameInput = document.getElementById("folder-name");
    const name = nameInput ? nameInput.value.trim() : "";
    
    if (!name) {
      showNotification('Please enter a folder name', 'error');
      return;
    }
    
    // Validate folder name
    const validation = window.validateTextField(name, 'general');
    if (!validation.isValid) {
      showFieldError('folder-name', validation.error);
      showNotification(validation.error, 'error');
      return;
    }
    
    clearFieldError('folder-name');

    // Get the current folder ID from tracked context or URL
    let parentFolderId;
    
    // First check if we have a tracked folder context (from file explorer)
    if (window.currentFolderId) {
      parentFolderId = window.currentFolderId;
    } else {
      // Fallback to URL detection for direct folder navigation
      const currentPath = getCurrentPath();
      parentFolderId = currentPath;
    }
    
    // Prepare the data object
    const data = {
      folder_name: name,
      current_path: parentFolderId,
    };
    
    // If the path looks like a UUID (folder ID), send it as folder_id
    if (parentFolderId.match(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i)) {
      data.folder_id = parentFolderId;
    }

    $.ajax({
      url: "/dataroom/folder/create/",
      method: "POST",
      headers: {
        "X-CSRFToken": getCookie("csrftoken"),
      },
      data: data,
      success: function (data) {
        if (data.error) {
          showNotification(data.error);
        } else {
          showNotification("Folder created successfully!", "success");
          
          // Auto-expand and select the newly created folder
          if (data.folder && data.folder.id && typeof window.expandAndSelectFolder === 'function') {
            window.expandAndSelectFolder(data.folder.id, name);
          } else {
            // Fallback: just load documents without refreshing the page
            loadDocuments();
          }
        }
      },
      error: function (e) {
        showNotification(e.responseJSON.message ?? "Failed to create folder. Please try again.");
      },
      complete: function () {
        hideCreateFolderModal();
      },
    });
  };

  // Configuration - exposed globally so uploader.js can access it
  window.UPLOAD_CONFIG = {
    MAX_FILE_SIZE: null, // Will be set dynamically from dataroom settings
    STORAGE_LIMIT: null, // Will be set dynamically from dataroom settings
    USED_STORAGE: null, // Will be set dynamically from dataroom settings
  };

  // Fetch storage info and update config
  function updateStorageConfig() {
    $.get('/dataroom/storage-info/')
        .done(function(data) {
            if (!data || typeof data !== 'object') {
                console.error('Invalid storage data received');
                return;
            }

            // Ensure we have valid numbers for all storage values
            window.UPLOAD_CONFIG.MAX_FILE_SIZE = parseInt(data.max_file_size) || 10 * 1024 * 1024; // Default to 10MB
            window.UPLOAD_CONFIG.STORAGE_LIMIT = parseInt(data.storage_limit) || 1024 * 1024 * 1024; // Default to 1GB
            window.UPLOAD_CONFIG.USED_STORAGE = parseInt(data.used_storage) || 0;
            
            // Format values for display
            const maxFileSizeMB = (window.UPLOAD_CONFIG.MAX_FILE_SIZE / (1024 * 1024)).toFixed(1);
            const usedStorageMB = (window.UPLOAD_CONFIG.USED_STORAGE / (1024 * 1024)).toFixed(1);
            const storageLimitMB = (window.UPLOAD_CONFIG.STORAGE_LIMIT / (1024 * 1024)).toFixed(1);
            
            // Update storage display if elements exist
            const storageUsageDisplay = $('.storage-usage-display');
            if (storageUsageDisplay.length) {
                storageUsageDisplay.text(`${data.used_storage_formatted} / ${data.storage_limit_formatted}`);
            }
            
            // Update progress bar if it exists - be more specific to avoid conflicts
            const storageProgressBar = $('.storage-progress .progress-bar');
            if (storageProgressBar.length) {
                const percentage = data.storage_percentage;
                storageProgressBar.css('width', `${percentage}%`);
                storageProgressBar.attr('aria-valuenow', percentage);
                
                // Update progress bar color
                storageProgressBar.removeClass('bg-success bg-warning bg-danger');
                if (percentage < 70) {
                    storageProgressBar.addClass('bg-success');
                } else if (percentage < 90) {
                    storageProgressBar.addClass('bg-warning');
                } else {
                    storageProgressBar.addClass('bg-danger');
                }
            }
            
            // Update percentage text if it exists
            const percentageText = $('.storage-percentage');
            if (percentageText.length) {
                const percentage = data.storage_percentage;
                if (percentage < 0.1) {
                    percentageText.text('Less than 0.1% used');
                } else {
                    percentageText.text(`${percentage.toFixed(1)}% used`);
                }
            }
        })
        .fail(function(jqXHR, textStatus, errorThrown) {
            console.error('Failed to fetch storage configuration:', textStatus, errorThrown);
            // Fallback to reasonable defaults if fetch fails
            window.UPLOAD_CONFIG.MAX_FILE_SIZE = 10 * 1024 * 1024; // 10MB
            window.UPLOAD_CONFIG.STORAGE_LIMIT = 1024 * 1024 * 1024; // 1GB
            window.UPLOAD_CONFIG.USED_STORAGE = 0;
        });
  }

  // Make updateStorageConfig globally available
  window.updateStorageConfig = updateStorageConfig;

  // Call updateStorageConfig when page loads
  $(document).ready(function() {
    updateStorageConfig();
    
    // Listen for storage update events from uploader.js
    $(document).on('storageUpdated', function() {
      updateStorageConfig();
    });
    
    // Also listen for uploadComplete events for backward compatibility
    $(document).on('uploadComplete', function() {
      updateStorageConfig();
    });
  });

  // File upload queue and tracking
  let uploadQueue = [];
  let activeUploads = 0;

  // Process files for upload
  function processFiles(files) {
    if (!files || !files.length) {
      return;
    }

    // Show upload loading indicator
    $("#upload-loading").removeClass("d-none");
    
    // Process files after a short delay to show loading state
    setTimeout(() => {
      // Add files to selected files map
      Array.from(files).forEach(file => {
        const id = Math.random().toString(36).substr(2, 9);
        selectedFiles.set(id, file);
      });
      
      // Update file preview
      updateFilePreview();
      
      // Hide loading indicator
      $("#upload-loading").addClass("d-none");
      
      // Show file preview section
      $("#file-preview").removeClass("d-none");
    }, 300);
  }

  // Update file preview
  function updateFilePreview() {
    const $fileList = $("#selected-files-list");
    $fileList.empty();

    if (selectedFiles.size === 0) {
      $("#file-preview").addClass("d-none");
      return;
    }

    selectedFiles.forEach((file, id) => {
      const fileSize = formatFileSize(file.size);
      const $fileEntry = $(`
        <div class="file-entry p-2 border rounded mb-2">
          <div class="d-flex justify-content-between align-items-center">
            <div class="d-flex align-items-center flex-grow-1 me-3">
              <i class="bi bi-file-earmark me-2"></i>
              <div class="text-truncate">
                <div class="text-truncate">${file.name}</div>
                <small class="text-muted">${fileSize}</small>
              </div>
            </div>
            <button type="button" class="btn btn-light btn-sm remove-file" data-file-id="${id}">
              <i class="bi bi-x"></i>
            </button>
          </div>
        </div>
      `);

      $fileList.append($fileEntry);
    });

    // Update file count
    const count = selectedFiles.size;
    $("#fileCountText").text(`${count} file${count !== 1 ? 's' : ''} selected`);
    
    // Enable/disable upload button
    $("#start-upload").prop("disabled", count === 0);
  }

  // Format file size
  function formatFileSize(bytes) {
    if (bytes === 0) return "0 Bytes";
    const k = 1024;
    const sizes = ["Bytes", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
  }

  // Initialize selected files map
  let selectedFiles = new Map();

  // Handle remove file
  $(document).on("click", ".remove-file", function() {
    const fileId = $(this).data("file-id");
    selectedFiles.delete(fileId);
    updateFilePreview();
  });

  // Handle clear all
  $("#clear-all").on("click", function() {
    selectedFiles.clear();
    updateFilePreview();
    $("#file-upload-input, #folder-upload-input").val("");
  });

  // Handle start upload
  $("#start-upload").on("click", function() {
    if (selectedFiles.size > 0) {
      const files = Array.from(selectedFiles.values());
      uploadFiles(files);
      const modal = bootstrap.Modal.getInstance($("#upload-modal")[0]);
      if (modal) {
        modal.hide();
      }
    }
  });

  function processUploadQueue() {
    // Process all files in the queue
    while (uploadQueue.length > 0) {
      const file = uploadQueue.shift();
      uploadFile(file);
    }
  }

  function uploadFile(file) {
    // Create progress element
    const progressId = "upload-" + Date.now();
    $("#upload-progress-list").append(`
            <div class="upload-item mb-2" id="${progressId}">
                <div class="d-flex justify-content-between align-items-center mb-1">
                    <span class="text-truncate me-3">${file.name}</span>
                    <span class="progress-text">0%</span>
                </div>
                <div class="progress" style="height: 6px;">
                    <div class="progress-bar" role="progressbar" style="width: 0%"></div>
                </div>
            </div>
        `);

    // Prepare form data
    const formData = new FormData();
    formData.append("file", file);
    const currentPathValue = getCurrentPath();
    formData.append("current_path", currentPathValue);
    
    // Get the parent folder ID from the URL if we're in a folder
    const url = new URL(window.location.href);
    const pathname = url.pathname;
    
    // Check if we're in a folder view
    if (pathname.includes('/dataroom/folders/')) {
      // Extract the folder ID from the URL
      const folderIdMatch = pathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\//);
      
      if (folderIdMatch && folderIdMatch[1]) {
        const folderId = folderIdMatch[1];
        formData.append("parent_folder_id", folderId);
      }
    }

    activeUploads++;

    // Start upload with progress tracking
    $.ajax({
      url: "/dataroom/document/upload/",
      method: "POST",
      headers: {
        "X-CSRFToken": getCookie("csrftoken"),
      },
      data: formData,
      processData: false,
      contentType: false,
      xhr: function () {
        const xhr = new window.XMLHttpRequest();
        xhr.upload.addEventListener("progress", function (e) {
          if (e.lengthComputable) {
            const percent = Math.round((e.loaded / e.total) * 100);
            $(`#${progressId} .progress-bar`).css("width", percent + "%");
            $(`#${progressId} .progress-text`).text(percent + "%");
          }
        });
        return xhr;
      },
      success: function (data) {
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
        
        if (data.error) {
          $(`#${progressId}`).addClass("text-danger");
          showNotification(data.error);
        } else {
          $(`#${progressId} .progress-bar`).addClass("bg-success");
          
          // Show notifications for each uploaded file
          if (data.uploaded_files && data.uploaded_files.length > 0) {
            data.uploaded_files.forEach(file => {
              showNotification(file.message, "success");
              
              // If it's a new version, highlight the row
              if (file.is_new_version) {
                const row = $(`tr[data-document-id="${file.id}"]`);
                if (row.length) {
                  row.addClass('table-success');
                  setTimeout(() => {
                    row.removeClass('table-success');
                  }, 3000);
                }
              }
            });
          }
          
          // Show failed files with detailed error messages if any
          if (data.failed_files && data.failed_files.length > 0) {
            const failedDetails = formatFailedFiles(data.failed_files);
            const failedCount = data.failed_files.length;
            let errorMessage = `${failedCount} file${failedCount > 1 ? 's' : ''} failed to upload:<br>${failedDetails}`;
            showNotification(errorMessage, "error");
          }
          
          // Update storage information in header
          updateStorageConfig();
          
          // Check if the document has transactions that need to be updated
          if (data.has_transactions && data.transactions) {
            // Show the transaction update modal
            showTransactionUpdateModal(data);
          } else {
            // Reload document list without refreshing page
            loadDocuments();
          }
        }
      },
      error: function (xhr) {
        $(`#${progressId}`).addClass("text-danger");
        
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
        
        let errorMessage = xhr.responseJSON?.error || "Failed to upload file";
        
        // Check if response contains failed_files with detailed errors
        if (xhr.responseJSON?.failed_files && xhr.responseJSON.failed_files.length > 0) {
          const failedDetails = formatFailedFiles(xhr.responseJSON.failed_files);
          const failedCount = xhr.responseJSON.failed_files.length;
          errorMessage = `Upload failed. ${failedCount} file${failedCount > 1 ? 's' : ''} had errors:<br>${failedDetails}`;
        } else if (xhr.responseJSON?.message) {
          errorMessage = xhr.responseJSON.message;
        }
        
        showNotification(errorMessage, "error");
      },
      complete: function () {
        activeUploads--;
        setTimeout(() => {
          $(`#${progressId}`).fadeOut(300, function () {
            $(this).remove();
            
            // Check if there are no more progress items
            if ($("#upload-progress-list").children(".upload-item").length === 0) {
              // Hide the entire container when no items remain
              $("#upload-progress-container").fadeOut(300, function() {
                $(this).addClass("d-none");
              });
            }
          });
        }, 2000);

        // Check if we should hide the progress container
        if (uploadQueue.length === 0 && activeUploads === 0) {
          setTimeout(() => {
            // Only hide if there are no more items
            if ($("#upload-progress-list").children(".upload-item").length === 0) {
              $("#upload-progress-container").fadeOut(300, function() {
                $(this).addClass("d-none");
              });
            }
          }, 2500);
        } else {
          // Process next file in queue
          processUploadQueue();
        }
      },
    });
  }

  // Function to load documents without page refresh
  function loadDocuments() {
    // Get the current folder ID from tracked context or URL
    let requestUrl;
    
    // First check if we have a tracked folder context (from file explorer)
    if (window.currentFolderId) {
      requestUrl = `/dataroom/folders/${window.currentFolderId}/`;
    } else {
      // Fallback to URL detection for direct folder navigation
      const url = new URL(window.location.href);
      const pathname = url.pathname;
      const folderIdMatch = pathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\//);
      
      if (folderIdMatch && folderIdMatch[1]) {
        // If we're in a folder view, load documents from that folder
        const folderId = folderIdMatch[1];
        requestUrl = `/dataroom/folders/${folderId}/`;  
      } else {
        // Otherwise load from the current path (root or path-based)
        requestUrl = `/dataroom/?path=${encodeURIComponent(getCurrentPath())}`;
      }
    }
    
    // Use a regular page load approach but prevent full page reload
    $.ajax({
      url: requestUrl,
      method: "GET",
      success: function(html) {
        // Extract container or table HTML from the response
        const parser = new DOMParser();
        const doc = parser.parseFromString(html, 'text/html');
        const newContainer = doc.querySelector('#file-list-container');
        const $container = $('#file-list-container');

        if (newContainer && $container.length) {
          // Replace entire container content (more robust)
          $container.html(newContainer.innerHTML);

          // Reinitialize file row handlers after content is loaded
          if (typeof window.initializeFileRowHandlers === 'function') {
            window.initializeFileRowHandlers();
          }
          if (typeof window.reinitializeFileListEventHandlers === 'function') {
            window.reinitializeFileListEventHandlers();
          }

          // If there are no visible file rows (only folders), show illustrated empty state
          const $tbody = $container.find('.file-list-table tbody');
          if ($tbody.length) {
            const $visibleRows = $tbody.find('tr:not(.is-folder-row)');
            if ($visibleRows.length === 0) {
              $container.html(
                '<div class="empty-folder-state d-flex align-items-center justify-content-center w-100" style="min-height: 520px;">\
                  <div class="text-center">\
                    <img src="/static/assets/images/illustrations/Illustration.svg" alt="No documents" class="mb-5" width="384" height="280">\
                    <h5 class="mb-2 headline-m font-weight-bold text-secondary-950">No document found</h5>\
                    <p class="mb-0 headline-xxs font-weight-regular" style="color: var(--text-25);">Drag and drop files anywhere or click "Upload Files" to add them to your dataroom.</p>\
                  </div>\
                </div>'
              );
            }
          }
        } else {
          // Fallback to legacy tbody replacement
          const newTbody = $(doc).find('tbody').html();
          if (newTbody) {
            $('tbody').html(newTbody);
            
            // Reinitialize file row handlers after content is loaded
            if (typeof window.initializeFileRowHandlers === 'function') {
              window.initializeFileRowHandlers();
            }
            if (typeof window.reinitializeFileListEventHandlers === 'function') {
              window.reinitializeFileListEventHandlers();
            }
          } else {
            console.error("Could not find document table in the response");
            showNotification("Failed to refresh document list");
          }
        }

        // Reinitialize tooltips and event handlers
        $('[data-bs-toggle="tooltip"]').tooltip();

        // Reinitialize delete triggers for dynamically added elements
        $(".delete-trigger").off('click').on("click", function(e) {
          e.preventDefault();
          const itemId = $(this).data("item-id");
          showDeleteConfirmation(itemId);
        });

        // Call file-list.js reinitialization if available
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

        // Hide upload progress container if no active uploads
        if (uploadQueue.length === 0 && activeUploads === 0) {
          $("#upload-progress-container").fadeOut(300, function() {
            $(this).addClass("d-none");
            $("#upload-progress-list").empty();
          });
        }
      },
      error: function() {
        showNotification("Failed to refresh document list");
      }
    });
  }

  
 function loadDocumentPreview(data, documentId) {
   const container = $('.document-preview-container');
   if (data.watermarked_url) {
     if (data.document_type.startsWith('image/')) {
       container.html(`
         <style>
           ${!state.documentPermissions[documentId]?.canPrint ? `
             @media print {
               .document-preview-container { display: none !important; }
             }
           ` : ''}
         </style>
         <img src="${data.watermarked_url}" 
              style="max-width: 100%; max-height: 100%; object-fit: contain;"
              class="h-100 w-100"
              oncontextmenu="return false;">
       `);
     } else {
       container.html(`
         <style>
           ${!state.documentPermissions[documentId]?.canPrint ? `
             @media print {
               .document-preview-container { display: none !important; }
             }
           ` : ''}
         </style>
         <iframe 
             src="/static/pdfjs/web/viewer.html?file=${encodeURIComponent(data.watermarked_url)}${!state.documentPermissions[documentId]?.canPrint ? '&print=false' : ''}&select=false&copy=false"
             style="width: 100%; height: 100%; border: none;"
             data-document-id="${data.id}"
             oncontextmenu="return false;"
             class="secure-pdf-viewer"
             allowfullscreen>
         </iframe>
       `);
     }
   } else {
     // Show error message
     container.html(`
       <div class="alert alert-warning">
         Preview not available for this file type
       </div>
     `);
   }

   // Store current document ID in state
   state.currentDocumentId = data.id;
   
   // Update favorite button state
   const $favoriteBtn = $('.favorite-btn');
   $favoriteBtn.attr('onclick', `toggleFavorite('${data.id}')`);
   $favoriteBtn.attr('data-document-id', data.id);
   
   // Update download button with correct document ID
   const $downloadBtn = $('#document-review-modal .download-btn');
   $downloadBtn.attr('data-document-id', data.id);
   $downloadBtn.attr('onclick', `downloadCurrentDocument('${data.id}')`);
 }

  function updateFavoriteButton(isFavorite) {
    const favoriteBtn = $(".favorite-btn");
    if (isFavorite) {
      favoriteBtn.html(
        '<i class="bi bi-star-fill me-2"></i><span>Remove from favorites</span>'
      );
      favoriteBtn.addClass("active");
    } else {
      favoriteBtn.html(
        '<i class="bi bi-star me-2"></i><span>Add to favorites</span>'
      );
      favoriteBtn.removeClass("active");
    }
  }

 // Document review modal handler
 window.showDocumentReview = function (documentId, documentName) {
   state.currentDocumentId = documentId;
   const modal = new bootstrap.Modal("#document-review-modal");

   // Update modal title
   $(".document-name").text(documentName);

   // Initialize preview button
   $('.preview-btn').off('click').on('click', function() {
       if (state.currentDocumentId) {
           window.open(`/dataroom/document/${state.currentDocumentId}/preview/`, '_blank');
       } else {
           showNotification('Document ID not found', 'error');
       }
   });

   // Show loading state
   $(".document-preview-container").html(`
    <div class="d-flex align-items-center justify-content-center h-100">
      <div class="text-center">
        <div class="spinner-border text-primary mb-3" role="status">
          <span class="visually-hidden">Loading...</span>
        </div>
        <p class="mb-0">Loading document preview...</p>
        <small class="text-muted">This may take a few moments...</small>
      </div>
    </div>
  `);

   // Remove any existing print prevention handlers
   cleanupPrintPrevention();

   // Show modal immediately
   modal.show();

   // Load document details with timeout and retry
   const loadDetails = (retries = 3) => {
     $.get(`/dataroom/document/${documentId}/details/`)
       .done(function (data) {
         $(".version-number").text(data.version);
         $(".last-modified").text(
           new Date(data.last_modified).toLocaleString()
         );
         
         // Show/hide buttons based on permissions
         const downloadBtn = $(".download-btn");
         const uploadVersionBtn = $(".upload-version-btn");
         
         // Show download button if user has permission
         if (data.can_download || data.owner === true) {
           downloadBtn.removeClass("d-none");
         } else {
           downloadBtn.addClass("d-none");
         }
         
         // Show upload version button if user has edit permission
         if (data.can_edit || data.owner === true) {
           uploadVersionBtn.removeClass("d-none");
         } else {
           uploadVersionBtn.addClass("d-none");
         }

         // Store print permission in state for current document
         state.documentPermissions = state.documentPermissions || {};
         state.documentPermissions[documentId] = {
           canPrint: data.can_print || data.owner === true
         };
         
         // Add print prevention if user doesn't have print permission for this document
         if (!state.documentPermissions[documentId].canPrint) {
           setupPrintPrevention(documentId);
         }
         
         // Load document preview
         loadDocumentPreview(data, documentId);
       })
       .fail(function () {
         if (retries > 0) {
           setTimeout(() => loadDetails(retries - 1), 1000);
         } else {
           showNotification("Failed to load document details", "error");
         }
       });
   };

   loadDetails();
 };

 // Function to handle print attempts
 function handlePrintAttempt(documentId) {
   if (!state.documentPermissions[documentId]?.canPrint) {
     showNotification('You do not have permission to print this document', 'error');
     return false;
   }
   return true;
 }

 // Function to set up print prevention for a specific document
 function setupPrintPrevention(documentId) {
   // Prevent keyboard shortcuts
   $(document).on('keydown.print.' + documentId, function(e) {
     if ((e.ctrlKey || e.metaKey) && (e.key === 'p' || e.key === 'P')) {
       e.preventDefault();
       handlePrintAttempt(documentId);
     }
   });

   // Prevent right-click menu
   $(document).on('contextmenu.print.' + documentId, function(e) {
     if ($(e.target).closest('.document-preview-container').length) {
       e.preventDefault();
     }
   });

   // Prevent print function
   window.addEventListener('beforeprint', state.beforePrintHandler = function(e) {
     if (!handlePrintAttempt(documentId)) {
       e.preventDefault();
     }
   });

   // Handle iframe messages
   window.addEventListener('message', state.printMessageHandler = function(e) {
     if (e.data && e.data.type === 'print') {
       handlePrintAttempt(documentId);
     }
   });
 }

 // Function to clean up print prevention
 function cleanupPrintPrevention() {
   // Remove all document-specific print prevention handlers
   if (state.currentDocumentId) {
     $(document).off('keydown.print.' + state.currentDocumentId);
     $(document).off('contextmenu.print.' + state.currentDocumentId);
   }
   
   // Remove global print handlers
   if (state.beforePrintHandler) {
     window.removeEventListener('beforeprint', state.beforePrintHandler);
     state.beforePrintHandler = null;
   }
   if (state.printMessageHandler) {
     window.removeEventListener('message', state.printMessageHandler);
     state.printMessageHandler = null;
   }
 }

 // Clean up print prevention when modal is closed
 $('#document-review-modal').on('hidden.bs.modal', function () {
   cleanupPrintPrevention();
   state.currentDocumentId = null;
 });

  // Version handling functions - now handled by version_history.html modal

  // Document operations
  window.downloadDocument = function (documentId, version) {
    window.location.href = `/dataroom/document/${documentId}/download/${version}`;
  };

  // Archive folder from file explorer
  window.archiveFolderFromExplorer = function(folderId, folderName) {
    // Set the item ID for archive confirmation
    document.getElementById('delete-item-id').value = folderId;
    
    // Update modal text to show folder name
    const modalBody = document.querySelector('#delete-confirmation-modal .modal-body .text-l');
    if (modalBody) {
      modalBody.innerHTML = `Please confirm you wish to archive the folder "<strong>${folderName}</strong>". This action will remove the folder and all its contents from the Active view and prevent access to it. You can access and reactivate archived items at any time by selecting the "Archived" tab.`;
    }
    
    // Show the modal
    const modal = new bootstrap.Modal(document.getElementById('delete-confirmation-modal'));
    modal.show();
  };

  // Show rename modal
  window.showRenameModal = function (documentId, currentName) {
    // Set the current name in the input field
    const input = document.getElementById('new-name');
    if (input) {
      input.value = currentName;
    }
    // Store the document ID in the hidden field
    document.getElementById('rename-item-id').value = documentId;
    
    // Show the modal
    const modalElement = document.getElementById('rename-modal');
    const modal = new bootstrap.Modal(modalElement);
    
    // Set up one-time focus handler before showing
    const focusHandler = function() {
      const renameInput = document.getElementById('new-name');
      if (renameInput) {
        setTimeout(function() {
          if (renameInput) {
            renameInput.focus();
            
            // If it's a file (has extension), select only the name part
            const lastDotIndex = currentName.lastIndexOf('.');
            if (lastDotIndex > 0) {
              renameInput.setSelectionRange(0, lastDotIndex);
            } else {
              renameInput.select();
            }
          }
        }, 250);
      }
      $(modalElement).off("shown.bs.modal", focusHandler);
    };
    $(modalElement).on("shown.bs.modal", focusHandler);
    
    modal.show();
  };

  // Handle item renaming
  window.renameItem = function () {
    const documentId = document.getElementById('rename-item-id').value;
    const newNameInput = document.getElementById('new-name');
    const newName = newNameInput ? newNameInput.value.trim() : "";
    
    if (!newName) {
      showNotification('Please enter a new name', 'error');
      return;
    }
    
    if (!documentId) {
      showNotification('Document ID not found', 'error');
      return;
    }
    
    // Validate new name
    const validation = window.validateTextField(newName, 'general');
    if (!validation.isValid) {
      showFieldError('new-name', validation.error);
      showNotification(validation.error, 'error');
      return;
    }
    
    clearFieldError('new-name');
    
    // Send rename request to server
    $.ajax({
      url: `/dataroom/document/${documentId}/rename/`,
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': getCookie('csrftoken')
      },
      data: JSON.stringify({
        new_name: newName
      }),
      success: function(data) {
        // Server returns {id, name, path} on success
        if (data.id && data.name) {
          // Hide the modal
          const modal = bootstrap.Modal.getInstance(document.getElementById('rename-modal'));
          if (modal) {
            modal.hide();
          }
          
          // Show success notification
          showNotification(`Item renamed to "${data.name}" successfully`, 'success');
          
          // Update the document name in the UI without full page reload
          let $documentRow = $(`input.item-checkbox[data-id='${documentId}']`).closest('tr');
          if ($documentRow.length === 0) {
            // Fallback selectors in case structure differs
            $documentRow = $(`tr[data-document-id='${documentId}']`);
          }

          if ($documentRow.length) {
            // Update visible filename text in the row
            $documentRow.find('.file-name').text(data.name);

            // Update any rename button handler carrying the old name
            $documentRow.find('button[onclick*="showRenameModal"]').attr(
              'onclick',
              `showRenameModal('${data.id}', '${data.name.replace(/'/g, "\\'")}')`
            );
          }
          
          // Update folder name in the file explorer sidebar
          const folderLink = document.querySelector(`#folder-explorer a.folder-link[data-folder-id='${documentId}']`);
          if (folderLink) {
            folderLink.textContent = data.name;
            
            // Update the rename onclick handler in the three-dot menu
            const folderRow = folderLink.closest('.folder-row');
            if (folderRow) {
              const renameLink = folderRow.querySelector('.dropdown-item[onclick*="showRenameModal"]');
              if (renameLink) {
                renameLink.setAttribute('onclick', `showRenameModal('${data.id}', '${data.name.replace(/'/g, "\\'")}'); return false;`);
              }
            }
          }
          
          // Refresh the document list to show updated name
          if (typeof window.refreshDocumentList === 'function') {
            window.refreshDocumentList();
          } else if (typeof window.loadDocuments === 'function') {
            window.loadDocuments();
          }
        } else {
          showNotification(data.error || 'Failed to rename item', 'error');
        }
      },
      error: function(xhr) {
        console.error('Error:', xhr);
        let errorMessage = 'Failed to rename item';
        
        if (xhr.responseJSON && xhr.responseJSON.error) {
          errorMessage = xhr.responseJSON.error;
        } else if (xhr.responseText) {
          try {
            const response = JSON.parse(xhr.responseText);
            errorMessage = response.error || errorMessage;
          } catch (e) {
            // If response is not JSON, use default message
          }
        }
        
        showNotification(errorMessage, 'error');
      }
    });
  };

  // Delete functionality (now Archive)
  let itemToDelete = null;
  let deleteConfirmed = false;

  window.showDeleteConfirmation = function (itemId) {
    itemToDelete = itemId;
    deleteConfirmed = false;
    
    // Reset warnings
    $("#transaction-links-warning").addClass("d-none");
    $("#transaction-list").empty();
    $("#delete-warning-message").text("Archiving a folder will archive all files and subfolders inside it.");
    
    // Show the modal
    const modal = new bootstrap.Modal("#delete-confirmation-modal");
    modal.show();
  };

  window.confirmDelete = function () {
    // Get item ID from hidden field (supports both old and new archive flows)
    const itemId = itemToDelete || document.getElementById('delete-item-id').value;
    if (!itemId) return;

    $.ajax({
      url: `/dataroom/document/${itemId}/delete/`,
      method: "POST",
      headers: {
        "X-CSRFToken": getCookie("csrftoken"),
      },
      data: {
        confirmed: true // Always send as confirmed since we're showing all warnings in the first modal
      },
      success: function (data) {
        if (data.success) {
          showNotification("Item archived successfully!", "success");
          
          // Close the modal
          try {
            const modal = bootstrap.Modal.getInstance(document.getElementById('delete-confirmation-modal'));
            if (modal) {
              modal.hide();
            } else {
              $('#delete-confirmation-modal').modal('hide');
            }
          } catch (e) {
            console.error("Error closing modal:", e);
          }
          
          // Force close with attribute and class removal as fallback
          $('#delete-confirmation-modal').removeClass('show').css('display', 'none');
          $('.modal-backdrop').remove();
          $('body').removeClass('modal-open').css('padding-right', '');
          
          // Remove folder from the file explorer sidebar if it was archived
          const folderLink = document.querySelector(`#folder-explorer a.folder-link[data-folder-id='${itemId}']`);
          if (folderLink) {
            const folderListItem = folderLink.closest('li');
            if (folderListItem) {
              folderListItem.remove();
            }
          }
          
          // Refresh the document list
          if (typeof window.refreshDocumentList === 'function') {
            window.refreshDocumentList();
          } else if (typeof loadDocuments === 'function') {
            loadDocuments();
          }
        } else if (data.error) {
          showNotification(data.error, "error");
        }
      },
      error: function (xhr) {
        const errorMessage = xhr.responseJSON?.error || "Failed to archive item";
        showNotification(errorMessage, "error");
      },
      complete: function () {
        itemToDelete = null;
        deleteConfirmed = false;
      }
    });
  };

  // Search functionality
  function performSearch(query) {
    $.get(`/dataroom/search/?q=${encodeURIComponent(query)}`)
      .done(function (data) {
        if (data.error) {
          console.error(data.error);
          return;
        }

        const $resultsList = $("#results-list");
        const $searchResults = $("#search-results");

        if (data.results.length > 0) {
          $resultsList.html(
            data.results
              .map(
                (item) => `
                        <a href="?path=${encodeURIComponent(
                          item.path
                        )}" class="list-group-item list-group-item-action">
                            <div class="d-flex align-items-center">
                                <div class="rounded-circle bg-${
                                  item.type === "folder" ? "warning" : "primary"
                                } bg-opacity-10 p-2 me-3">
                                    <i class="bi bi-${
                                      item.type === "folder"
                                        ? "folder-fill text-warning"
                                        : "file-text text-primary"
                                    }"></i>
                                </div>
                                <div>
                                    <h6 class="mb-0">${item.name}</h6>
                                    <small class="text-muted">${
                                      item.path
                                    }</small>
                                </div>
                            </div>
                        </a>
                    `
              )
              .join("")
          );
          $searchResults.removeClass("d-none");
        } else {
          $resultsList.html(`
                        <div class="list-group-item text-center py-4">
                            <i class="bi bi-search display-6 text-muted mb-2"></i>
                            <p class="mb-0">No results found</p>
                        </div>
                    `);
          $searchResults.removeClass("d-none");
        }
      })
      .fail(function (error) {
        console.error("Search failed:", error);
        $("#search-results").addClass("d-none");
      });
  }

  // Initialize components
  function initializeComponents() {
    // Load favorites on page load
    loadFavorites();

    // Initialize file upload
    initializeFileUpload();

    // Initialize search functionality
    const $searchInput = $("#search-input");
    if ($searchInput.length) {
      $searchInput.on("input", function (e) {
        clearTimeout(state.searchTimeout);
        const query = e.target.value.trim();

        if (query) {
          state.searchTimeout = setTimeout(() => performSearch(query), 300);
          $("#clear-search").removeClass("d-none");
          $("#search-results").removeClass("d-none");
        } else {
          $("#clear-search").addClass("d-none");
          $("#search-results").addClass("d-none");
        }
      });

      // Add clear search functionality
      $("#clear-search").on("click", function () {
        $searchInput.val("").trigger("input");
        $(this).addClass("d-none");
      });
    }

    // Close search results when clicking outside
    $(document).on("click", function (e) {
      const $searchInput = $("#search-input");
      const $searchResults = $("#search-results");
      if (
        $searchInput.length &&
        $searchResults.length &&
        !$searchInput.is(e.target) &&
        !$searchResults.is(e.target) &&
        $searchResults.has(e.target).length === 0
      ) {
        $searchResults.addClass("d-none");
      }
    });

    // Initialize folder creation modal handlers
    // Use event delegation to handle dynamically loaded modals
    $(document).on("shown.bs.modal", "#create-folder-modal", function () {
      const folderNameInput = document.getElementById("folder-name");
      if (folderNameInput) {
        // Clear the input field and any errors
        folderNameInput.value = "";
        clearFieldError("folder-name");
        
        // Focus with a small delay to ensure modal is fully rendered
        setTimeout(function() {
          if (folderNameInput) {
            folderNameInput.focus();
            folderNameInput.select();
          }
        }, 250);
      }
    });
    
    // Real-time validation for folder name input
    $(document).on("input blur", "#folder-name", function () {
      const value = $(this).val().trim();
      if (value) {
        const validation = window.validateTextField(value, 'general');
        if (!validation.isValid) {
          showFieldError('folder-name', validation.error);
        } else {
          clearFieldError('folder-name');
        }
      } else {
        clearFieldError('folder-name');
      }
    });
    
    // Handle form submission (Enter key or form submit)
    $(document).on("submit", "#create-folder-form", function (e) {
      e.preventDefault();
      const folderNameInput = document.getElementById("folder-name");
      if (folderNameInput) {
        const folderName = folderNameInput.value.trim();
        // Only submit if there's a value
        if (folderName) {
          createFolder();
        }
      }
      return false;
    });
    
    // Also handle Enter key directly as fallback
    $(document).on("keydown", "#folder-name", function (e) {
      // Check if Enter key is pressed
      if (e.key === "Enter" || e.keyCode === 13 || e.which === 13) {
        e.preventDefault();
        e.stopPropagation();
        
        // Check if modal is visible
        const createFolderModal = document.getElementById("create-folder-modal");
        const isModalVisible = createFolderModal && 
                               (createFolderModal.classList.contains("show") || 
                                $(createFolderModal).hasClass("show"));
        
        if (isModalVisible) {
          const folderName = $(this).val().trim();
          // Only submit if there's a value
          if (folderName) {
            createFolder();
          }
        }
      }
    });

    // Initialize rename modal handlers
    // Use event delegation to handle dynamically loaded modals
    $(document).on("shown.bs.modal", "#rename-modal", function () {
      const renameInput = document.getElementById("new-name");
      if (renameInput) {
        // Clear any errors
        clearFieldError("new-name");
        
        // Focus with a small delay to ensure modal is fully rendered
        setTimeout(function() {
          if (renameInput) {
            renameInput.focus();
            // Select text excluding extension if it's a file
            const currentName = renameInput.value;
            const lastDotIndex = currentName.lastIndexOf('.');
            if (lastDotIndex > 0) {
              renameInput.setSelectionRange(0, lastDotIndex);
            } else {
              renameInput.select();
            }
          }
        }, 250);
      }
    });
    
    // Real-time validation for rename input
    $(document).on("input blur", "#new-name", function () {
      const value = $(this).val().trim();
      if (value) {
        const validation = window.validateTextField(value, 'general');
        if (!validation.isValid) {
          showFieldError('new-name', validation.error);
        } else {
          clearFieldError('new-name');
        }
      } else {
        clearFieldError('new-name');
      }
    });
    
    // Handle rename form submission (Enter key or form submit)
    $(document).on("submit", "#rename-form", function (e) {
      e.preventDefault();
      const renameInput = document.getElementById("new-name");
      const renameItemId = document.getElementById("rename-item-id");
      if (renameInput && renameItemId) {
        const newName = renameInput.value.trim();
        const documentId = renameItemId.value;
        // Only submit if there's a value and document ID
        if (newName && documentId) {
          renameItem();
        }
      }
      return false;
    });
    
    // Also handle Enter key directly as fallback for rename
    $(document).on("keydown", "#new-name", function (e) {
      // Check if Enter key is pressed
      if (e.key === "Enter" || e.keyCode === 13 || e.which === 13) {
        e.preventDefault();
        e.stopPropagation();
        
        // Check if modal is visible
        const renameModal = document.getElementById("rename-modal");
        const isModalVisible = renameModal && 
                               (renameModal.classList.contains("show") || 
                                $(renameModal).hasClass("show"));
        
        if (isModalVisible) {
          const newName = $(this).val().trim();
          const documentId = document.getElementById("rename-item-id").value;
          // Only submit if there's a value and document ID
          if (newName && documentId) {
            renameItem();
          }
        }
      }
    });

    // Initialize file upload triggers - make sure we only attach these once
    if (!window.uploadHandlersInitialized) {
      $(".upload-trigger").off("click").on("click", handleFileUpload);
      
      // Initialize folder upload triggers
      $(".upload-folder-trigger").off("click").on("click", handleFolderUpload);
      
      // Mark as initialized to prevent multiple bindings
      window.uploadHandlersInitialized = true;
    }

    // Check for upload action parameter
    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.get("action") === "upload") {
      $("#file-upload-input").trigger("click");
    }

    // Initialize delete confirmation
    $(".delete-trigger").on("click", function (e) {
      e.preventDefault();
      const itemId = $(this).data("item-id");
      showDeleteConfirmation(itemId);
    });

    // Use event delegation for dynamically added elements
    $(document).on('click', '.review-doc-btn', function() {
        const documentId = $(this).data('document-id');
        const documentName = $(this).data('document-name');
        showDocumentReview(documentId, documentName);
    });
  }

  // File Upload Functions
  window.handleFileUpload = function () {
    // Use the FileUploader from uploader.js instead of direct implementation
    if (window.FileUploader && typeof window.FileUploader.showUploadModal === 'function') {
      window.FileUploader.showUploadModal();
    } else {
      // Fallback to basic file input
      $("#file-upload-input").trigger("click");
    }
  };

  // Folder Upload Functions
  window.handleFolderUpload = function () {
    // Use the FileUploader from uploader.js if available
    if (window.FileUploader && typeof window.FileUploader.showUploadModal === 'function') {
      window.FileUploader.showUploadModal();
      // After modal is shown, trigger the folder button
      setTimeout(() => {
        $(".upload-folder-trigger").trigger("click");
      }, 100);
    } else {
      // Fallback to basic folder input
      $("#folder-upload-input").trigger("click");
    }
  };

  // Initialize file upload
  function initializeFileUpload() {
    
    // Initialize the FileUploader from uploader.js if available
    if (window.FileUploader && typeof window.FileUploader.init === 'function') {
      window.FileUploader.init();
      return; // Exit early as we're using the external uploader
    }
    
    const $fileInput = $("#file-upload-input");
    const $dropzone = $("#dropzone");
    
    
    // Remove any existing handlers first
    $fileInput.off("change");
    $(document).off("click", ".upload-trigger");
    
    // Set up click handlers using event delegation
    $(document).on("click", ".upload-trigger", function(e) {
      e.preventDefault();
      e.stopPropagation();
      handleFileUpload();
    });

    // Only set up the rest of the implementation if FileUploader is not available
    if (!window.FileUploader) {
      // Initialize dropzone
      if ($dropzone.length) {
        
        // Prevent default drag behaviors
        ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
          $dropzone[0].addEventListener(eventName, function(e) {
            e.preventDefault();
            e.stopPropagation();
          }, false);
        });

        // Handle drag enter/leave
        ['dragenter', 'dragover'].forEach(eventName => {
          $dropzone[0].addEventListener(eventName, function() {
            $dropzone.addClass('drag-active');
            $dropzone.find('.dropzone-message').addClass('opacity-75');
          }, false);
        });

        ['dragleave', 'drop'].forEach(eventName => {
          $dropzone[0].addEventListener(eventName, function() {
            $dropzone.removeClass('drag-active');
            $dropzone.find('.dropzone-message').removeClass('opacity-75');
          }, false);
        });

        // Handle drop
        $dropzone[0].addEventListener('drop', function(e) {
          const files = e.dataTransfer.files;
          if (files && files.length > 0) {
            processFiles(files);
          }
        }, false);
      }

      // Set up file input change handler
      $fileInput.on("change", function (event) {
        const files = event.target.files;
        
        if (files && files.length > 0) {
          processFiles(files);
          // Clear the input to allow uploading the same file again
          $(this).val("");
        }
      });
    }
    
  }

  // Initialize when document is ready
  $(document).ready(function() {
    initializeFileUpload();
    
    // Also initialize when any modal is shown
    $('.modal').on('shown.bs.modal', function() {
      initializeFileUpload();
    });
  });
});
