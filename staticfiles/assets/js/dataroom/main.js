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

  window.createFolder = function () {
    const name = $("#folder-name").val();
    if (!name) return;

    $.ajax({
      url: "/dataroom/folder/create/",
      method: "POST",
      headers: {
        "X-CSRFToken": getCookie("csrftoken"),
      },
      data: {
        name: name,
        parent_path: getCurrentPath(),
      },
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
    MAX_CONCURRENT_UPLOADS: 5,
    MAX_FILE_SIZE: 100 * 1024 * 1024, // 100MB
    MAX_FILES_PER_UPLOAD: 10, // Maximum number of files that can be selected at once
  };

  // File upload queue and tracking
  let uploadQueue = [];
  let activeUploads = 0;

  function processFiles(files) {
    if (!files || !files.length) {
      console.log("No files selected");
      return;
    }

    // Convert FileList to Array
    let newFiles = Array.from(files);

    // If more files than allowed were selected, keep only the first N files
    if (newFiles.length > UPLOAD_CONFIG.MAX_FILES_PER_UPLOAD) {
      const discardedCount =
        newFiles.length - UPLOAD_CONFIG.MAX_FILES_PER_UPLOAD;
      const discardedFiles = newFiles
        .slice(UPLOAD_CONFIG.MAX_FILES_PER_UPLOAD)
        .map((f) => f.name);

      // Keep only the first N files
      newFiles = newFiles.slice(0, UPLOAD_CONFIG.MAX_FILES_PER_UPLOAD);

      showNotification(
        `Only the first ${UPLOAD_CONFIG.MAX_FILES_PER_UPLOAD} files will be uploaded. ` +
          `${discardedCount} file(s) were skipped: ${discardedFiles.join(
            ", "
          )}`,
        "warning"
      );
    }

    // Check file sizes before adding to queue
    const oversizedFiles = newFiles.filter(
      (file) => file.size > UPLOAD_CONFIG.MAX_FILE_SIZE
    );
    if (oversizedFiles.length > 0) {
      const maxSizeMB = UPLOAD_CONFIG.MAX_FILE_SIZE / (1024 * 1024);
      showNotification(
        `Some files exceed the maximum size of ${maxSizeMB}MB: ${oversizedFiles
          .map((f) => f.name)
          .join(", ")}`
      );
      // Filter out oversized files
      newFiles = newFiles.filter(
        (file) => file.size <= UPLOAD_CONFIG.MAX_FILE_SIZE
      );
      if (newFiles.length === 0) return;
    }

    // Add valid files to upload queue
    uploadQueue = [...uploadQueue, ...newFiles];

    // Show upload progress container
    $("#upload-progress-container").removeClass("d-none");

    // Start processing queue if not already processing
    if (activeUploads < UPLOAD_CONFIG.MAX_CONCURRENT_UPLOADS) {
      processUploadQueue();
    }
  }

  function processUploadQueue() {
    // Process multiple files up to the concurrent upload limit
    while (
      uploadQueue.length > 0 &&
      activeUploads < UPLOAD_CONFIG.MAX_CONCURRENT_UPLOADS
    ) {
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
    formData.append("parent_path", getCurrentPath());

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
        if (data.error) {
          $(`#${progressId}`).addClass("text-danger");
          showNotification(data.error);
        } else {
          $(`#${progressId} .progress-bar`).addClass("bg-success");
          // Reload document list without refreshing page
          loadDocuments();
        }
      },
      error: function (xhr) {
        $(`#${progressId}`).addClass("text-danger");
        showNotification(xhr.responseJSON?.error || "Failed to upload file");
      },
      complete: function () {
        activeUploads--;
        setTimeout(() => {
          $(`#${progressId}`).fadeOut(300, function () {
            $(this).remove();
          });
        }, 2000);

        // Check if we should hide the progress container
        if (uploadQueue.length === 0 && activeUploads === 0) {
          setTimeout(() => {
            $("#upload-progress-container").addClass("d-none");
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
    // Use a regular page load approach but prevent full page reload
    $.ajax({
      url: `/dataroom/?path=${encodeURIComponent(getCurrentPath())}`,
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

  // Function to update document list
  function updateDocumentList(documents) {
    const $tbody = $("tbody");
    if (documents.length === 0) {
      $tbody.html(`
                <tr>
                    <td colspan="5" class="text-center py-5">
                        <div class="text-muted">
                            <i class="bi bi-folder-x display-4 d-block mb-3"></i>
                            <p class="mb-0">This folder is empty</p>
                            <small class="text-muted">Upload files or create a new folder to get started</small>
                        </div>
                    </td>
                </tr>
            `);
    } else {
      $tbody.html(
        documents
          .map(
            (doc) => `
                <tr>
                    <td class="ps-4">
                        <div class="d-flex align-items-center">
                            <div class="rounded-circle bg-light d-flex align-items-center justify-content-center" style="width: 40px; height: 40px; min-width: 40px;">
                                <i class="bi ${
                                  doc.icon_class
                                }" style="font-size: 18px;"></i>
                            </div>
                            ${
                              doc.is_folder
                                ? `
                                <a href="?path=${encodeURIComponent(
                                  doc.document_path
                                )}" class="text-decoration-none ms-3">
                                    <div>
                                        <span class="fw-medium text-dark">${
                                          doc.document_name
                                        }</span>
                                        <div class="small text-muted">${
                                          doc.children_count
                                        } items</div>
                                    </div>
                                </a>
                            `
                                : `
                                <div class="ms-3">
                                    <span class="fw-medium text-dark">${doc.document_name}</span>
                                    <div class="small text-muted">${doc.document_type}</div>
                                </div>
                            `
                            }
                        </div>
                    </td>
                    <td>
                        <span class="badge rounded-pill bg-light text-dark border">
                            ${doc.is_folder ? "Folder" : doc.document_type}
                        </span>
                    </td>
                    <td>
                        ${
                          doc.is_folder
                            ? `
                            <span class="text-muted">--</span>
                        `
                            : `
                            <span class="text-muted">${formatFileSize(
                              doc.size
                            )}</span>
                        `
                        }
                    </td>
                    <td>
                        <span class="text-muted" title="${new Date(
                          doc.updated_at
                        ).toLocaleString()}">
                            ${timeSince(new Date(doc.updated_at))} ago
                        </span>
                    </td>
                    <td class="text-end pe-4">
                        <div class="btn-group">
                            ${
                              !doc.is_folder
                                ? `
                                <button onclick="showVersionHistory('${
                                  doc.id
                                }')" 
                                        class="btn btn-light d-flex align-items-center justify-content-center" 
                                        style="width: 32px; height: 32px;"
                                        data-bs-toggle="tooltip" 
                                        title="View version history">
                                    <i class="bi bi-clock-history" style="font-size: 14px;"></i>
                                </button>
                                <button onclick="showDocumentReview('${
                                  doc.id
                                }', '${doc.document_name}')" 
                                        class="btn btn-light ms-1 d-flex align-items-center justify-content-center"
                                        style="width: 32px; height: 32px;"
                                        data-bs-toggle="tooltip" 
                                        title="Review document">
                                    <i class="bi bi-eye" style="font-size: 14px;"></i>
                                </button>
                                <button onclick="toggleFavorite('${doc.id}')" 
                                        class="btn btn-light ms-1 d-flex align-items-center justify-content-center favorite-btn"
                                        style="width: 32px; height: 32px;"
                                        data-document-id="${doc.id}"
                                        data-bs-toggle="tooltip" 
                                        title="${
                                          doc.is_favorite
                                            ? "Remove from favorites"
                                            : "Add to favorites"
                                        }">
                                    <i class="bi ${
                                      doc.is_favorite
                                        ? "bi-star-fill text-warning"
                                        : "bi-star"
                                    }" style="font-size: 14px;"></i>
                                </button>
                            `
                                : ""
                            }
                            <button class="btn btn-light ms-1 d-flex align-items-center justify-content-center"
                                    style="width: 32px; height: 32px;"
                                    onclick="showRenameModal('${doc.id}', '${
              doc.document_name
            }')"
                                    data-bs-toggle="tooltip" 
                                    title="Rename">
                                <i class="bi bi-pencil" style="font-size: 14px;"></i>
                            </button>
                            <button class="btn btn-light ms-1 d-flex align-items-center justify-content-center delete-trigger"
                                    style="width: 32px; height: 32px;"
                                    data-item-id="${doc.id}" 
                                    data-bs-toggle="tooltip" 
                                    title="Delete">
                                <i class="bi bi-trash text-danger" style="font-size: 14px;"></i>
                            </button>
                        </div>
                    </td>
                </tr>
            `
          )
          .join("")
      );

      // Reinitialize tooltips
      $('[data-bs-toggle="tooltip"]').tooltip();
    }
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
    console.log("Defining fallback version history functions in main.js");
    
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

  // Delete functionality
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
          showNotification("Item deleted successfully!", "success");
          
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
            transactionList.append(`<li>${transaction.name}</li>`);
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


  function getCurrentPath() {
    const urlParams = new URLSearchParams(window.location.search);
    return urlParams.get("path") || "/";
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
    $("#file-upload-input").trigger("click");
  };

  // Initialize file upload
  function initializeFileUpload() {
    const $fileInput = $("#file-upload-input");
    if (!$fileInput.length) {
      console.error("File input element not found");
      return;
    }

    $fileInput.on("change", function (event) {
      const files = event.target.files;
      if (files && files.length > 0) {
        processFiles(files);
        // Clear the input to allow uploading the same file again
        $(this).val("");
      }
    });

    // Initialize upload progress container
    if (!$("#upload-progress-container").length) {
      $("body").append(`
                <div id="upload-progress-container" class="position-fixed bottom-0 end-0 p-3 d-none" style="z-index: 1040; width: 350px;">
                    <div class="card border-0 shadow">
                        <div class="card-header bg-white border-0 d-flex justify-content-between align-items-center py-2">
                            <h6 class="mb-0">
                                <i class="bi bi-cloud-upload me-2"></i>
                                Uploading Files
                            </h6>
                            <button type="button" class="btn-close" onclick="$('#upload-progress-container').addClass('d-none')"></button>
                        </div>
                        <div class="card-body p-3" style="max-height: 300px; overflow-y: auto;">
                            <div id="upload-progress-list">
                                <!-- Upload progress items will be added here dynamically -->
                            </div>
                        </div>
                    </div>
                </div>
            `);
    }
  }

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
});
