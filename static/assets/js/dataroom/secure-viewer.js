// Secure viewer enhancements
(function() {
    // Move these functions to the top of the script
    function showOverlay() {
        const pdfContainer = document.querySelector('.document-preview-container');
        const overlay = document.getElementById('secure-overlay');
        if (pdfContainer && overlay) {
            pdfContainer.style.visibility = 'hidden';
            overlay.style.display = 'flex';
        }
    }

    function hideOverlay() {
        const pdfContainer = document.querySelector('.document-preview-container');
        const overlay = document.getElementById('secure-overlay');
        if (pdfContainer && overlay) {
            pdfContainer.style.visibility = 'visible';
            overlay.style.display = 'none';
        }
    }

    // Security event handlers
    function setupSecurityHandlers() {
        // Disable context menu
        document.addEventListener('contextmenu', function(e) {
            if (e.target instanceof Element && e.target.closest('.document-preview-container')) {
                e.preventDefault();
            }
        });

        // Prevent text selection
        document.addEventListener('selectstart', function(e) {
            if (!e.target) return;
            const container = (e.target instanceof Element) ? e.target.closest('.document-preview-container') : null;
            const iframe = container?.querySelector('iframe');
            if (container && !iframe?.contains(e.target)) {
                e.preventDefault();
            }
        });

        // Prevent copy
        document.addEventListener('copy', function(e) {
            if (e.target instanceof Element && e.target.closest('.document-preview-container')) {
                e.preventDefault();
            }
        });

        // Prevent drag
        document.addEventListener('dragstart', function(e) {
            if (e.target instanceof Element && e.target.closest('.document-preview-container')) {
                e.preventDefault();
            }
        });

        // Handle keyboard shortcuts
        document.addEventListener('keydown', function(e) {
            // Only apply restrictions if we're inside a document preview container
            if (e.target instanceof Element && e.target.closest('.document-preview-container')) {
                // Show overlay for modifier keys and function keys
                if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || 
                    (e.key && e.key.match(/^F\d+$/)) || 
                    (e.keyCode >= 112 && e.keyCode <= 123)) {
                    e.preventDefault();
                    showOverlay();
                    return;
                }

                // Hide overlay on Escape
                if (e.key === 'Escape') {
                    hideOverlay();
                }
            }
        });

        // Window blur/focus handlers
        window.addEventListener('blur', showOverlay);
        window.addEventListener('focus', hideOverlay);

        // Visibility change handler
        document.addEventListener('visibilitychange', function() {
            if (document.visibilityState === 'hidden') {
                showOverlay();
            } else if (document.visibilityState === 'visible') {
                hideOverlay();
            }
        });

        // Mouse leave/enter handlers
        document.addEventListener('mouseleave', showOverlay);
        document.addEventListener('mouseenter', hideOverlay);

        // Handle iframe load
        document.addEventListener('load', function(e) {
            if (e.target && e.target.tagName === 'IFRAME' && e.target.classList.contains('secure-pdf-viewer')) {
                try {
                    const iframeDoc = e.target.contentDocument || e.target.contentWindow.document;
                    iframeDoc.addEventListener('selectstart', function(e) {
                        e.preventDefault();
                    }, true);
                    
                    iframeDoc.addEventListener('copy', function(e) {
                        e.preventDefault();
                    }, true);
                } catch (err) {
                    // Cross-origin restrictions may prevent access
                    console.log('Could not add handlers to iframe content');
                }
            }
        }, true);
    }

    // Initialize when document is ready
    document.addEventListener('DOMContentLoaded', function() {
        setupSecurityHandlers();
    });
})(); 