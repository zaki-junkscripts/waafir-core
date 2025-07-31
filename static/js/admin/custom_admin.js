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

  // CSV Upload functionality
  initializeCSVUpload();
});

function initializeCSVUpload() {
  const uploadStatusSection = document.getElementById('upload-status-section');
  const statusList = document.getElementById('status-list');
  const processDataSection = document.getElementById('process-data-section');
  const processDataBtn = document.getElementById('process-data-btn');
  const uploadStatuses = new Map(); // Track upload statuses
  
  if (!uploadStatusSection || !statusList) {
    return; // Not on the performance data upload page
  }
  
  // Define all required data types
  const requiredDataTypes = ['borrowers', 'collateral-valuation', 'collateral', 'loan', 'payment', 'scheduled-repayment'];
  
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
    
    // Add to status list
    addStatusItem(dataType, file.name, 'uploading');
    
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
    
    // Update status list
    updateStatusItem(dataType, data.filename, 'success', data.message);
    
    // Mark as uploaded in our tracking
    uploadStatuses.set(dataType, 'uploaded');
    
    // Check if all uploads are complete
    checkAllUploadsComplete();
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
    
    // Update status list
    updateStatusItem(dataType, '', 'error', errorMessage);
    
    // Note: We don't clear the file input on error, as requested
  }
  
  function checkAllUploadsComplete() {
    // Check if all required data types have been successfully uploaded
    const allComplete = requiredDataTypes.every(dataType => 
      uploadStatuses.get(dataType) === 'uploaded'
    );
    
    if (allComplete) {
      // Show and enable the Process Data button
      processDataSection.classList.remove('hidden');
      processDataBtn.disabled = false;
      processDataBtn.textContent = 'Process Data';
    }
  }
  
  function addStatusItem(dataType, filename, status) {
    // Show status section
    uploadStatusSection.classList.remove('hidden');
    
    // Create status item
    const statusItem = document.createElement('li');
    statusItem.className = `status-item ${status}`;
    statusItem.setAttribute('data-type', dataType);
    
    const displayName = dataType.replace('-', ' ').replace(/\b\w/g, l => l.toUpperCase());
    const statusText = status === 'uploading' ? 'Uploading...' : status;
    
    statusItem.innerHTML = `
      <div>
        <strong>${displayName}</strong>
        ${filename ? `<br><small>${filename}</small>` : ''}
      </div>
      <span class="status-badge ${status}">${statusText}</span>
    `;
    
    // Remove existing item for this data type if it exists
    const existingItem = statusList.querySelector(`[data-type="${dataType}"]`);
    if (existingItem) {
      existingItem.remove();
    }
    
    statusList.appendChild(statusItem);
  }
  
  function updateStatusItem(dataType, filename, status, message) {
    const statusItem = statusList.querySelector(`[data-type="${dataType}"]`);
    if (statusItem) {
      const displayName = dataType.replace('-', ' ').replace(/\b\w/g, l => l.toUpperCase());
      const statusText = status === 'success' ? 'Success' : 'Error';
      
      statusItem.className = `status-item ${status}`;
      statusItem.innerHTML = `
        <div>
          <strong>${displayName}</strong>
          ${filename ? `<br><small>${filename}</small>` : ''}
          ${message ? `<br><small style="font-style: italic;">${message}</small>` : ''}
        </div>
        <span class="status-badge ${status}">${statusText}</span>
      `;
    }
  }
  
  function showError(errorElement, message) {
    errorElement.textContent = message;
    errorElement.classList.remove('hidden');
  }
  
}
