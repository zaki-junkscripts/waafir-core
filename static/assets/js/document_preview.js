// Document Preview and File Upload Toggling

document.addEventListener('DOMContentLoaded', function() {
    // Find all toggle buttons
    const toggleButtons = document.querySelectorAll('.toggle-file-upload');
    
    // Add click event listener to each button
    toggleButtons.forEach(button => {
        button.addEventListener('click', function(e) {
            e.preventDefault(); // Prevent any default button behavior
            
            // Find the closest file-upload-container within the parent container
            const parentContainer = this.closest('.mb-3.p-3.border.rounded.bg-light');
            if (!parentContainer) {
                console.warn('Parent container not found for toggle button');
                return;
            }
            
            const container = parentContainer.querySelector('.file-upload-container');
            if (!container) {
                console.warn('File upload container not found');
                return;
            }
            
            // Toggle the container's visibility
            if (container.style.display === 'none' || !container.style.display) {
                container.style.display = 'block';
                this.innerHTML = '<i class="fas fa-times"></i> Cancel';
                this.classList.remove('btn-outline-info');
                this.classList.add('btn-outline-secondary');
                
                // Trigger focus on the file input
                const fileInput = container.querySelector('input[type="file"]');
                if (fileInput) {
                    fileInput.focus();
                }
            } else {
                container.style.display = 'none';
                this.innerHTML = '<i class="fas fa-exchange-alt"></i> Replace';
                this.classList.remove('btn-outline-secondary');
                this.classList.add('btn-outline-info');
                
                // Clear the file input and any error messages
                const fileInput = container.querySelector('input[type="file"]');
                if (fileInput) {
                    fileInput.value = '';
                    // Remove any error messages
                    const errorMessages = container.querySelectorAll('.invalid-feedback, .alert-danger');
                    errorMessages.forEach(msg => msg.remove());
                    fileInput.classList.remove('is-invalid');
                }
                
                // Remove any progress bars
                const progressBars = container.querySelectorAll('.progress');
                progressBars.forEach(bar => bar.remove());
            }
        });
    });
    
    // Function to handle preview updates
    function updatePreview(file, documentPreview) {
        if (!documentPreview) return;
        
        const reader = new FileReader();
        reader.onload = function(e) {
            if (file.type === 'application/pdf') {
                documentPreview.innerHTML = `<embed src="${e.target.result}" type="application/pdf" style="width: 100%; height: 200px;">`;
            } else if (file.type.startsWith('image/')) {
                const img = new Image();
                img.onload = function() {
                    documentPreview.innerHTML = `<img src="${e.target.result}" class="img-fluid img-thumbnail" style="max-height: 180px; object-fit: contain;">`;
                };
                img.onerror = function() {
                    showFallbackPreview(documentPreview);
                };
                img.src = e.target.result;
            } else {
                showFallbackPreview(documentPreview);
            }
        };
        reader.readAsDataURL(file);
    }
    
    // Function to show fallback preview
    function showFallbackPreview(container) {
        container.innerHTML = `
            <div class="text-center text-muted">
                <i class="fas fa-file fa-3x mb-2"></i>
                <p class="small mb-0">Preview not available</p>
            </div>
        `;
    }
    
    // Handle existing document previews
    const documentPreviews = document.querySelectorAll('.document-preview');
    documentPreviews.forEach(preview => {
        const previewContent = preview.querySelector('img, embed');
        if (!previewContent) return;
        
        // Set preview container styles
        preview.style.maxHeight = '200px';
        preview.style.overflow = 'hidden';
        preview.style.display = 'flex';
        preview.style.alignItems = 'center';
        preview.style.justifyContent = 'center';
        preview.style.backgroundColor = '#f8f9fa';
        preview.style.border = '1px solid #dee2e6';
        preview.style.borderRadius = '4px';
        preview.style.padding = '8px';
        
        // Handle different file types
        if (previewContent.tagName.toLowerCase() === 'embed') {
            previewContent.style.width = '100%';
            previewContent.style.height = '200px';
        } else if (previewContent.tagName.toLowerCase() === 'img') {
            previewContent.style.maxHeight = '180px';
            previewContent.style.maxWidth = '100%';
            previewContent.style.objectFit = 'contain';
            
            // Add error handling for images
            previewContent.onerror = function() {
                showFallbackPreview(preview);
            };
        }
    });
    
    // Handle file input change for previews
    const fileInputs = document.querySelectorAll('input[type="file"]');
    fileInputs.forEach(input => {
        input.addEventListener('change', function() {
            if (this.files && this.files[0]) {
                const file = this.files[0];
                
                // Find the preview container
                let documentPreview;
                const wrapper = this.closest('.file-upload-wrapper');
                if (wrapper) {
                    // For existing documents with preview
                    documentPreview = wrapper.querySelector('.document-preview');
                } else {
                    // For new document upload
                    const container = this.closest('.file-upload-container');
                    if (container) {
                        // Create preview container if it doesn't exist
                        let previewDiv = container.querySelector('.file-preview');
                        if (!previewDiv) {
                            previewDiv = document.createElement('div');
                            previewDiv.className = 'file-preview mt-2';
                            container.insertBefore(previewDiv, container.querySelector('.form-text'));
                        }
                        documentPreview = previewDiv;
                    }
                }
                
                if (documentPreview) {
                    updatePreview(file, documentPreview);
                }
            }
        });
    });
});