const MAX_FILE_SIZE = 30 * 1024 * 1024; // 30MB
const ALLOWED_FILE_TYPES = {
    'registration_certificate': ['.pdf', '.jpg', '.jpeg', '.png'],
    'group_structure_file': ['.pdf', '.jpg', '.jpeg', '.png'],
    'shareholder_file': ['.pdf', '.doc', '.docx', '.xls', '.xlsx'],
    'shareholder_pictures[]': ['.jpg', '.jpeg', '.png'],
    'shareholder_address_proofs[]': ['.pdf', '.jpg', '.jpeg', '.png']
};

class KYCFormHandler {
    constructor() {
        this.form = document.querySelector('.kyc-form');
        if (!this.form) {
            return;
        }
        
        this.fileUploads = new Map();
        this.shareholderUploads = [];
        this.initializeEventListeners();
        this.restoreFormData();
        
        // Initialize shareholder uploads for existing entries
        document.querySelectorAll('.shareholder-entry').forEach((entry, index) => {
            this.shareholderUploads[index] = {
                picture: null,
                address_proof: null
            };
        });
        
        // Scroll to top when form loads
        window.scrollTo({ top: 0, behavior: 'instant' });
    }

    initializeEventListeners() {
        // Form submission
        this.form.addEventListener('submit', this.handleFormSubmit.bind(this));
        
        // File input changes - attach to all file inputs including modal ones
        this.attachFileInputListeners();
        
        // Re-attach listeners when modal opens (to ensure modal inputs are handled)
        const shareholderModal = document.getElementById('shareholderModal');
        if (shareholderModal) {
            shareholderModal.addEventListener('shown.bs.modal', () => {
                // Re-attach listeners to modal file inputs when modal opens
                const modalFileInputs = shareholderModal.querySelectorAll('input[type="file"]');
                modalFileInputs.forEach(input => {
                    // Check if listener is already attached by checking for a data attribute
                    if (!input.dataset.kycHandlerAttached) {
                        input.addEventListener('change', this.handleFileChange.bind(this));
                        input.dataset.kycHandlerAttached = 'true';
                    }
                });
            });
        }
        
        // Input changes for data persistence
        this.form.addEventListener('input', this.updateStoredFormData.bind(this));
    }
    
    attachFileInputListeners() {
        // Attach listeners to all file inputs on the page
        document.querySelectorAll('input[type="file"]').forEach(input => {
            // Only attach if not already attached
            if (!input.dataset.kycHandlerAttached) {
                input.addEventListener('change', this.handleFileChange.bind(this));
                input.dataset.kycHandlerAttached = 'true';
            }
        });
    }

    async handleFileChange(event) {
        const input = event.target;
        const file = input.files[0];
        
        if (!file) return;

        try {
            // Validate file
            this.validateFile(file, input.name);
            
            // Show upload progress
            const progressBar = this.createProgressBar(input);
            
            // Get presigned URL
            const { uploadUrl, fileKey, sseAlgorithm, sseKmsKeyId } = await this.getPresignedUrl(file, input.name);
            
            // Upload to S3
            await this.uploadToS3(uploadUrl, file, progressBar, sseAlgorithm, sseKmsKeyId);
            
            // Store file reference based on type
            if (input.name === 'shareholder_pictures[]' || input.name === 'shareholder_address_proofs[]') {
                // Get the shareholder entry container
                const shareholderEntry = input.closest('.shareholder-entry');
                if (shareholderEntry) {
                    const index = Array.from(shareholderEntry.parentNode.children).indexOf(shareholderEntry);
                    // Initialize shareholder data if not exists
                    if (!this.shareholderUploads[index]) {
                        this.shareholderUploads[index] = {
                            picture: null,
                            address_proof: null
                        };
                    }
                    
                    // Store the file reference
                    if (input.name === 'shareholder_pictures[]') {
                        this.shareholderUploads[index].picture = fileKey;
                    } else {
                        this.shareholderUploads[index].address_proof = fileKey;
                    }
                    
                } else {
                    console.error('Could not find shareholder entry container for file upload');
                }
            } else if (input.name === 'modal_shareholder_picture' || input.name === 'modal_shareholder_address') {
                // Handle modal file uploads - store the file key on the input element for retrieval
                input.dataset.fileKey = fileKey;
                // Dispatch custom event to notify modal validation that fileKey is set
                const fileKeySetEvent = new CustomEvent('fileKeySet', { 
                    detail: { fileKey, inputName: input.name },
                    bubbles: true 
                });
                input.dispatchEvent(fileKeySetEvent);
            } else {
                this.fileUploads.set(input.name, fileKey);
                // Mark the original input so other logic (like CTA validation) can detect an uploaded file
                input.dataset.fileKey = fileKey;
            }
            
            // Update UI to show success
            this.updateFilePreview(input, fileKey);
            
            // If this was a replacement, update the preview and hide the upload container
            const fileUploadContainer = input.closest('.file-upload-container');
            if (fileUploadContainer && fileUploadContainer.style.display === 'block') {
                const parentContainer = fileUploadContainer.closest('.mb-3.p-3.border.rounded.bg-light');
                if (parentContainer) {
                    // Update the document preview if it exists
                    const documentPreview = parentContainer.querySelector('.document-preview');
                    if (documentPreview && file) {
                        if (file.type === 'application/pdf') {
                            documentPreview.innerHTML = `<embed src="${URL.createObjectURL(file)}" type="application/pdf" style="width: 100%; height: 200px;">`;
                        } else if (file.type.startsWith('image/')) {
                            documentPreview.innerHTML = `<img src="${URL.createObjectURL(file)}" class="img-fluid img-thumbnail" alt="Document Preview">`;
                        }
                    }
                    
                    // Hide the upload container and reset the replace button
                    const toggleButton = parentContainer.querySelector('.toggle-file-upload');
                    if (toggleButton) {
                        fileUploadContainer.style.display = 'none';
                        toggleButton.innerHTML = '<i class="fas fa-exchange-alt"></i> Replace';
                        toggleButton.classList.remove('btn-outline-secondary');
                        toggleButton.classList.add('btn-outline-info');
                    }
                }
            }
            
        } catch (error) {
            console.error('File upload error:', error);
            this.showError(input, error.message);
            input.value = ''; // Clear the file input
            
            // If this was a replacement attempt, keep the upload container visible
            const fileUploadContainer = input.closest('.file-upload-container');
            if (fileUploadContainer) {
                fileUploadContainer.style.display = 'block';
            }
        }
    }

    validateFile(file, inputName) {
        // Size validation
        if (file.size > MAX_FILE_SIZE) {
            throw new Error('File size must be less than 30MB');
        }

        // Type validation
        let allowedTypes = ALLOWED_FILE_TYPES[inputName];
        
        // Handle modal file inputs which have different names
        if (!allowedTypes) {
            if (inputName === 'modal_shareholder_picture') {
                allowedTypes = ALLOWED_FILE_TYPES['shareholder_pictures[]'];
            } else if (inputName === 'modal_shareholder_address') {
                allowedTypes = ALLOWED_FILE_TYPES['shareholder_address_proofs[]'];
            }
        }
        
        if (!allowedTypes) {
            console.warn(`No file type validation defined for input: ${inputName}`);
            return; // Skip validation if no rules defined
        }
        
        const fileExtension = '.' + file.name.split('.').pop().toLowerCase();
        if (!allowedTypes.includes(fileExtension)) {
            throw new Error(`Invalid file type. Allowed types: ${allowedTypes.join(', ')}`);
        }
    }

    createProgressBar(input) {
        // Remove any existing progress bar in the parent node
        const parent = input.parentNode;
        const existingProgress = parent.querySelector('.progress');
        if (existingProgress) {
            existingProgress.remove();
        }
        const progressContainer = document.createElement('div');
        progressContainer.className = 'progress mt-2';
        progressContainer.style.height = '1px';
        progressContainer.innerHTML = `
            <div class="progress-bar" role="progressbar" style="width: 0%"></div>
        `;
        parent.appendChild(progressContainer);
        return progressContainer.querySelector('.progress-bar');
    }

    async getPresignedUrl(file, inputName) {
        // Read first 1024 bytes for content validation (magic bytes)
        const fileChunk = file.slice(0, 1024);
        const fileChunkBase64 = await this.fileToBase64(fileChunk);
        
        const response = await fetch('/onboarding/api/get-presigned-url/', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': this.getCsrfToken()
            },
            body: JSON.stringify({
                fileName: file.name,
                fileType: inputName,
                contentType: file.type,
                fileContent: fileChunkBase64  // Send first bytes for validation
            })
        });

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));
            const errorMessage = errorData.error || 'Failed to get upload URL';
            throw new Error(errorMessage);
        }

        return await response.json();
    }
    
    fileToBase64(file) {
        return new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => {
                // Remove data URL prefix (e.g., "data:image/jpeg;base64,")
                const base64String = reader.result.split(',')[1];
                resolve(base64String);
            };
            reader.onerror = reject;
            reader.readAsDataURL(file);
        });
    }

    async uploadToS3(uploadUrl, file, progressBar, sseAlgorithm, sseKmsKeyId) {
        return new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            
            xhr.upload.onprogress = (event) => {
                if (event.lengthComputable) {
                    const progress = (event.loaded / event.total) * 100;
                    progressBar.style.width = `${progress}%`;
                }
            };

            xhr.onload = () => {
                if (xhr.status === 200) {
                    resolve();
                } else {
                    console.error('Upload failed with status:', xhr.status);
                    console.error('Response:', xhr.responseText);
                    reject(new Error(`Upload failed with status ${xhr.status}: ${xhr.responseText}`));
                }
            };

            xhr.onerror = (error) => {
                console.error('Upload error:', error);
                reject(new Error('Network error during upload'));
            };

            xhr.onabort = () => {
                console.error('Upload aborted');
                reject(new Error('Upload was aborted'));
            };

            xhr.open('PUT', uploadUrl);
            xhr.setRequestHeader('Content-Type', file.type);
            if (sseAlgorithm) {
                xhr.setRequestHeader('x-amz-server-side-encryption', sseAlgorithm);
            }
            if (sseKmsKeyId) {
                xhr.setRequestHeader('x-amz-server-side-encryption-aws-kms-key-id', sseKmsKeyId);
            }
            xhr.send(file);
        });
    }

    updateFilePreview(input, fileKey) {
        const parent = input.parentNode;
        const previewContainer = parent.querySelector('.file-preview');
        
        // Remove any previous messages and invalid state
        parent.querySelectorAll('.invalid-feedback, .alert-success').forEach(el => el.remove());
        input.classList.remove('is-invalid');
        
        // Remove progress bar
        const progressBar = parent.querySelector('.progress');
        if (progressBar) {
            progressBar.remove();
        }
        
        // Show success message
        if (previewContainer) {
            const isShareholderDoc = input.name === 'shareholder_pictures[]' || input.name === 'shareholder_address_proofs[]';
            const docType = input.name === 'shareholder_pictures[]' ? 'Photo ID' : 
                          input.name === 'shareholder_address_proofs[]' ? 'Address Proof' : 
                          'Document';
            
            previewContainer.innerHTML = `
                <div class="alert alert-success">
                    <i class="fas fa-check-circle"></i> ${docType} uploaded successfully
                    ${isShareholderDoc ? '<br><small class="text-muted">You can replace this document by uploading a new one</small>' : ''}
                </div>
            `;
        }
    }

    showError(input, message) {
        // Remove any previous error or success messages in the file upload container
        const parent = input.parentNode;
        parent.querySelectorAll('.invalid-feedback, .alert-success').forEach(el => el.remove());
        
        // Add error message
        const errorDiv = document.createElement('div');
        errorDiv.className = 'invalid-feedback d-block';
        errorDiv.textContent = message;
        parent.appendChild(errorDiv);
        
        // Add error styling
        input.classList.add('is-invalid');
        
        // Remove progress bar if exists
        const progressBar = parent.querySelector('.progress');
        if (progressBar) {
            progressBar.remove();
        }
    }

    async handleFormSubmit(event) {
        event.preventDefault();

        // Prepare submit controls and loader elements
        const submitButton = event.submitter || this.form.querySelector('button[type="submit"]');
        const pageLoader = document.getElementById('onboarding-loader');
        const pageContent = document.getElementById('onboarding-content');
        if (submitButton) submitButton.disabled = true;

        try {
            // Validate form
            if (!this.form.checkValidity()) {
                const invalidFields = Array.from(this.form.querySelectorAll(':invalid'))
                    .map(field => field.name);
                throw new Error('Please fill all required fields');
            }

            // Check if files were uploaded (check both fileUploads Map and input dataset.fileKey)
            const requiredFiles = ['registration_certificate', 'group_structure_file', 'shareholder_file'];
            const missingFiles = [];
            
            requiredFiles.forEach(fileName => {
                const input = this.form.querySelector(`[name="${fileName}"]`);
                const hasUploadedFile = this.fileUploads.has(fileName);
                const hasExistingFile = input && input.dataset && input.dataset.fileKey && input.dataset.fileKey.trim();
                const hasExistingUrl = document.getElementById(`${fileName}_url`) && document.getElementById(`${fileName}_url`).value;
                
                if (!hasUploadedFile && !hasExistingFile && !hasExistingUrl) {
                    missingFiles.push(fileName);
                }
            });
            
            if (missingFiles.length > 0) {
                throw new Error(`Please upload all required files: ${missingFiles.join(', ')}`);
            }

            // Show full-page loader and hide content (after validation passes)
            if (pageLoader && pageContent) {
                pageLoader.classList.remove('d-none');
                pageContent.classList.add('d-none');
            }

            // Create a new FormData instance
            const formData = new FormData(this.form);
            
            // Remove any existing file fields to prevent duplicates
            requiredFiles.forEach(field => {
                formData.delete(field);
            });
            
            // Add file references from S3 (check both fileUploads Map and input dataset.fileKey)
            requiredFiles.forEach(fileName => {
                const input = this.form.querySelector(`[name="${fileName}"]`);
                let fileKey = null;
                
                // Check fileUploads Map first
                if (this.fileUploads.has(fileName)) {
                    fileKey = this.fileUploads.get(fileName);
                }
                // Check input dataset.fileKey
                else if (input && input.dataset && input.dataset.fileKey && input.dataset.fileKey.trim()) {
                    fileKey = input.dataset.fileKey.trim();
                }
                // Check existing URL hidden input
                else {
                    const urlInput = document.getElementById(`${fileName}_url`);
                    if (urlInput && urlInput.value) {
                        fileKey = urlInput.value;
                    }
                }
                
                if (fileKey) {
                    formData.append(fileName, fileKey);
                }
            });
            
            // Also add any other files from fileUploads that aren't in requiredFiles
            this.fileUploads.forEach((fileKey, inputName) => {
                if (!requiredFiles.includes(inputName)) {
                    formData.append(inputName, fileKey);
                }
            });

            // Check if we're using the new modal approach or old inline approach
            const shareholderEntries = document.querySelectorAll('.shareholder-entry');
            const hiddenInputsContainer = document.getElementById('shareholder-hidden-inputs');
            
            if (hiddenInputsContainer && hiddenInputsContainer.innerHTML.trim()) {
                // New modal approach - hidden inputs are already in the form, don't interfere
            } else if (shareholderEntries.length > 0) {
                // Old inline approach - rebuild from shareholder entries
                
                // Clear any existing shareholder fields to prevent duplicates
                formData.delete('shareholder_names[]');
                formData.delete('shareholder_phones[]');
                formData.delete('shareholder_emails[]');
                formData.delete('shareholder_pictures[]');
                formData.delete('shareholder_address_proofs[]');
                
                // Validate and add shareholder data
                const shareholderErrors = [];
                shareholderEntries.forEach((entry, index) => {
                    const name = entry.querySelector('[name="shareholder_names[]"]').value;
                    const phone = entry.querySelector('[name="shareholder_phones[]"]').value;
                    const email = entry.querySelector('[name="shareholder_emails[]"]').value;
                    
                    
                    if (name && phone && email) {
                        // Check if documents are uploaded
                        const uploads = this.shareholderUploads[index];
                        if (!uploads) {
                            shareholderErrors.push(`No documents uploaded for shareholder: ${name}`);
                            return;
                        }
                        
                        if (!uploads.picture) {
                            shareholderErrors.push(`Photo ID not uploaded for shareholder: ${name}`);
                            return;
                        }
                        
                        if (!uploads.address_proof) {
                            shareholderErrors.push(`Address proof not uploaded for shareholder: ${name}`);
                            return;
                        }
                        
                        // Add shareholder data to form
                        formData.append('shareholder_names[]', name);
                        formData.append('shareholder_phones[]', phone);
                        formData.append('shareholder_emails[]', email);
                        formData.append('shareholder_pictures[]', uploads.picture);
                        formData.append('shareholder_address_proofs[]', uploads.address_proof);
                        
                    }
                });
                
                // Check for shareholder errors
                if (shareholderErrors.length > 0) {
                    throw new Error(shareholderErrors.join('\n'));
                }
            } else {
                // No shareholders found - proceeding without shareholder data
            }

            // Submit the form (use form action or current URL if action is empty)
            const formAction = this.form.action || window.location.pathname;
            const response = await fetch(formAction, {
                method: 'POST',
                body: formData,
                headers: {
                    'X-CSRFToken': this.getCsrfToken(),
                    'X-Requested-With': 'XMLHttpRequest'
                }
            });

            if (!response.ok) {
                // Try to parse JSON error response
                try {
                    const errorData = await response.json();
                    if (errorData.errors) {
                        // Clear any previous field errors
                        this.clearFieldErrors();
                        // Display field-specific errors
                        this.displayFieldErrors(errorData.errors);
                        throw new Error(errorData.message || 'Please correct the errors below and try again.');
                    }
                } catch (parseError) {
                    // If not JSON, throw generic error
                    if (parseError.message && parseError.message !== 'Please correct the errors below and try again.') {
                        throw new Error('Form submission failed. Please check all required fields and try again.');
                    }
                    throw parseError;
                }
            }

            // Show success message
            const successAlert = document.createElement('div');
            successAlert.className = 'alert alert-success alert-dismissible fade show';
            successAlert.innerHTML = `
                KYC/AML information submitted successfully! Redirecting...
                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
            `;
            this.form.insertBefore(successAlert, this.form.firstChild);

            // Clear stored data
            this.clearStoredData();

            // Redirect after a short delay
            setTimeout(() => {
                window.location.href = response.headers.get('HX-Redirect') || '/';
            }, 2000);

        } catch (error) {
            // Hide full-page loader and re-enable form on errors
            if (pageLoader && pageContent) {
                pageLoader.classList.add('d-none');
                pageContent.classList.remove('d-none');
            }
            if (submitButton) submitButton.disabled = false;
            
            this.showFormError(error.message);
        }
    }

    showFormError(message) {
        const errorAlert = document.createElement('div');
        errorAlert.className = 'alert alert-danger alert-dismissible fade show';
        errorAlert.innerHTML = `
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        this.form.insertBefore(errorAlert, this.form.firstChild);
    }

    clearFieldErrors() {
        // Remove all dynamically added field error messages
        this.form.querySelectorAll('.field-error-message').forEach(el => el.remove());
        // Reset error styling on inputs (switch back to normal border)
        this.form.querySelectorAll('.input-border-error').forEach(el => {
            el.classList.remove('input-border-error');
            el.classList.add('input-border');
        });
        // Remove any existing alert messages at the top
        this.form.querySelectorAll('.alert-danger').forEach(el => el.remove());
    }

    displayFieldErrors(errors) {
        let firstErrorInput = null;
        
        Object.entries(errors).forEach(([fieldName, errorMessage]) => {
            // Handle general errors
            if (fieldName === 'general') {
                this.showFormError(errorMessage);
                return;
            }
            
            // Find the input field by name or id
            let input = this.form.querySelector(`[name="${fieldName}"]`);
            if (!input) {
                input = this.form.querySelector(`#${fieldName}`);
            }
            
            if (input) {
                // Track first error field for scrolling
                if (!firstErrorInput) {
                    firstErrorInput = input;
                }
                
                // Add error styling to input (toggle border classes)
                if (input.classList.contains('input-border')) {
                    input.classList.remove('input-border');
                    input.classList.add('input-border-error');
                }
                
                // Find the parent column container
                let parentContainer = input.closest('.col-md-6, .col-md-4, .col-12, .col');
                if (!parentContainer) {
                    parentContainer = input.parentNode;
                }
                
                // Check if there's an existing help_text/error div from the template and update it
                let existingError = parentContainer.querySelector('.form-text:not(.field-error-message)');
                if (existingError) {
                    existingError.textContent = errorMessage;
                    existingError.style.color = 'var(--error-500)';
                } else {
                    // Create and append error message after the input (or position-relative wrapper)
                    const errorDiv = document.createElement('div');
                    errorDiv.className = 'form-text field-error-message';
                    errorDiv.style.cssText = 'color: var(--error-500); word-wrap: break-word; overflow-wrap: break-word;';
                    errorDiv.textContent = errorMessage;
                    
                    // Insert after the input's wrapper (position-relative div) or the input itself
                    const inputWrapper = input.closest('.position-relative');
                    if (inputWrapper) {
                        inputWrapper.insertAdjacentElement('afterend', errorDiv);
                    } else {
                        input.insertAdjacentElement('afterend', errorDiv);
                    }
                }
            } else {
                // If field not found, show as general error
                console.warn(`Field not found for error: ${fieldName}`);
                this.showFormError(`${fieldName}: ${errorMessage}`);
            }
        });
        
        // Scroll to first error field after displaying all errors
        if (firstErrorInput) {
            setTimeout(() => {
                firstErrorInput.scrollIntoView({ behavior: 'smooth', block: 'center' });
                firstErrorInput.focus();
            }, 100);
        }
    }

    // Shareholder form handling
    addShareholderEntry(data = {}) {
        const template = document.getElementById('shareholder-template');
        const container = document.getElementById('shareholders-container');
        const clone = template.content.cloneNode(true);
        
        // Fill in data if provided
        if (data) {
            clone.querySelector('[name="shareholder_names[]"]').value = data.name || '';
            clone.querySelector('[name="shareholder_phones[]"]').value = data.phone || '';
            clone.querySelector('[name="shareholder_emails[]"]').value = data.email || '';
        }
        
        // Add remove functionality
        const removeButton = clone.querySelector('.remove-shareholder');
        removeButton.addEventListener('click', () => {
            this.removeShareholderEntry(removeButton.closest('.shareholder-entry'));
        });

        // Add file change listeners for the new shareholder entry
        const fileInputs = clone.querySelectorAll('input[type="file"]');
        fileInputs.forEach(input => {
            input.addEventListener('change', this.handleFileChange.bind(this));
        });
        
        // Initialize file upload containers
        const fileContainers = clone.querySelectorAll('.file-upload-container');
        fileContainers.forEach(container => {
            const previewDiv = container.querySelector('.file-preview');
            if (!previewDiv) {
                const preview = document.createElement('div');
                preview.className = 'file-preview mt-2';
                container.appendChild(preview);
            }
        });
        
        const newEntry = container.appendChild(clone);
        
        // Initialize shareholder uploads for the new entry
        const index = Array.from(container.children).indexOf(newEntry);
        this.shareholderUploads[index] = {
            picture: null,
            address_proof: null
        };
        
        this.updateStoredFormData();
    }

    removeShareholderEntry(entry) {
        const index = Array.from(entry.parentNode.children).indexOf(entry);
        
        // Remove the shareholder's uploads from tracking
        if (this.shareholderUploads[index]) {
            this.shareholderUploads.splice(index, 1);
        }
        
        entry.remove();
        this.updateStoredFormData();
        
        // Reindex remaining shareholder uploads
        document.querySelectorAll('.shareholder-entry').forEach((entry, newIndex) => {
            if (this.shareholderUploads[newIndex]) {
                this.shareholderUploads[newIndex] = this.shareholderUploads[newIndex];
            }
        });
    }

    // Data persistence
    updateStoredFormData() {
        const formData = new FormData(this.form);
        const data = {};
        formData.forEach((value, key) => {
            if (key !== 'csrfmiddlewaretoken') {
                data[key] = value;
            }
        });

        // Store shareholders separately
        const shareholders = [];
        document.querySelectorAll('.shareholder-entry').forEach(entry => {
            shareholders.push({
                name: entry.querySelector('[name="shareholder_names[]"]').value,
                phone: entry.querySelector('[name="shareholder_phones[]"]').value
            });
        });

        sessionStorage.setItem('kycFormData', JSON.stringify(data));
        sessionStorage.setItem('kycShareholders', JSON.stringify(shareholders));
    }

    restoreFormData() {
        const savedFormData = sessionStorage.getItem('kycFormData');
        const savedShareholders = sessionStorage.getItem('kycShareholders');

        if (savedFormData) {
            const data = JSON.parse(savedFormData);
            Object.entries(data).forEach(([key, value]) => {
                const input = this.form.querySelector(`[name="${key}"]`);
                if (input && input.type !== 'file') {
                    input.value = value;
                }
            });
        }

        if (savedShareholders) {
            const shareholders = JSON.parse(savedShareholders);
            shareholders.forEach(shareholder => {
                this.addShareholderEntry(shareholder);
            });
        }

        // Show already uploaded files for main KYC documents if URLs are present
        const fileFields = [
            { name: 'registration_certificate', urlId: 'registration_certificate_url' },
            { name: 'group_structure_file', urlId: 'group_structure_file_url' },
            { name: 'shareholder_file', urlId: 'shareholder_file_url' }
        ];
        fileFields.forEach(field => {
            const fileUrl = document.getElementById(field.urlId)?.value;
            const input = this.form.querySelector(`[name="${field.name}"]`);
            if (input && fileUrl) {
                // Treat existing files as uploaded
                this.fileUploads.set(field.name, fileUrl);
                // Mark input so other logic can see it's satisfied
                input.dataset.fileKey = fileUrl;
                const previewContainer = input.parentNode.querySelector('.file-preview');
                if (previewContainer) {
                    previewContainer.innerHTML = `
                        <div class="alert alert-info">
                            <a href="${fileUrl}" target="_blank" class="btn btn-sm btn-primary">Download</a>
                            <span class="ms-2 text-muted">File already uploaded.</span>
                        </div>
                    `;
                }
            }
        });
    }

    clearStoredData() {
        sessionStorage.removeItem('kycFormData');
        sessionStorage.removeItem('kycShareholders');
    }

    getCsrfToken() {
        return document.querySelector('[name=csrfmiddlewaretoken]').value;
    }
}

// Initialize form handler when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    new KYCFormHandler();
}); 