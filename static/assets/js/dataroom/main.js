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
      error: function () {
        showNotification("Failed to create folder. Please try again.");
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
            
            // Update progress bar if it exists
            const progressBar = $('.progress-bar');
            if (progressBar.length) {
                const percentage = data.storage_percentage;
                progressBar.css('width', `${percentage}%`);
                progressBar.attr('aria-valuenow', percentage);
                
                // Update progress bar color
                progressBar.removeClass('bg-success bg-warning bg-danger');
                if (percentage < 70) {
                    progressBar.addClass('bg-success');
                } else if (percentage < 90) {
                    progressBar.addClass('bg-warning');
                } else {
                    progressBar.addClass('bg-danger');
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

  // Call updateStorageConfig when page loads
  $(document).ready(function() {
    updateStorageConfig();
  });

  // File upload queue and tracking
  let uploadQueue = [];
  let activeUploads = 0;

  // Process the files for upload
  function processFiles(files) {
    if (!files || !files.length) {
      console.log("[DEBUG] No files to process");
      return;
    }

    // Reset folder ID cache at the start of a new upload session
    window.folderIdCache = {};
    console.log("[DEBUG] Folder ID cache initialized");

    // Convert FileList to Array and check if there are webkitRelativePath attributes
    // If there are, this is a folder upload
    const newFiles = Array.from(files);
    
    // Check if this is a folder upload
    const isFolderUpload = newFiles.some(file => 
      file.webkitRelativePath || file.relativePath || (file.name && file.name.includes('/'))
    );
    
    if (isFolderUpload) {
      console.log("[DEBUG] Detected folder upload, processing as folder");
      processFolderUpload(newFiles);
      return;
    }

    // Calculate total size of files to be uploaded
    const totalUploadSize = newFiles.reduce((sum, file) => sum + file.size, 0);
    
    // Check if upload would exceed storage limit
    if (UPLOAD_CONFIG.STORAGE_LIMIT && 
        (UPLOAD_CONFIG.USED_STORAGE + totalUploadSize) > UPLOAD_CONFIG.STORAGE_LIMIT) {
      const remainingSpace = UPLOAD_CONFIG.STORAGE_LIMIT - UPLOAD_CONFIG.USED_STORAGE;
      const remainingSpaceMB = Math.floor(remainingSpace / (1024 * 1024));
      showNotification(
        `Upload would exceed storage limit. Only ${remainingSpaceMB}MB of space remaining.`,
        "error"
      );
      return;
    }

    // Check individual file sizes before adding to queue
    const oversizedFiles = newFiles.filter(
      (file) => file.size > UPLOAD_CONFIG.MAX_FILE_SIZE
    );

    if (oversizedFiles.length > 0) {
      const maxSizeMB = UPLOAD_CONFIG.MAX_FILE_SIZE / (1024 * 1024);
      showNotification(
        `One or more files were skipped for exceeding the ${maxSizeMB}MB size limit.`,
        "error"
      );
      
      // Filter out oversized files
      const validFiles = newFiles.filter(
        (file) => file.size <= UPLOAD_CONFIG.MAX_FILE_SIZE
      );
      
      if (validFiles.length === 0) return;
      
      // Continue with valid files only
      uploadQueue = uploadQueue.concat(validFiles);
    } else {
      // All files are valid, add them to the queue
      uploadQueue = uploadQueue.concat(newFiles);
    }

    // Show upload progress container - ensure it's visible
    $("#upload-progress-container").removeClass("d-none").show();

    // Start processing the upload queue
    processUploadQueue();
  }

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

  // Function to update document list after loading
  function updateDocumentList(documents) {
    // Check if we have the table element
    const tableBody = $('.document-list tbody');
    if (tableBody.length === 0) return;
    
    // Clear existing rows
    tableBody.empty();
    
    // Populate table with new data
    if (!documents || documents.length === 0) {
        tableBody.append(`
            <tr>
                <td colspan="6" class="text-center py-5">
                    <div class="text-muted">
                        <i class="bi bi-folder2-open display-1 mb-3"></i>
                        <h5>This folder is empty</h5>
                        <p>Upload files or create folders to get started</p>
                    </div>
                </td>
            </tr>
        `);
        return;
    }
    
    // Iterate through documents
    documents.forEach(doc => {
        // Don't display archived documents in the main view
        if (doc.archived) return;
        
        // Variables for icon and styling
        const isFolder = doc.is_folder || false;
        const iconClass = doc.icon_class || {
            bg: isFolder ? 'primary' : 'secondary',
            icon: isFolder ? 'folder' : 'file-earmark'
        };
        
        // Format date
        const formattedDate = doc.last_modified ? timeSince(new Date(doc.last_modified)) : 'N/A';
        
        // Favorite star
        const favoriteIcon = doc.is_favorite ? 
            '<i class="bi bi-star-fill text-warning"></i>' : 
            '<i class="bi bi-star"></i>';
        
        // Create row
        const row = $(`
            <tr data-id="${doc.id}" class="document-item ${isFolder ? 'folder-item' : 'file-item'}">
                <td style="width: 45%;">
                    <div class="d-flex align-items-center">
                        <div class="rounded-circle bg-${iconClass.bg} bg-opacity-10 d-flex justify-content-center align-items-center" style="width: 40px; height: 40px;">
                            <i class="bi bi-${iconClass.icon} text-${iconClass.bg}"></i>
                        </div>
                        <div class="ms-3">
                            <div class="document-name fw-medium">${doc.name}</div>
                            ${doc.version ? `<div class="small text-muted">Version ${doc.version}</div>` : ''}
                        </div>
                    </div>
                </td>
                <td style="width: 12%;">${isFolder ? `<span class="text-muted small">Folder</span>` : formatFileSize(doc.size || 0)}</td>
                <td style="width: 18%;" class="text-muted small">${formattedDate}</td>
                <td style="width: 15%;" class="text-muted small">${doc.owner || 'Unknown'}</td>
                <td style="width: 5%;" class="text-center">
                    <button class="btn btn-sm btn-link favorite-btn p-0" 
                            data-document-id="${doc.id}" 
                            onclick="toggleFavorite('${doc.id}')"
                            data-bs-toggle="tooltip" 
                            title="${doc.is_favorite ? 'Remove from favorites' : 'Add to favorites'}">
                        ${favoriteIcon}
                    </button>
                </td>
                <td style="width: 5%;" class="text-end">
                    <div class="dropdown">
                        <button class="btn btn-sm btn-outline-primary dropdown-toggle" 
                                type="button" 
                                id="dropdownMenuButton-${doc.id}" 
                                data-bs-toggle="dropdown" 
                                aria-expanded="false">
                            Actions
                        </button>
                        <ul class="dropdown-menu dropdown-menu-end" aria-labelledby="dropdownMenuButton-${doc.id}">
                            ${isFolder ? 
                                `<li><a class="dropdown-item" href="#" onclick="navigateToFolder('${doc.path}', '${doc.id}')"><i class="bi bi-folder me-2"></i>Open</a></li>` : 
                                `<li><a class="dropdown-item" href="/dataroom/document/${doc.id}/preview/"><i class="bi bi-eye me-2"></i>Preview</a></li>`
                            }
                            ${doc.can_download && !isFolder ? 
                                `<li><a class="dropdown-item" href="#" onclick="downloadDocument('${doc.id}')"><i class="bi bi-download me-2"></i>Download</a></li>` : 
                                ''
                            }
                            ${doc.can_edit || isFolder ? 
                                `<li><a class="dropdown-item" href="#" onclick="showRenameModal('${doc.id}', '${doc.name.replace(/'/g, "\\'")}')"><i class="bi bi-pencil me-2"></i>Rename</a></li>` : 
                                ''
                            }
                            ${!isFolder ? 
                                `<li><a class="dropdown-item" href="#" onclick="showVersionHistory('${doc.id}')"><i class="bi bi-clock-history me-2"></i>Version History</a></li>` : 
                                ''
                            }
                            ${doc.can_edit || isFolder ? 
                                `<li><a class="dropdown-item" href="#" onclick="showMoveModal('${doc.id}', '${doc.name.replace(/'/g, "\\'")}')"><i class="bi bi-arrow-right me-2"></i>Move</a></li>` : 
                                ''
                            }
                            ${doc.can_edit ? 
                                `<li><a class="dropdown-item" href="#" onclick="showShareModal('${doc.id}', '${doc.name.replace(/'/g, "\\'")}')"><i class="bi bi-share me-2"></i>Share</a></li>` : 
                                ''
                            }
                            ${doc.can_edit ? 
                                `<li><hr class="dropdown-divider"></li>
                                <li><a class="dropdown-item text-danger" href="#" onclick="showDeleteConfirmation('${doc.id}', '${doc.name.replace(/'/g, "\\'")}')"><i class="bi bi-archive me-2"></i>Archive</a></li>` : 
                                ''
                            }
                        </ul>
                    </div>
                </td>
            </tr>
        `);
        
        // Make the name clickable
        if (isFolder) {
            row.find('.document-name').wrap(`<a href="#" onclick="navigateToFolder('${doc.path}', '${doc.id}')" class="text-decoration-none text-dark"></a>`);
        } else {
            row.find('.document-name').wrap(`<a href="/dataroom/document/${doc.id}/preview/" class="text-decoration-none text-dark"></a>`);
        }
        
        // Add to table
        tableBody.append(row);
    });
    
    // Initialize tooltips
    $('[data-bs-toggle="tooltip"]').tooltip();
  }

  // Utility function to format file size
  function formatFileSize(bytes) {
    if (bytes === 0) return "0 Bytes";
    const k = 1024;
    const sizes = ["Bytes", "KB", "MB", "GB", "TB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
  }

  // Utility function to format time since
  function timeSince(date) {
    const seconds = Math.floor((new Date() - date) / 1000);
    let interval = seconds / 31536000;

    if (interval > 1) return Math.floor(interval) + " years";
    interval = seconds / 2592000;
    if (interval > 1) return Math.floor(interval) + " months";
    interval = seconds / 86400;
    if (interval > 1) return Math.floor(interval) + " days";
    interval = seconds / 3600;
    if (interval > 1) return Math.floor(interval) + " hours";
    interval = seconds / 60;
    if (interval > 1) return Math.floor(interval) + " minutes";
    return Math.floor(seconds) + " seconds";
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
  window.downloadDocument = function (documentId) {
    window.location.href = `/dataroom/document/${documentId}/download/`;
  };

  window.downloadVersion = function (versionId) {
    window.location.href = `/dataroom/version/${versionId}/download/`;
  };

  // Delete functionality (now Archive)
  let itemToDelete = null;
  let deleteConfirmed = false;

  window.showDeleteConfirmation = function (itemId) {
    itemToDelete = itemId;
    deleteConfirmed = false;
    
    // Reset transaction warning
    $("#transaction-links-warning").addClass("d-none");
    $("#transaction-list").empty();
    
    // Show the modal immediately without checking for transaction links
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
        confirmed: deleteConfirmed
      },
      success: function (data) {
        if (data.success) {
          showNotification("Item archived successfully!", "success");
          
          // Try multiple approaches to close the modal
          try {
            // 1. Try the Bootstrap 5 API
            const modal = bootstrap.Modal.getInstance(document.getElementById('delete-confirmation-modal'));
            if (modal) {
              modal.hide();
            } else {
              // 2. If no instance found, try jQuery
              $('#delete-confirmation-modal').modal('hide');
            }
          } catch (e) {
            console.error("Error closing modal:", e);
          }
          
          // 3. Force close with attribute and class removal as fallback
          $('#delete-confirmation-modal').removeClass('show').css('display', 'none');
          $('.modal-backdrop').remove();
          $('body').removeClass('modal-open').css('padding-right', '');
          
          // Load documents instead of refreshing the page
          loadDocuments();
        } else if (data.require_confirmation) {
          // Show transaction warning
          $("#transaction-links-warning").removeClass("d-none");
          const transactionList = $("#transaction-list");
          transactionList.empty();
          
          // Add transaction items to the list
          data.transactions.forEach(transaction => {
            transactionList.append(`<li>${transaction.name || transaction.id}</li>`);
          });
          
          // Set confirmed flag
          deleteConfirmed = true;
        } else if (data.error) {
          showNotification(data.error, "error");
          
          // Close modal with same approaches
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
          
          $('#delete-confirmation-modal').removeClass('show').css('display', 'none');
          $('.modal-backdrop').remove();
          $('body').removeClass('modal-open').css('padding-right', '');
        }
      },
      error: function (xhr) {
        const errorMessage = xhr.responseJSON?.error || "Failed to delete item";
        showNotification(errorMessage, "error");
        
        // Close modal with same approaches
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
        
        $('#delete-confirmation-modal').removeClass('show').css('display', 'none');
        $('.modal-backdrop').remove();
        $('body').removeClass('modal-open').css('padding-right', '');
      },
      complete: function () {
        // Only reset these variables if the deletion was completed (not on require_confirmation)
        if (!deleteConfirmed) {
          itemToDelete = null;
          deleteConfirmed = false;
        }
      },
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

    // Initialize file upload triggers
    $(".upload-trigger").on("click", handleFileUpload);
    
    // Initialize folder upload triggers
    $(".upload-folder-trigger").on("click", handleFolderUpload);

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
    $("#file-upload-input").trigger("click");
  };

  // Folder Upload Functions
  window.handleFolderUpload = function () {
    console.log("[DEBUG] handleFolderUpload triggered");
    $("#folder-upload-input").trigger("click");
  };

  // Initialize file upload
  function initializeFileUpload() {
    const $fileInput = $("#file-upload-input");
    const $folderInput = $("#folder-upload-input");
    
    if (!$fileInput.length) {
      console.error("File input element not found");
      return;
    }

    console.log("[DEBUG] Initializing file upload handlers");
    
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

    // Handle folder upload
    $folderInput.on("change", function (event) {
      console.log("[DEBUG] Folder input change event triggered");
      const files = event.target.files;
      console.log("[DEBUG] Files in folder:", files ? files.length : 0);
      
      if (files && files.length > 0) {
        console.log("Processing folder upload");
        processFolderUpload(files);
        // Clear the input to allow uploading the same folder again
        $(this).val("");
        console.log("[DEBUG] Folder input cleared");
      }
    });
  }

  // Process folder upload
  function processFolderUpload(files) {
    if (!files || !files.length) {
      showNotification("No files selected", "error");
      return;
    }

    // Convert FileList to Array
    let newFiles = Array.from(files);

    // Calculate total size of files to be uploaded
    const totalUploadSize = newFiles.reduce((sum, file) => sum + file.size, 0);
    
    // Check if upload would exceed storage limit
    if (UPLOAD_CONFIG.STORAGE_LIMIT && 
        (UPLOAD_CONFIG.USED_STORAGE + totalUploadSize) > UPLOAD_CONFIG.STORAGE_LIMIT) {
      const remainingSpace = UPLOAD_CONFIG.STORAGE_LIMIT - UPLOAD_CONFIG.USED_STORAGE;
      const remainingSpaceMB = Math.floor(remainingSpace / (1024 * 1024));
      showNotification(
        `Upload would exceed storage limit. Only ${remainingSpaceMB}MB of space remaining.`,
        "error"
      );
      return;
    }

    // Check individual file sizes before adding to queue
    const oversizedFiles = newFiles.filter(
      (file) => file.size > UPLOAD_CONFIG.MAX_FILE_SIZE
    );

    if (oversizedFiles.length > 0) {
      const maxSizeMB = UPLOAD_CONFIG.MAX_FILE_SIZE / (1024 * 1024);
      showNotification(
        `One or more files were skipped for exceeding the ${maxSizeMB}MB size limit.`,
        "error"
      );
      // Filter out oversized files
      newFiles = newFiles.filter(
        (file) => file.size <= UPLOAD_CONFIG.MAX_FILE_SIZE
      );
      if (newFiles.length === 0) return;
    }
    
    // Create a map to store folder structure
    const folderStructure = {};
    
    // Process each file to build folder structure
    newFiles.forEach(file => {
      // Get the relative path from the folder root
      const relativePath = file.webkitRelativePath || file.relativePath || file.name;
      
      // Split the path into segments
      const pathSegments = relativePath.split('/');
      
      // The last segment is the filename
      const fileName = pathSegments.pop();
      
      // The rest is the folder path
      const folderPath = pathSegments.join('/');
      
      // Add to folder structure
      if (!folderStructure[folderPath]) {
        folderStructure[folderPath] = [];
      }
      
      // Add file to its folder
      folderStructure[folderPath].push({
        file: file,
        name: fileName,
        fullPath: relativePath
      });
    });

    // Show upload progress container - ensure it's visible and not hidden
    $("#upload-progress-container").removeClass("d-none").show();
    
    // Add a summary of what's being uploaded
    const totalFiles = newFiles.length;
    const totalFolders = Object.keys(folderStructure).length;
    
    $("#upload-progress-list").prepend(`
      <div class="alert alert-info mb-3">
        <div class="d-flex align-items-center">
          <i class="bi bi-folder2-open me-2"></i>
          <div>
            <strong>Processing Folder Upload</strong>
            <div>Processing ${totalFiles} file${totalFiles === 1 ? '' : 's'} across ${totalFolders} folder${totalFolders === 1 ? '' : 's'}</div>
          </div>
        </div>
      </div>
    `);
    
    // First, create all folders
    const folderPaths = Object.keys(folderStructure);
    folderPaths.sort((a, b) => {
      // Sort by path depth (shorter paths first)
      return a.split('/').length - b.split('/').length;
    });
    
    // Create folders sequentially
    const createFoldersSequentially = async () => {
      const basePath = getCurrentPath();
      
      // Keep track of created paths to avoid duplicates
      const createdPaths = new Set();
      
      for (const folderPath of folderPaths) {
        if (folderPath) {
          try {
            // Split the folder path into segments
            const segments = folderPath.split('/');
            let currentPath = basePath;
            
            // Create each segment of the path
            for (let i = 0; i < segments.length; i++) {
              const segment = segments[i];
              const pathUpToHere = segments.slice(0, i + 1).join('/');
              
              // Only create folder if we haven't created it yet
              if (!createdPaths.has(pathUpToHere)) {
                try {
                  // Create this folder segment
                  await createFolderForUpload(segment, currentPath);
                  createdPaths.add(pathUpToHere);
                } catch (error) {
                  // If folder already exists, just continue
                  if (error.includes('already exists')) {
                    createdPaths.add(pathUpToHere);
                  } else {
                    throw error;
                  }
                }
              }
              
              // Update the current path for the next iteration
              currentPath = basePath + (basePath.endsWith('/') ? '' : '/') + pathUpToHere;
            }
            
            // After creating the complete path, upload all files for this folder
            const files = folderStructure[folderPath];
            for (const fileObj of files) {
              uploadFileWithPath(fileObj.file, folderPath);
            }
          } catch (error) {
            console.error(`Error processing folder ${folderPath}:`, error);
            showNotification(`Error processing folder upload`);
          }
        }
      }
    };
    
    // Start the folder creation and file upload process
    createFoldersSequentially().catch(error => {
      console.error("Error in folder upload process:", error);
      showNotification("Error processing folder upload");
    });
  }

  // Upload file with folder path
  function uploadFileWithPath(file, folderPath) {
    console.log("[DEBUG] uploadFileWithPath called:", file.name, "Path:", folderPath);
    // Create progress element
    const progressId = "upload-" + Date.now();
    const displayPath = folderPath ? `${folderPath}/${file.name}` : file.name;
    
    $("#upload-progress-list").append(`
      <div class="upload-item mb-2" id="${progressId}">
        <div class="d-flex justify-content-between align-items-center mb-1">
          <span class="text-truncate me-3" title="${displayPath}">${displayPath}</span>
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
    
    // Construct the correct path for the file
    const currentPath = getCurrentPath();
    console.log("[DEBUG] Current path:", currentPath);
    // Clean up the paths to prevent double slashes
    const cleanCurrentPath = currentPath.replace(/\/+/g, '/').replace(/\/$/, '');
    const cleanFolderPath = folderPath ? folderPath.replace(/\/+/g, '/').replace(/\/$/, '') : '';
    const targetPath = cleanFolderPath ? `${cleanCurrentPath}/${cleanFolderPath}` : cleanCurrentPath;
    console.log("[DEBUG] Target path:", targetPath);
    
    formData.append("current_path", targetPath);
    formData.append("folder_upload", "true");
    
    // Get the parent folder ID from the URL if we're in a folder
    const url = new URL(window.location.href);
    const pathname = url.pathname;
    console.log("[DEBUG] Current URL pathname:", pathname);
    
    // If we're in a folder view, use the folder ID as parent
    let parentFolderId = null;
    if (pathname.includes('/dataroom/folders/')) {
      // Extract the folder ID from the URL
      const folderIdMatch = pathname.match(/\/dataroom\/folders\/([a-f0-9-]+)\//);
      console.log("[DEBUG] Folder ID match result:", folderIdMatch);
      
      if (folderIdMatch && folderIdMatch[1]) {
        parentFolderId = folderIdMatch[1];
        console.log("[DEBUG] Parent folder ID extracted from URL:", parentFolderId);
      }
    }
    
    // If we have a folder path, we need to find the folder ID for the target folder
    if (folderPath) {
      // We need to query the server to get the folder ID based on path
      // First, check if we created this folder during this upload session
      if (window.folderIdCache && window.folderIdCache[folderPath]) {
        // Use the cached folder ID
        console.log("[DEBUG] Using cached folder ID for path", folderPath, window.folderIdCache[folderPath]);
        formData.append("parent_folder_id", window.folderIdCache[folderPath]);
      } else if (parentFolderId) {
        // If we don't have the folder ID cached, use the parent folder ID from the URL
        // This ensures the files at least go into the current folder if we can't find the specific subfolder
        console.log("[DEBUG] Using parent folder ID from URL:", parentFolderId);
        formData.append("parent_folder_id", parentFolderId);
      }
    } else if (parentFolderId) {
      // If no folder path but we are in a folder view, use that folder ID
      console.log("[DEBUG] Using parent folder ID from URL (no folder path):", parentFolderId);
      formData.append("parent_folder_id", parentFolderId);
    }

    // Log all form data for debugging
    console.log("[DEBUG] Form data for folder upload:");
    for (const pair of formData.entries()) {
      console.log(`[DEBUG] - ${pair[0]}: ${pair[1]}`);
    }

    activeUploads++;
    console.log("[DEBUG] Active uploads increased to:", activeUploads);

    // Start upload with progress tracking
    console.log("[DEBUG] Starting AJAX folder upload request");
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
        console.log("[DEBUG] Folder upload success response:", data);
        if (data.error) {
          console.error("[DEBUG] Folder upload error:", data.error);
          $(`#${progressId}`).addClass("text-danger");
          showNotification(data.error);
        } else {
          console.log("[DEBUG] Folder upload completed successfully");
          $(`#${progressId} .progress-bar`).addClass("bg-success");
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
        console.error("[DEBUG] Folder upload failed:", xhr.status, xhr.statusText);
        console.error("[DEBUG] Error response:", xhr.responseText);
        $(`#${progressId}`).addClass("text-danger");
        showNotification(xhr.responseJSON?.error || "Failed to upload file");
      },
      complete: function () {
        console.log("[DEBUG] Folder upload request completed");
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
          console.log("[DEBUG] No more uploads in queue or active after folder upload");
          setTimeout(() => {
            // Only hide if there are no more items
            if ($("#upload-progress-list").children(".upload-item").length === 0) {
              $("#upload-progress-container").fadeOut(300, function() {
                $(this).addClass("d-none");
              });
            }
          }, 2500);
        } else {
          console.log("[DEBUG] Processing next file in queue after folder upload");
          // Process next file in queue
          processUploadQueue();
        }
      },
    });
  }

  // Create folder for upload
  function createFolderForUpload(folderName, parentPath) {
    console.log('createFolderForUpload', folderName, parentPath);
    return new Promise((resolve, reject) => {
      // Clean up the folder name
      folderName = folderName.trim();
      
      if (!folderName) {
        reject("Invalid folder name");
        return;
      }
      
      // Prepare the data object
      const data = {
        folder_name: folderName,
        create_if_not_exists: true
      };
      
      // If parentPath looks like a UUID (folder ID), send it as folder_id
      if (parentPath && parentPath.match(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i)) {
        data.folder_id = parentPath;
      } else {
        // Clean up the parent path
        parentPath = parentPath ? parentPath.replace(/\/+/g, '/').replace(/\/$/, '') : '/';
        data.current_path = parentPath;
      }
      
      $.ajax({
        url: "/dataroom/folder/create/",
        method: "POST",
        headers: {
          "X-CSRFToken": getCookie("csrftoken"),
        },
        data: data,
        success: function (response) {
          if (response.error) {
            console.error(`Error creating folder ${folderName}:`, response.error);
            reject(response.error);
          } else {
            // Cache the folder ID
            if (!window.folderIdCache) {
              window.folderIdCache = {};
            }
            
            // Determine the full path for this folder
            let fullPath;
            if (parentPath === '/') {
              fullPath = folderName;
            } else if (parentPath.match(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i)) {
              // If parentPath is a UUID, use the current path from the response
              fullPath = response.folder.path.split('/').filter(Boolean).pop();
            } else {
              fullPath = `${parentPath}/${folderName}`;
            }
            
            // Store the folder ID in the cache
            if (response.folder && response.folder.id) {
              console.log(`[DEBUG] Caching folder ID for path ${fullPath}:`, response.folder.id);
              window.folderIdCache[fullPath] = response.folder.id;
            }
            
            resolve(response);
          }
        },
        error: function (xhr) {
          const errorMsg = xhr.responseJSON?.error || "Failed to create folder";
          console.error(`Failed to create folder ${folderName}:`, errorMsg);
          reject(errorMsg);
        }
      });
    });
  }

  // Create HTML for transaction update modal if it doesn't exist
  if (!$("#transaction-update-modal").length) {
    $("body").append(`
      <div class="modal fade" id="transaction-update-modal" tabindex="-1" role="dialog" aria-labelledby="transaction-update-modal-label" aria-hidden="true">
        <div class="modal-dialog modal-dialog-centered">
          <div class="modal-content">
            <div class="modal-header">
              <h5 class="modal-title" id="transaction-update-modal-label">Update Transaction Documents</h5>
              <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
            </div>
            <div class="modal-body">
              <p>This document is linked to the following transactions:</p>
              <div id="transaction-list" class="mb-3">
                <!-- Transactions will be listed here -->
              </div>
              <div class="form-group">
                <label>Would you like to update the document in these transactions with the new version?</label>
                <div class="mt-2">
                  <div class="form-check">
                    <input class="form-check-input" type="radio" name="update_type" id="update-all" value="all">
                    <label class="form-check-label" for="update-all">
                      Update all transactions with the new version
                    </label>
                  </div>
                  <div class="form-check">
                    <input class="form-check-input" type="radio" name="update_type" id="update-selected" value="selected">
                    <label class="form-check-label" for="update-selected">
                      Update only selected transactions
                    </label>
                  </div>
                  <div class="form-check">
                    <input class="form-check-input" type="radio" name="update_type" id="update-none" value="none" checked>
                    <label class="form-check-label" for="update-none">
                      Don't update any transactions
                    </label>
                  </div>
                </div>
              </div>
              <div id="selected-transactions-container" class="mt-3 d-none">
                <p>Select transactions to update:</p>
                <div id="transactions-checkboxes">
                  <!-- Transaction checkboxes will be added here -->
                </div>
              </div>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cancel</button>
              <button type="button" class="btn btn-primary" id="update-transactions-btn">Update</button>
            </div>
          </div>
        </div>
      </div>
    `);

    // Handle radio button change to show/hide selected transactions section
    $(document).on('change', 'input[name="update_type"]', function() {
      if ($(this).val() === 'selected') {
        $('#selected-transactions-container').removeClass('d-none');
      } else {
        $('#selected-transactions-container').addClass('d-none');
      }
    });
  }

  // Function to show the transaction update modal
  window.showTransactionUpdateModal = function(data) {
    // Save reference to document data
    window.currentTransactionDocument = data;
    
    // Populate transaction list
    const $transactionList = $('#transaction-list');
    $transactionList.empty();
    
    const $transactionsCheckboxes = $('#transactions-checkboxes');
    $transactionsCheckboxes.empty();
    
    if (data.transactions && data.transactions.length > 0) {
      // Add transaction info
      const transactionsList = $('<ul class="list-group"></ul>');
      const checkboxesList = $('<div></div>');
      
      data.transactions.forEach(transaction => {
        transactionsList.append(`
          <li class="list-group-item d-flex justify-content-between align-items-center">
            ${transaction.transaction_name || 'Transaction'}
            <span class="badge bg-primary">Version ${transaction.version || '1'}</span>
          </li>
        `);
        
        checkboxesList.append(`
          <div class="form-check">
            <input class="form-check-input transaction-checkbox" type="checkbox" value="${transaction.transaction_id}" id="transaction-${transaction.transaction_id}">
            <label class="form-check-label" for="transaction-${transaction.transaction_id}">
              ${transaction.transaction_name || 'Transaction'} (Version ${transaction.version || '1'})
            </label>
          </div>
        `);
      });
      
      $transactionList.append(transactionsList);
      $transactionsCheckboxes.append(checkboxesList);
    } else {
      $transactionList.append('<p>No transactions found.</p>');
    }
    
    // Set update button click handler
    $('#update-transactions-btn').off('click').on('click', function() {
      updateTransactionDocuments(data);
    });
    
    // Show the modal
    const modal = new bootstrap.Modal(document.getElementById('transaction-update-modal'));
    modal.show();
  };

  // Function to update transaction documents
  window.updateTransactionDocuments = function(data) {
    const updateType = $('input[name="update_type"]:checked').val();
    
    // If updating selected transactions, get the selected transaction IDs
    let selectedTransactions = [];
    if (updateType === 'selected') {
      $('.transaction-checkbox:checked').each(function() {
        selectedTransactions.push($(this).val());
      });
      
      if (selectedTransactions.length === 0) {
        showNotification("Please select at least one transaction or choose 'Don't update any transactions'", "warning");
        return;
      }
    }
    
    // Show a loading spinner
    const $updateBtn = $('#update-transactions-btn');
    const originalText = $updateBtn.text();
    $updateBtn.html('<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> Updating...').prop('disabled', true);
    
    // Prepare the data to send
    const formData = new FormData();
    formData.append('update_transactions', 'true');
    formData.append('update_type', updateType);
    formData.append('document_id', data.document_id || data.id);
    formData.append('transaction_update_only', 'true'); // Flag to indicate this is only a transaction update
    
    // Add selected transactions if applicable
    if (updateType === 'selected' && selectedTransactions.length > 0) {
      selectedTransactions.forEach(transactionId => {
        formData.append('selected_transactions[]', transactionId);
      });
    }
    
    // Send the request to update transactions
    $.ajax({
      url: "/dataroom/document/update-transactions/",
      method: "POST",
      headers: {
        "X-CSRFToken": getCookie("csrftoken"),
      },
      data: formData,
      processData: false,
      contentType: false,
      success: function(response) {
        if (response.error) {
          showNotification(response.error);
        } else {
          showNotification("Document references updated successfully!", "success");
          // Reload document list
          loadDocuments();
        }
        
        // Hide the modal
        const modal = bootstrap.Modal.getInstance(document.getElementById('transaction-update-modal'));
        if (modal) {
          modal.hide();
        }
      },
      error: function(xhr) {
        // If we get a 404 error (endpoint not found), fall back to the original upload URL
        if (xhr.status === 404) {
          // Fall back to the original upload endpoint
          formData.append('version', data.version); // Add the version number
          
          $.ajax({
            url: "/dataroom/document/upload/",
            method: "POST",
            headers: {
              "X-CSRFToken": getCookie("csrftoken"),
            },
            data: formData,
            processData: false,
            contentType: false,
            success: function(response) {
              if (response.error) {
                showNotification(response.error);
              } else {
                showNotification("Document references updated successfully!", "success");
                // Reload document list
                loadDocuments();
              }
              
              // Hide the modal
              const modal = bootstrap.Modal.getInstance(document.getElementById('transaction-update-modal'));
              if (modal) {
                modal.hide();
              }
            },
            error: function(innerXhr) {
              showNotification(innerXhr.responseJSON?.error || "Failed to update transactions");
            },
            complete: function() {
              // Restore the button
              $updateBtn.html(originalText).prop('disabled', false);
            }
          });
        } else {
          showNotification(xhr.responseJSON?.error || "Failed to update transactions");
          // Restore the button
          $updateBtn.html(originalText).prop('disabled', false);
        }
      },
      complete: function() {
        // Always restore the button in the complete callback
        // No need to check xhr here since it's not available in this scope
        $updateBtn.html(originalText).prop('disabled', false);
      }
    });
  };

  // Update the download function to use the passed document ID
  window.downloadCurrentDocument = function(documentId) {
    if (!documentId) {
      documentId = state.currentDocumentId;
    }
    if (!documentId) {
      showNotification('Could not determine document ID', 'error');
      return;
    }
    // First get the download URL from the server
    $.get(`/dataroom/document/${documentId}/download/`)
        .done(function(response) {
            if (response && response.download_url) {
                // Open the presigned URL in a new tab
                window.open(response.download_url, '_blank');
            } else {
                showNotification('Download URL not available', 'error');
            }
        })
        .fail(function() {
            showNotification('Failed to get download URL', 'error');
        });
  };

  // Initialize everything
  initializeComponents();

  // Folder navigation function - uses new Google Drive-style URLs
  window.navigateToFolder = function(path, folderId) {
    // If folder ID is provided, use the new URL structure
    if (folderId) {
      window.location.href = `/dataroom/folders/${folderId}/`;
    } 
    // If only path is provided, use the legacy URL structure temporarily (for backward compatibility)
    else if (path) {
      // First try to convert path to folder ID by calling API
      $.ajax({
        url: '/dataroom/',
        method: 'GET',
        data: { path: path },
        complete: function(response) {
          // Check if we were redirected to a folder ID URL
          if (response.status === 302 || response.responseURL.includes('/folders/')) {
            // If redirected, follow the redirect
            window.location.href = response.responseURL;
          } else {
            // Fallback to old path-based navigation
            window.location.href = `/dataroom/?path=${encodeURIComponent(path)}`;
          }
        }
      });
    } else {
      // Default to root
      window.location.href = '/dataroom/';
    }
  }

  $(document).ready(function () {
    // Check if user has dismissed the URL format notification
    if (localStorage.getItem('url_format_notice_dismissed') === 'true') {
      $('#url-format-update').hide();
    }

    // Initialize everything
    initializeComponents();
  });

  // Helper function to get folder ID by path
  function getFolderIdByPath(path) {
    return new Promise((resolve, reject) => {
      // Check if we have it in cache first
      if (window.folderIdCache && window.folderIdCache[path]) {
        console.log(`[DEBUG] Found folder ID in cache for path ${path}:`, window.folderIdCache[path]);
        resolve(window.folderIdCache[path]);
        return;
      }
      
      // Not in cache, we need to search for it
      console.log(`[DEBUG] Searching for folder ID for path ${path}`);
      
      // Create a simple search for folders matching this path
      $.ajax({
        url: "/dataroom/search/",
        method: "GET",
        data: {
          q: path,
          type: "folder"
        },
        success: function(data) {
          if (data.results && data.results.length > 0) {
            // Look for an exact path match
            const exactMatch = data.results.find(item => 
              item.is_folder && item.path === path
            );
            
            if (exactMatch) {
              console.log(`[DEBUG] Found exact folder match for path ${path}:`, exactMatch.id);
              
              // Cache the ID for future use
              if (!window.folderIdCache) {
                window.folderIdCache = {};
              }
              window.folderIdCache[path] = exactMatch.id;
              
              resolve(exactMatch.id);
            } else {
              console.log(`[DEBUG] No exact folder match found for ${path}`);
              resolve(null);
            }
          } else {
            console.log(`[DEBUG] No search results for folder path ${path}`);
            resolve(null);
          }
        },
        error: function(xhr) {
          console.error(`[DEBUG] Error searching for folder path ${path}:`, xhr.status, xhr.statusText);
          resolve(null);  // Resolve with null instead of rejecting to avoid breaking uploads
        }
      });
    });
  }

  // Initialize components on document ready
  $(function () {
    "use strict";

    // Initialize tooltips
    $('[data-bs-toggle="tooltip"]').tooltip();

    // Initialize dropzone
    initializeFileUpload();

    // Initialize all components
    initializeComponents();

    // Load favorites section if it exists
    const $favoritesSection = $("#favorites-section");
    if ($favoritesSection.length) {
      loadFavorites();
    }
  });
});
