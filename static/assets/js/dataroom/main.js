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

// Utility functions
  function showNotification(message, type = "error") {
    const $toast = $("#notification-toast");
    const $toastMessage = $("#toast-message");
    const toastInstance = new bootstrap.Toast($toast[0]);

    $toastMessage.text(message);

    $toast.removeClass("bg-danger bg-success bg-warning text-white");
    if (type === "error") {
      $toast.addClass("bg-danger text-white");
    } else if (type === "success") {
      $toast.addClass("bg-success text-white");
    } else if (type === "warning") {
      $toast.addClass("bg-warning");
    }

    toastInstance.show();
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

  window.createFolder = function () {
    const name = $("#folder-name").val();
    if (!name) return;

    // Get the current path or folder ID
    const currentPath = getCurrentPath();
    
    // Prepare the data object
    const data = {
      folder_name: name,
      current_path: currentPath,
    };
    
    // If the path looks like a UUID (folder ID), send it as folder_id
    if (currentPath.match(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i)) {
      data.folder_id = currentPath;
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
          // Load documents without refreshing the page
          loadDocuments();
        }
      },
      error: function (e) {
        console.log("Error creating folder:", e);
        showNotification(e.responseJSON.message ?? "Failed to create folder. Please try again.");
      },
      complete: function () {
        hideCreateFolderModal();
      },
    });
  };

  // Configuration
  const UPLOAD_CONFIG = {
    MAX_FILE_SIZE: null, // Will be set dynamically from dataroom settings
    STORAGE_LIMIT: null, // Will be set dynamically from dataroom settings
    USED_STORAGE: null, // Will be set dynamically from dataroom settings
  };

  // Fetch storage info and update config
  function updateStorageConfig() {
    $.get('/dataroom/storage/info/')
        .done(function(data) {
            if (!data || typeof data !== 'object') {
                console.error('Invalid storage data received');
                return;
            }

            // Ensure we have valid numbers for all storage values
            UPLOAD_CONFIG.MAX_FILE_SIZE = parseInt(data.max_file_size) || 10 * 1024 * 1024; // Default to 10MB
            UPLOAD_CONFIG.STORAGE_LIMIT = parseInt(data.storage_limit) || 1024 * 1024 * 1024; // Default to 1GB
            UPLOAD_CONFIG.USED_STORAGE = parseInt(data.used_storage) || 0;
            
            // Format values for display
            const maxFileSizeMB = (UPLOAD_CONFIG.MAX_FILE_SIZE / (1024 * 1024)).toFixed(1);
            const usedStorageMB = (UPLOAD_CONFIG.USED_STORAGE / (1024 * 1024)).toFixed(1);
            const storageLimitMB = (UPLOAD_CONFIG.STORAGE_LIMIT / (1024 * 1024)).toFixed(1);
            
            console.log(`Updated storage config - Max file size: ${maxFileSizeMB}MB, Used: ${usedStorageMB}MB, Limit: ${storageLimitMB}MB`);
            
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
            UPLOAD_CONFIG.MAX_FILE_SIZE = 10 * 1024 * 1024; // 10MB
            UPLOAD_CONFIG.STORAGE_LIMIT = 1024 * 1024 * 1024; // 1GB
            UPLOAD_CONFIG.USED_STORAGE = 0;
            console.log('Using default storage configuration');
        });
  }

  // Make updateStorageConfig globally available
  window.updateStorageConfig = updateStorageConfig;

  // Call updateStorageConfig when page loads
  $(document).ready(function() {
    updateStorageConfig();
    
    // Listen for storage update events from uploader.js
    $(document).on('storageUpdated', function() {
      console.log('[DEBUG] Storage update event received, refreshing storage display');
      updateStorageConfig();
    });
    
    // Also listen for uploadComplete events for backward compatibility
    $(document).on('uploadComplete', function() {
      console.log('[DEBUG] Upload complete event received, refreshing storage display');
      updateStorageConfig();
    });
  });

  // File upload queue and tracking
  let uploadQueue = [];
  let activeUploads = 0;

  // Process files for upload
  function processFiles(files) {
    if (!files || !files.length) {
      console.log("[DEBUG] No files to process");
      return;
    }

    console.log("[DEBUG] Processing", files.length, "files");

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
    console.log("[DEBUG] Updating file preview");
    const $fileList = $(".selected-files-list");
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
    console.log("[DEBUG] processUploadQueue called. Queue size:", uploadQueue.length);
    // Process all files in the queue
    while (uploadQueue.length > 0) {
      const file = uploadQueue.shift();
      console.log("[DEBUG] Processing file from queue:", file.name);
      uploadFile(file);
    }
  }

  function uploadFile(file) {
    console.log("[DEBUG] uploadFile called for file:", file.name);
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
    console.log("[DEBUG] Current path for upload:", currentPathValue);
    
    // Get the parent folder ID from the URL if we're in a folder
    const url = new URL(window.location.href);
    const pathname = url.pathname;
    console.log("[DEBUG] Current URL pathname:", pathname);
    
    // Check if we're in a folder view
    if (pathname.includes('/dataroom/folders/')) {
      // Extract the folder ID from the URL
      const folderIdMatch = pathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\//);
      console.log("[DEBUG] Folder ID match result:", folderIdMatch);
      
      if (folderIdMatch && folderIdMatch[1]) {
        const folderId = folderIdMatch[1];
        formData.append("parent_folder_id", folderId);
        console.log("[DEBUG] Parent folder ID extracted and added to form data:", folderId);
      } else {
        console.log("[DEBUG] Could not extract folder ID from URL");
      }
    } else {
      console.log("[DEBUG] Not in a folder view URL");
    }

    // Log all form data for debugging
    console.log("[DEBUG] Form data for upload:");
    for (const pair of formData.entries()) {
      console.log(`[DEBUG] - ${pair[0]}: ${pair[1]}`);
    }

    activeUploads++;
    console.log("[DEBUG] Active uploads increased to:", activeUploads);

    // Start upload with progress tracking
    console.log("[DEBUG] Starting AJAX upload request");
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
        console.log("[DEBUG] Upload success response:", data);
        if (data.error) {
          console.error("[DEBUG] Upload error:", data.error);
          $(`#${progressId}`).addClass("text-danger");
          showNotification(data.error);
        } else {
          console.log("[DEBUG] Upload completed successfully");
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
          
          // Update storage information in header
          updateStorageConfig();
          
          // Check if the document has transactions that need to be updated
          if (data.has_transactions && data.transactions) {
            console.log("[DEBUG] Document has transactions, showing update modal");
            // Show the transaction update modal
            showTransactionUpdateModal(data);
          } else {
            console.log("[DEBUG] Reloading document list");
            // Reload document list without refreshing page
            loadDocuments();
          }
        }
      },
      error: function (xhr) {
        console.error("[DEBUG] Upload failed:", xhr.status, xhr.statusText);
        console.error("[DEBUG] Error response:", xhr.responseText);
        $(`#${progressId}`).addClass("text-danger");
        showNotification(xhr.responseJSON?.error || "Failed to upload file");
      },
      complete: function () {
        console.log("[DEBUG] Upload request completed");
        activeUploads--;
        console.log("[DEBUG] Active uploads decreased to:", activeUploads);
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
          console.log("[DEBUG] No more uploads in queue or active");
          setTimeout(() => {
            // Only hide if there are no more items
            if ($("#upload-progress-list").children(".upload-item").length === 0) {
              $("#upload-progress-container").fadeOut(300, function() {
                $(this).addClass("d-none");
              });
            }
          }, 2500);
        } else {
          console.log("[DEBUG] Processing next file in queue");
          // Process next file in queue
          processUploadQueue();
        }
      },
    });
  }

  // Function to load documents without page refresh
  function loadDocuments() {
    // Check if we're in a folder view
    const url = new URL(window.location.href);
    const pathname = url.pathname;
    const folderIdMatch = pathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\//);
    
    let requestUrl;
    if (folderIdMatch && folderIdMatch[1]) {
      // If we're in a folder view, load documents from that folder
      const folderId = folderIdMatch[1];
      requestUrl = `/dataroom/folders/${folderId}/`;
      console.log("[DEBUG] Reloading documents from folder ID:", folderId);
    } else {
      // Otherwise load from the current path (root or path-based)
      requestUrl = `/dataroom/?path=${encodeURIComponent(getCurrentPath())}`;
      console.log("[DEBUG] Reloading documents from path:", getCurrentPath());
    }
    
    // Use a regular page load approach but prevent full page reload
    $.ajax({
      url: requestUrl,
      method: "GET",
      success: function(html) {
        // Extract the document table HTML from the response
        const parser = new DOMParser();
        const doc = parser.parseFromString(html, 'text/html');
        const newTbody = $(doc).find('tbody').html();
        
        if (newTbody) {
          // Replace the current table with the new one
          $('tbody').html(newTbody);
          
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
          
          // Hide upload progress container if no active uploads
          if (uploadQueue.length === 0 && activeUploads === 0) {
            $("#upload-progress-container").fadeOut(300, function() {
              $(this).addClass("d-none");
              $("#upload-progress-list").empty();
            });
          }
          
          console.log("Document list refreshed successfully");
        } else {
          console.error("Could not find document table in the response");
          showNotification("Failed to refresh document list");
        }
      },
      error: function() {
        showNotification("Failed to refresh document list");
      }
    });
  }

  
 function loadDocumentPreview(data, documentId) {
   const container = $('.document-preview-container');
   console.log("in main js")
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

  // Version handling functions - only define if not already defined in shared.js
  if (!window.showVersionHistory) {
    
    window.showVersionHistory = function (documentId) {
      console.log("Using fallback showVersionHistory from main.js");
      state.currentDocumentId = documentId;
      
      // Reset and show loading state
      $("#version-loading").removeClass("d-none");
      $("#version-empty").addClass("d-none");
      $("#version-list").addClass("d-none").html('');
      
      // Show the modal first
      const modal = new bootstrap.Modal("#version-history-modal");
      modal.show();
      
      $.get(`/dataroom/document/${documentId}/versions/`)
        .done(function (data) {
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
          
          $versionList.html(
            data.versions
              .map(
                (version) => `
                        <div class="p-3 border-bottom">
                            <div class="d-flex justify-content-between align-items-center">
                                <div>
                                    <div class="d-flex align-items-center">
                                        <div class="rounded-circle bg-primary bg-opacity-10 p-2 me-3">
                                            <i class="bi bi-clock-history text-primary"></i>
                                        </div>
                                        <div>
                                            <span class="fw-semibold">Version ${
                                              version.version_number
                                            }</span>
                                            <div class="text-muted small">by ${
                                              version.uploaded_by_name || `User #${version.uploaded_by}` || 'Unknown user'
                                            }</div>
                                        </div>
                                    </div>
                                </div>
                                <div class="text-muted small">${new Date(
                                  version.upload_timestamp
                                ).toLocaleString()}</div>
                            </div>
                            ${
                              version.description
                                ? `<p class="mt-3 mb-2 text-muted">${version.description}</p>`
                                : ""
                            }
                            <div class="mt-2">
                                <button onclick="downloadVersion('${
                                  version.id
                                }')" class="btn btn-light btn-sm rounded-3">
                                    <i class="bi bi-download me-2"></i>
                                    Download
                                </button>
                            </div>
                        </div>
                    `
              )
              .join("")
          );
          
          // Show the version list
          $versionList.removeClass("d-none");
        })
        .fail(function (xhr) {
          console.error("Failed to load version history:", xhr);
          $("#version-loading").addClass("d-none");
          $("#version-empty").removeClass("d-none").html('<p class="text-danger">Error loading version history</p>');
          const errorMessage = xhr.responseJSON?.error || "Failed to load version history";
          showNotification(errorMessage, "error");
        });
    };
  }

  if (!window.hideVersionHistory) {
    window.hideVersionHistory = function () {
      console.log("Using fallback hideVersionHistory from main.js");
      const modal = bootstrap.Modal.getInstance("#version-history-modal");
      if (modal) {
        modal.hide();
        state.currentDocumentId = null;
      }
    };
  }

  let currentFile = null;

  if (!window.showVersionDescriptionModal) {
    window.showVersionDescriptionModal = function (file) {
      console.log("Using fallback showVersionDescriptionModal from main.js");
      state.versionFileToUpload = file;
      updateFileDisplay();

      const modal = new bootstrap.Modal("#version-description-modal");
      modal.show();
    };
  }

  function updateFileDisplay() {
    const file = state.versionFileToUpload;
    const $fileInfo = $("#file-info-container");
    const $noFile = $("#no-file-container");
    const $uploadBtn = $("#upload-version-btn");

    if (file) {
      // Show file info, hide no file message
      $fileInfo.removeClass("d-none");
      $noFile.addClass("d-none");
      $uploadBtn.prop("disabled", false);

      // Update file information display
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
      } else if (
        file.type.includes("excel") ||
        file.type.includes("spreadsheet")
      ) {
        $icon.addClass("bi-file-excel text-success");
      } else if (
        file.type.includes("presentation") ||
        file.type.includes("powerpoint")
      ) {
        $icon.addClass("bi-file-ppt text-warning");
      } else {
        $icon.addClass("bi-file-earmark text-primary");
      }
    } else {
      // Show no file message, hide file info
      $fileInfo.addClass("d-none");
      $noFile.removeClass("d-none");
      $uploadBtn.prop("disabled", true);
    }

    // Clear any previous error
    $("#version-upload-error")
      .addClass("d-none")
      .find(".error-message")
      .text("");

    // Clear previous description
    $("#version-description").val("");
  }

  window.changeVersionFile = function () {
    // Create a temporary file input
    const input = document.createElement("input");
    input.type = "file";
    input.onchange = function () {
      if (this.files && this.files[0]) {
        state.versionFileToUpload = this.files[0];
        updateFileDisplay();
      }
    };
    input.click();
  };

  window.removeVersionFile = function () {
    state.versionFileToUpload = null;
    updateFileDisplay();
  };

  window.proceedWithVersionUpload = function () {
    if (!state.versionFileToUpload || !state.currentDocumentId) {
      showNotification("No file selected for upload");
      return;
    }

    const description = $("#version-description").val().trim();
    const formData = new FormData();
    formData.append("file", state.versionFileToUpload);
    formData.append("description", description);

    // Disable upload button while processing
    $("#upload-version-btn").prop("disabled", true);

    $.ajax({
      url: `/dataroom/document/${state.currentDocumentId}/upload-version/`,
      method: "POST",
      headers: {
        "X-CSRFToken": getCookie("csrftoken"),
      },
      data: formData,
      processData: false,
      contentType: false,
      success: function (data) {
        if (data.error) {
          // Show error in the modal
          $("#version-upload-error")
            .removeClass("d-none")
            .find(".error-message")
            .text(data.error);
          // Re-enable upload button on error
          $("#upload-version-btn").prop("disabled", false);
        } else {
          showNotification("New version uploaded successfully!", "success");
          
          // Update storage information in header
          updateStorageConfig();
          
          const modal = bootstrap.Modal.getInstance(
            "#version-description-modal"
          );
          if (modal) modal.hide();
          setTimeout(() => location.reload(), 1000);
        }
      },
      error: function (xhr) {
        const errorMessage =
          xhr.responseJSON?.error || "Failed to upload new version";
        // Show error in the modal
        $("#version-upload-error")
          .removeClass("d-none")
          .find(".error-message")
          .text(errorMessage);
        // Re-enable upload button on error
        $("#upload-version-btn").prop("disabled", false);
      },
      complete: function () {
        if (!$("#version-upload-error").hasClass("d-none")) {
          return; // Don't clear form if there's an error
        }
        state.versionFileToUpload = null;
        $("#version-description").val("");
        $("#version-upload").val("");
      },
    });
  };

  // Document operations
  window.downloadDocument = function (documentId, version) {
    window.location.href = `/dataroom/document/${documentId}/download/${version}`;
  };

  window.downloadVersion = function (versionId) {
    window.location.href = `/dataroom/version/${versionId}/download/`;
  };

  // Show rename modal
  window.showRenameModal = function (documentId, currentName) {
    // Set the current name in the input field
    document.getElementById('new-name').value = currentName;
    // Store the document ID in the hidden field
    document.getElementById('rename-item-id').value = documentId;
    
    // Show the modal
    const modal = new bootstrap.Modal(document.getElementById('rename-modal'));
    modal.show();
    
    // Focus on the input field and select the text (excluding extension if it's a file)
    setTimeout(() => {
      const input = document.getElementById('new-name');
      input.focus();
      
      // If it's a file (has extension), select only the name part
      const lastDotIndex = currentName.lastIndexOf('.');
      if (lastDotIndex > 0) {
        input.setSelectionRange(0, lastDotIndex);
      } else {
        input.select();
      }
    }, 100);
  };

  // Handle item renaming
  window.renameItem = function () {
    const documentId = document.getElementById('rename-item-id').value;
    const newName = document.getElementById('new-name').value.trim();
    
    if (!newName) {
      showNotification('Please enter a new name', 'error');
      return;
    }
    
    if (!documentId) {
      showNotification('Document ID not found', 'error');
      return;
    }
    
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
          
          // Update the document name in the UI instead of full page reload
          const documentRow = $(`tr[data-id="${documentId}"]`);
          if (documentRow.length) {
            // Update the name in the document list
            documentRow.find('.fw-medium.text-dark').text(data.name);
            
            // Update any onclick handlers that reference the old name
            documentRow.find('button[onclick*="showRenameModal"]').attr(
              'onclick', 
              `showRenameModal('${data.id}', '${data.name.replace(/'/g, "\\'")}')` 
            );
          }
          
          // If we can't find the row, fall back to page reload
          if (documentRow.length === 0) {
            setTimeout(() => window.location.reload(), 1000);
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
    if (!itemToDelete) return;

    $.ajax({
      url: `/dataroom/document/${itemToDelete}/delete/`,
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
          
          // Load documents instead of refreshing the page
          loadDocuments();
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

    // Initialize folder creation
    $("#create-folder-modal").on("shown.bs.modal", function () {
      $("#folder-name").focus();
    });

    $("#folder-name").on("keypress", function (e) {
      if (e.which === 13) {
        // Enter key
        e.preventDefault();
        createFolder();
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
    console.log("[DEBUG] handleFileUpload triggered");
    // Use the FileUploader from uploader.js instead of direct implementation
    if (window.FileUploader && typeof window.FileUploader.showUploadModal === 'function') {
      window.FileUploader.showUploadModal();
    } else {
      console.error("[DEBUG] FileUploader not available");
      // Fallback to basic file input
      $("#file-upload-input").trigger("click");
    }
  };

  // Folder Upload Functions
  window.handleFolderUpload = function () {
    console.log("[DEBUG] handleFolderUpload triggered");
    // Use the FileUploader from uploader.js if available
    if (window.FileUploader && typeof window.FileUploader.showUploadModal === 'function') {
      window.FileUploader.showUploadModal();
      // After modal is shown, trigger the folder button
      setTimeout(() => {
        $(".upload-folder-trigger").trigger("click");
      }, 100);
    } else {
      console.error("[DEBUG] FileUploader not available");
      // Fallback to basic folder input
      $("#folder-upload-input").trigger("click");
    }
  };

  // Initialize file upload
  function initializeFileUpload() {
    console.log("[DEBUG] Starting file upload initialization");
    
    // Initialize the FileUploader from uploader.js if available
    if (window.FileUploader && typeof window.FileUploader.init === 'function') {
      window.FileUploader.init();
      console.log("[DEBUG] FileUploader initialized from uploader.js");
      return; // Exit early as we're using the external uploader
    }
    
    // Fallback implementation if FileUploader is not available
    console.log("[DEBUG] Using fallback file upload implementation");
    
    const $fileInput = $("#file-upload-input");
    const $uploadTrigger = $(".upload-trigger");
    const $dropzone = $("#dropzone");
    
    // Log element existence
    console.log("[DEBUG] File input exists:", $fileInput.length > 0);
    console.log("[DEBUG] Dropzone exists:", $dropzone.length > 0);
    
    // Remove any existing handlers first
    console.log("[DEBUG] Removing existing event handlers");
    $fileInput.off("change");
    $(document).off("click", ".upload-trigger");
    
    // Set up click handlers using event delegation
    console.log("[DEBUG] Setting up click handlers");
    $(document).on("click", ".upload-trigger", function(e) {
      e.preventDefault();
      e.stopPropagation();
      console.log("[DEBUG] Upload trigger clicked");
      handleFileUpload();
    });

    // Only set up the rest of the implementation if FileUploader is not available
    if (!window.FileUploader) {
      // Initialize dropzone
      if ($dropzone.length) {
        console.log("[DEBUG] Setting up dropzone handlers");
        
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
            console.log("[DEBUG] Drag enter/over");
            $dropzone.addClass('drag-active');
            $dropzone.find('.dropzone-message').addClass('opacity-75');
          }, false);
        });

        ['dragleave', 'drop'].forEach(eventName => {
          $dropzone[0].addEventListener(eventName, function() {
            console.log("[DEBUG] Drag leave/drop");
            $dropzone.removeClass('drag-active');
            $dropzone.find('.dropzone-message').removeClass('opacity-75');
          }, false);
        });

        // Handle drop
        $dropzone[0].addEventListener('drop', function(e) {
          console.log("[DEBUG] Files dropped");
          const files = e.dataTransfer.files;
          if (files && files.length > 0) {
            console.log("[DEBUG] Processing dropped files:", files.length);
            processFiles(files);
          }
        }, false);
      }

      // Set up file input change handler
      $fileInput.on("change", function (event) {
        console.log("[DEBUG] File input change event triggered");
        const files = event.target.files;
        console.log("[DEBUG] Files selected:", files ? files.length : 0);
        
        if (files && files.length > 0) {
          console.log("[DEBUG] Processing files for upload");
          processFiles(files);
          // Clear the input to allow uploading the same file again
          $(this).val("");
          console.log("[DEBUG] File input cleared");
        }
      });
    }
    
    console.log("[DEBUG] File upload initialization complete");
  }

  // Initialize when document is ready
  $(document).ready(function() {
    console.log("[DEBUG] Document ready, initializing file upload");
    initializeFileUpload();
    
    // Also initialize when any modal is shown
    $('.modal').on('shown.bs.modal', function() {
      console.log("[DEBUG] Modal shown, reinitializing file upload");
      initializeFileUpload();
    });
  });
});
