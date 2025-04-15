// Document Preview and File Upload Toggling

document.addEventListener('DOMContentLoaded', function() {
    // Find all toggle buttons
    const toggleButtons = document.querySelectorAll('.toggle-file-upload');
    
    // Add click event listener to each button
    toggleButtons.forEach(button => {
        button.addEventListener('click', function() {
            // Find the closest file-upload-container
            const container = this.closest('.mb-3').querySelector('.file-upload-container');
            
            // Toggle the container's visibility
            if (container.style.display === 'none') {
                container.style.display = 'block';
                this.innerHTML = '<i class="fas fa-times"></i> Cancel';
                this.classList.remove('btn-outline-info');
                this.classList.add('btn-outline-secondary');
            } else {
                container.style.display = 'none';
                this.innerHTML = '<i class="fas fa-exchange-alt"></i> Replace';
                this.classList.remove('btn-outline-secondary');
                this.classList.add('btn-outline-info');
                
                // Clear the file input
                const fileInput = container.querySelector('input[type="file"]');
                if (fileInput) {
                    fileInput.value = '';
                }
            }
        });
    });
    
    // Make sure image previews are properly sized
    const documentPreviews = document.querySelectorAll('.document-preview img');
    documentPreviews.forEach(img => {
        img.style.maxHeight = '150px';
        img.style.width = 'auto';
        img.style.margin = '0 auto';
        img.style.display = 'block';
        
        // Add error handling for broken images
        img.onerror = function() {
            // Get the parent container
            const previewContainer = this.closest('.document-preview');
            if (previewContainer) {
                // Replace with a file icon
                previewContainer.innerHTML = `
                    <div class="document-icon text-center">
                        <i class="fas fa-file fa-4x text-secondary"></i>
                        <p class="mt-2 mb-0 small text-muted">Document</p>
                    </div>
                `;
            }
        };
    });
    
    // Initialize tooltips
    if (typeof bootstrap !== 'undefined' && bootstrap.Tooltip) {
        const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
        tooltipTriggerList.map(function (tooltipTriggerEl) {
            return new bootstrap.Tooltip(tooltipTriggerEl);
        });
    }
    
    // Check if images are already broken (might have loaded before our script)
    setTimeout(function() {
        documentPreviews.forEach(img => {
            // If natural width and height are 0, the image is broken
            if (img.naturalWidth === 0 && img.naturalHeight === 0 && !img.complete) {
                img.onerror();
            }
        });
    }, 500);
}); 