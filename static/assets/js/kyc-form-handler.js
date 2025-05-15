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
        this.fileUploads = new Map();
        this.initializeEventListeners();
        this.restoreFormData();
    }

    initializeEventListeners() {
        // Form submission
        this.form.addEventListener('submit', this.handleFormSubmit.bind(this));
        
        // File input changes
        document.querySelectorAll('input[type="file"]').forEach(input => {
            input.addEventListener('change', this.handleFileChange.bind(this));
        });
        
        // Shareholder form
        document.getElementById('add-shareholder').addEventListener('click', this.addShareholderEntry.bind(this));
        
        // Input changes for data persistence
        this.form.addEventListener('input', this.updateStoredFormData.bind(this));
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
            const { uploadUrl, fileKey } = await this.getPresignedUrl(file, input.name);
            
            // Upload to S3
            await this.uploadToS3(uploadUrl, file, progressBar);
            
            // Store file reference
            this.fileUploads.set(input.name, fileKey);
            
            // Update UI
            this.updateFilePreview(input, fileKey);
            
        } catch (error) {
            this.showError(input, error.message);
            input.value = '';
        }
    }

    validateFile(file, inputName) {
        // Size validation
        if (file.size > MAX_FILE_SIZE) {
            throw new Error('File size must be less than 30MB');
        }

        // Type validation
        const allowedTypes = ALLOWED_FILE_TYPES[inputName];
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
        progressContainer.innerHTML = `
            <div class="progress-bar" role="progressbar" style="width: 0%"></div>
        `;
        parent.appendChild(progressContainer);
        return progressContainer.querySelector('.progress-bar');
    }

    async getPresignedUrl(file, inputName) {
        const response = await fetch('/onboarding/api/get-presigned-url/', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': this.getCsrfToken()
            },
            body: JSON.stringify({
                fileName: file.name,
                fileType: inputName,
                contentType: file.type
            })
        });

        if (!response.ok) {
            throw new Error('Failed to get upload URL');
        }

        return await response.json();
    }

    async uploadToS3(uploadUrl, file, progressBar) {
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
                    reject(new Error('Upload failed'));
                }
            };

            xhr.onerror = () => reject(new Error('Upload failed'));

            xhr.open('PUT', uploadUrl);
            xhr.send(file);
        });
    }

    updateFilePreview(input, fileKey) {
        const previewContainer = input.parentNode.querySelector('.file-preview');
        // Remove any previous error or success messages in the file upload container
        const parent = input.parentNode;
        parent.querySelectorAll('.invalid-feedback, .alert-success').forEach(el => el.remove());
        if (previewContainer) {
            previewContainer.innerHTML = `
                <div class="alert alert-success">
                    <i class="fas fa-check-circle"></i> File uploaded successfully
                </div>
            `;
        }
        // Also remove is-invalid class if present
        input.classList.remove('is-invalid');
    }

    showError(input, message) {
        // Remove any previous error or success messages in the file upload container
        const parent = input.parentNode;
        parent.querySelectorAll('.invalid-feedback, .alert-success').forEach(el => el.remove());
        const errorDiv = document.createElement('div');
        errorDiv.className = 'invalid-feedback';
        errorDiv.textContent = message;
        parent.appendChild(errorDiv);
        input.classList.add('is-invalid');
    }

    async handleFormSubmit(event) {
        event.preventDefault();

        // Show loading state
        const submitButton = this.form.querySelector('button[type="submit"]');
        const buttonContent = submitButton.querySelector('.button-content');
        const loadingSpinner = submitButton.querySelector('.loading-spinner');
        
        buttonContent.classList.add('d-none');
        loadingSpinner.classList.remove('d-none');
        submitButton.disabled = true;

        try {
            // Validate form
            if (!this.form.checkValidity()) {
                throw new Error('Please fill all required fields');
            }

            // Prepare form data
            const formData = new FormData(this.form);
            
            // Add file references
            this.fileUploads.forEach((fileKey, inputName) => {
                formData.append(inputName, fileKey);
            });

            // Submit form
            const response = await fetch(this.form.action, {
                method: 'POST',
                body: formData,
                headers: {
                    'X-CSRFToken': this.getCsrfToken()
                }
            });

            if (!response.ok) {
                throw new Error('Form submission failed');
            }

            // Clear stored data on success
            this.clearStoredData();
            
            // Show success message
            const successAlert = document.createElement('div');
            successAlert.className = 'alert alert-success alert-dismissible fade show';
            successAlert.innerHTML = `
                Onboarding completed successfully! Redirecting to home page...
                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
            `;
            this.form.insertBefore(successAlert, this.form.firstChild);

            // Redirect to home page after a short delay
            setTimeout(() => {
                window.location.href = '/';
            }, 2000);

        } catch (error) {
            // Reset loading state
            buttonContent.classList.remove('d-none');
            loadingSpinner.classList.add('d-none');
            submitButton.disabled = false;
            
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

    // Shareholder form handling
    addShareholderEntry(data = {}) {
        const template = document.getElementById('shareholder-template');
        const container = document.getElementById('shareholders-container');
        const clone = template.content.cloneNode(true);
        
        // Fill in data if provided
        if (data) {
            clone.querySelector('[name="shareholder_names[]"]').value = data.name || '';
            clone.querySelector('[name="shareholder_phones[]"]').value = data.phone || '';
        }
        
        // Add remove functionality
        const removeButton = clone.querySelector('.remove-shareholder');
        removeButton.addEventListener('click', () => {
            this.removeShareholderEntry(removeButton.closest('.shareholder-entry'));
        });
        
        container.appendChild(clone);
        this.updateStoredFormData();
    }

    removeShareholderEntry(entry) {
        entry.remove();
        this.updateStoredFormData();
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