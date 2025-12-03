document.addEventListener("DOMContentLoaded", function () {
  const actionSelectContainer = document.querySelector(".actions");
  const formElement = document.querySelector("#changelist-form");
  const resultsTable = document.querySelector(".card");

  if (actionSelectContainer && formElement && resultsTable) {
    // Create a "Bulk Actions" placeholder option
    const selectElement = actionSelectContainer.querySelector("select");
    if (selectElement) {
      const bulkActionsOption = document.createElement("option");
      bulkActionsOption.value = "";
      bulkActionsOption.disabled = true;
      bulkActionsOption.selected = true;
      bulkActionsOption.textContent = "Bulk Actions";
      selectElement.insertBefore(bulkActionsOption, selectElement.firstChild);
    }
    
    // Create a container for the actions below the table
    const actionsAfterTableContainer = document.createElement("div");
    actionsAfterTableContainer.className = "actions-after-table mt-3";
    
    // Move the actions container below the table
    actionsAfterTableContainer.appendChild(actionSelectContainer);
    resultsTable.parentNode.insertBefore(actionsAfterTableContainer, resultsTable.nextSibling);
    
    // Add the actions container back to the form to ensure it's submitted
    formElement.appendChild(actionsAfterTableContainer);
  }

  // Initialize lender API key copy functionality
  initializeLenderApiKeyCopy();

  // CSV Upload functionality
  initializeCSVUpload();
});

// Lender API Key Copy Functionality
function initializeLenderApiKeyCopy() {
  // Use event delegation to handle clicks on copy buttons
  document.addEventListener('click', function(e) {
    const copyBtn = e.target.closest('.copy-lender-api-key-btn');
    if (!copyBtn) return;

    const fieldId = copyBtn.getAttribute('data-field-id');
    const apiKeyInput = document.getElementById(fieldId);
    
    if (!apiKeyInput) return;

    const apiKey = apiKeyInput.value;
    
    // Copy to clipboard
    navigator.clipboard.writeText(apiKey).then(function() {
      // Visual feedback
      const originalHTML = copyBtn.innerHTML;
      const originalText = copyBtn.textContent.trim();
      
      copyBtn.innerHTML = '<i class="fas fa-check"></i> Copied!';
      copyBtn.classList.add('copied');
      
      // Reset after 2 seconds
      setTimeout(function() {
        copyBtn.innerHTML = originalHTML;
        copyBtn.classList.remove('copied');
      }, 2000);
    }).catch(function(err) {
      console.error('Failed to copy:', err);
      alert('Failed to copy API key to clipboard');
    });
  });
}

function initializeCSVUpload() {
  const uploadStatusSection = document.getElementById('upload-status-section');
  const statusTableBody = document.getElementById('status-tbody');
  const uploadStatuses = new Map(); // Track upload statuses
  const fullscreenLoader = document.getElementById('fullscreen-loader');
  
  if (!uploadStatusSection || !statusTableBody) {
    return; // Not on the performance data upload page
  }
  
  // Handle CSV form submissions
  const csvForms = document.querySelectorAll('.csv-form');
  
  csvForms.forEach(form => {
    form.addEventListener('submit', function(e) {
      e.preventDefault(); // Always prevent default form submission
      
      const fileInput = form.querySelector('input[type="file"]');
      const submitBtn = form.querySelector('button[type="submit"]');
      const errorMsg = form.querySelector('.error-message');
      const successMsg = form.querySelector('.success-message');
      const uploadOption = form.closest('.upload-option');
      const dataType = form.getAttribute('data-type');
      
      // Clear previous messages
      errorMsg.classList.add('hidden');
      successMsg.classList.add('hidden');
      errorMsg.textContent = '';
      successMsg.textContent = '';
      
      if (!fileInput.files.length) {
        showError(errorMsg, 'Please select a CSV file to upload.');
        return;
      }
      
      const file = fileInput.files[0];
      
      // Validate file type
      if (!file.name.toLowerCase().endsWith('.csv')) {
        showError(errorMsg, 'Please select a CSV file only.');
        return;
      }
      
      // Start upload process
      startUpload(form, uploadOption, dataType, file);
    });
    
    // Handle file input change to show file selection
    const fileInput = form.querySelector('input[type="file"]');
    fileInput.addEventListener('change', function(e) {
      const errorMsg = form.querySelector('.error-message');
      const successMsg = form.querySelector('.success-message');
      
      if (e.target.files.length > 0) {
        const file = e.target.files[0];
        if (!file.name.toLowerCase().endsWith('.csv')) {
          showError(errorMsg, 'Please select a CSV file only.');
          e.target.value = ''; // Clear the input
        } else {
          errorMsg.classList.add('hidden');
          successMsg.classList.add('hidden');
        }
      }
    });
  });
  
  function startUpload(form, uploadOption, dataType, file) {
    const submitBtn = form.querySelector('button[type="submit"]');
    const errorMsg = form.querySelector('.error-message');
    const successMsg = form.querySelector('.success-message');
    
    // Update UI for uploading state
    submitBtn.disabled = true;
    submitBtn.textContent = 'Uploading...';
    uploadOption.classList.add('uploading');
    uploadOption.classList.remove('error', 'uploaded');
    
    // Add to status table
    addOrReplaceStatusRow(dataType, file.name, 'Uploading...', '—');
    
    // Prepare form data
    const formData = new FormData();
    formData.append('file', file);
    formData.append('data_type', dataType);
    formData.append('csrfmiddlewaretoken', form.querySelector('[name=csrfmiddlewaretoken]').value);
    
    // Make AJAX request
    fetch(window.location.href, {
      method: 'POST',
      body: formData,
      headers: {
        'X-Requested-With': 'XMLHttpRequest'
      }
    })
    .then(response => response.json())
    .then(data => {
      if (data.success) {
        handleUploadSuccess(form, uploadOption, dataType, data);
      } else {
        handleUploadError(form, uploadOption, dataType, data.error || 'Upload failed');
      }
    })
    .catch(error => {
      console.error('Upload error:', error);
      handleUploadError(form, uploadOption, dataType, 'Network error occurred');
    });
  }
  
  function handleUploadSuccess(form, uploadOption, dataType, data) {
    // Hide the entire upload option container on success
    uploadOption.style.display = 'none';
    
    // Update status table: Upload successful, status queued for processing
    addOrReplaceStatusRow(dataType, data.filename, 'Successful', 'Queued for processing');
    
    // Mark as uploaded in our tracking
    uploadStatuses.set(dataType, 'uploaded');
  }
  
  function handleUploadError(form, uploadOption, dataType, errorMessage) {
    const submitBtn = form.querySelector('button[type="submit"]');
    const errorMsg = form.querySelector('.error-message');
    
    // Update UI for error state
    uploadOption.classList.remove('uploading', 'uploaded');
    uploadOption.classList.add('error');
    
    // Reset button
    submitBtn.disabled = false;
    submitBtn.textContent = 'Upload CSV';
    
    // Show error message
    showError(errorMsg, errorMessage);
    
    // Update status table with error
    addOrReplaceStatusRow(dataType, '', 'Failed', errorMessage);
    
    // Note: We don't clear the file input on error, as requested
  }
  
  function addOrReplaceStatusRow(dataType, filename, uploadResult, statusText) {
    // Show status section
    uploadStatusSection.classList.remove('hidden');

    const displayName = dataType.replace('-', ' ').replace(/\b\w/g, l => l.toUpperCase());
    const rowAttr = `[data-type="${dataType}"]`;
    let row = statusTableBody.querySelector(rowAttr);

    if (!row) {
      row = document.createElement('tr');
      row.setAttribute('data-type', dataType);
      row.innerHTML = `
        <td class="col-type">${displayName}</td>
        <td class="col-file">${filename || ''}</td>
        <td class="col-result">${uploadResult}</td>
        <td class="col-status">${statusText}</td>
      `;
      statusTableBody.appendChild(row);
    } else {
      row.querySelector('.col-file').textContent = filename || '';
      row.querySelector('.col-result').textContent = uploadResult;
      row.querySelector('.col-status').textContent = statusText;
    }
  }
  
  function showError(errorElement, message) {
    errorElement.textContent = message;
    errorElement.classList.remove('hidden');
  }
  
  // Helpers for status loading
  function extractFileName(s3Path) {
    if (!s3Path || typeof s3Path !== 'string') return '';
    const parts = s3Path.split('/');
    return parts[parts.length - 1] || '';
  }
  
  function loadExistingStatuses() {
    const url = window.location.pathname + 'status/';
    if (fullscreenLoader) {
      fullscreenLoader.classList.remove('hidden');
    }
    fetch(url, {
      method: 'GET',
      headers: { 'accept': 'application/json' },
      credentials: 'same-origin'
    })
    .then(resp => {
      if (!resp.ok) throw new Error('HTTP ' + resp.status);
      return resp.json();
    })
    .then(payload => {
      // New API shape: { lender_id, count, uploads: [ ... ] }
      if (payload && Array.isArray(payload.uploads)) {
        const latestByType = new Map();
        payload.uploads.forEach(item => {
          if (!item) return;
          const type = item.csv_type || '-';
          const timestamp = new Date(item.updated_at || item.created_at || 0).getTime();
          const prev = latestByType.get(type);
          if (!prev || timestamp > prev._ts) {
            latestByType.set(type, { ...item, _ts: timestamp });
          }
        });

        latestByType.forEach((item, type) => {
          const fileName = extractFileName(item.file_name) || item.original_filename || '';
          const statusText = item.status || '-';
          addOrReplaceStatusRow(type, fileName, "Success", statusText);
          hideUploadWidget(type);
        });
        return;
      }

      // Legacy shape: [ { csv_type, s3_path, status, ... }, ... ]
      if (Array.isArray(payload) && payload.length > 0) {
        payload.forEach(item => {
          const dataType = item && item.csv_type ? item.csv_type : '-';
          const fileName = extractFileName(item && (item.s3_path || item.file_name)) || item.original_filename || '';
          const statusText = item && item.status ? item.status : '-';
          addOrReplaceStatusRow(dataType, fileName, "Success", statusText);
          hideUploadWidget(dataType);
        });
        return;
      }
    })
    .catch(err => {
      const tr = document.createElement('tr');
      const td = document.createElement('td');
      td.colSpan = 4;
      td.textContent = 'Failed to load status: ' + err.message;
      tr.appendChild(td);
      statusTableBody.appendChild(tr);
      uploadStatusSection.classList.remove('hidden');
    })
    .finally(() => {
      if (fullscreenLoader) {
        fullscreenLoader.classList.add('hidden');
      }
      uploadStatusSection.classList.remove('hidden');
    });
  }

  // Initial load
  loadExistingStatuses();

  function hideUploadWidget(dataType) {
    if (!dataType || dataType === '-') return;
    const selector = '.upload-option[data-type="' + dataType + '"]';
    const option = document.querySelector(selector);
    if (option) {
      option.style.display = 'none';
    }
  }
}
