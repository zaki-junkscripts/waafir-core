// Secure viewer enhancements
(function() {
    // Global watermark protection state
    let watermarkProtection = {
        active: false,
        interval: null,
        originalImageSrc: null,
        checkCount: 0
    };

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

    // Excel Watermark Functions
    function createWatermarkImage(textLines) {
        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');
        
        // Set canvas size
        canvas.width = 1000;
        canvas.height = 1000;
        
        // Set font properties
        ctx.font = 'bold 42px DejaVuSansBold, Arial, sans-serif';
        ctx.letterSpacing = '1px';
        ctx.fillStyle = 'rgba(128, 128, 128, 0.3)';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        
        // Rotate context for diagonal text
        ctx.save();
        ctx.translate(canvas.width / 2, canvas.height / 2);
        ctx.rotate(-Math.PI / 4); // -45 degrees
        
        // Draw each line of text
        const lineHeight = 50;
        const startY = -(textLines.length * lineHeight) / 2;
        
        textLines.forEach((line, index) => {
            ctx.fillText(line, 0, startY + (index * lineHeight));
        });
        
        ctx.restore();
        
        // Return data URL
        return canvas.toDataURL('image/png');
    }

    function showExcelWatermark(userInfo) {
        try {
            // Create watermark content
            const watermarkLines = [
                userInfo.name,
                userInfo.email,
                userInfo.company,
                userInfo.access_time,
                userInfo.ip_placeholder
            ];
            
            // Filter out empty lines
            const filteredLines = watermarkLines.filter(line => line && line.trim());
            
            // Create watermark image
            const watermarkImageSrc = createWatermarkImage(filteredLines);
            watermarkProtection.originalImageSrc = watermarkImageSrc;
            
            // Create image element and add to watermark overlay
            const watermarkImg = document.createElement('img');
            watermarkImg.src = watermarkImageSrc;
            watermarkImg.style.cssText = `
                position: absolute;
                top: 52%;
                left: 50%;
                transform: translate(-50%, -50%);
                pointer-events: none;
                user-select: none;
                -webkit-user-select: none;
                -moz-user-select: none;
                -ms-user-select: none;
                max-width: 100%;
                max-height: 100%;
                opacity: 0.6;
            `;
            watermarkImg.id = 'watermark-image';
            
            // Clear existing content and add image
            const overlay = document.getElementById('excel-watermark-overlay');
            const watermarkContent = overlay?.querySelector('.watermark-content');
            if (watermarkContent) {
                watermarkContent.innerHTML = '';
                watermarkContent.appendChild(watermarkImg);
                overlay.style.display = 'block';
                
                // Start watermark protection
                startWatermarkProtection();
                
                console.log('Excel watermark overlay displayed with image protection');
            }
        } catch (error) {
            console.error('Error showing Excel watermark:', error);
        }
    }

    function startWatermarkProtection() {
        if (watermarkProtection.active) {
            return; // Already active
        }
        
        watermarkProtection.active = true;
        watermarkProtection.checkCount = 0;
        
        // Check and restore watermark every second
        watermarkProtection.interval = setInterval(() => {
            try {
                watermarkProtection.checkCount++;
                
                const overlay = document.getElementById('excel-watermark-overlay');
                const overlayContent = overlay ? overlay.querySelector('.watermark-content') : null;
                const watermarkImg = document.getElementById('watermark-image');
                 
                if (!overlay || !watermarkImg || !overlayContent) {
                    console.warn('Watermark elements missing, recreating...');
                    recreateWatermark();
                    return;
                }
                 
                // Check if overlay is hidden
                const overlayStyles = window.getComputedStyle(overlay);
                if (overlayStyles.display === 'none' || 
                    overlayStyles.visibility === 'hidden' || 
                    overlayStyles.visibility === 'collapse' ||
                    overlayStyles.opacity === '0' ||
                    overlay.style.display === 'none' ||
                    overlay.style.visibility === 'hidden' ||
                    overlay.style.opacity === '0') {
                     
                    console.warn('Watermark overlay hidden, restoring...');
                    overlay.style.display = 'block';
                    overlay.style.visibility = 'visible';
                    overlay.style.opacity = '1';
                }

                // Check if watermark-content div is hidden
                const overlayContentStyles = window.getComputedStyle(overlayContent);
                if (overlayContentStyles.display === 'none' || 
                    overlayContentStyles.visibility === 'hidden' || 
                    overlayContentStyles.visibility === 'collapse' ||
                    overlayContentStyles.opacity === '0' ||
                    overlayContent.style.display === 'none' ||
                    overlayContent.style.visibility === 'hidden' ||
                    overlayContent.style.opacity === '0') {
                     
                    console.warn('Watermark content div hidden, restoring...');
                    overlayContent.style.display = 'block';
                    overlayContent.style.visibility = 'visible';
                    overlayContent.style.opacity = '1';
                }
                
                // Check if image is hidden or modified
                const imgStyles = window.getComputedStyle(watermarkImg);
                if (imgStyles.display === 'none' || 
                    imgStyles.visibility === 'hidden' || 
                    imgStyles.opacity === '0' ||
                    watermarkImg.style.display === 'none' ||
                    watermarkImg.style.visibility === 'hidden' ||
                    watermarkImg.style.visibility  === 'collapse' ||
                    watermarkImg.style.opacity === '0' ||
                    !watermarkImg.src ||
                    watermarkImg.src !== watermarkProtection.originalImageSrc) {
                    
                    console.warn('Watermark image hidden or modified, restoring...');
                    watermarkImg.style.display = 'block';
                    watermarkImg.style.visibility = 'visible';
                    watermarkImg.style.opacity = '0.6';
                    watermarkImg.src = watermarkProtection.originalImageSrc;
                }
                
                // Check if parent elements are hidden
                const parentContainer = overlay.parentElement;
                if (parentContainer) {
                    const parentStyles = window.getComputedStyle(parentContainer);
                    if (parentStyles.display === 'none' || parentStyles.visibility === 'hidden') {
                        console.warn('Parent container hidden, restoring...');
                        parentContainer.style.display = 'block';
                        parentContainer.style.visibility = 'visible';
                    }
                }
                
                // Verify overlay positioning and z-index
                if (overlay.style.position !== 'absolute' || 
                    parseInt(overlay.style.zIndex || overlayStyles.zIndex) < 1000) {
                    overlay.style.position = 'absolute';
                    overlay.style.zIndex = '1000';
                }
                 
                // Verify watermark-content positioning and ensure it's not hidden via CSS
                if (overlayContent.style.position !== 'absolute' ||
                    overlayContent.style.width !== '100%' ||
                    overlayContent.style.height !== '100%') {
                    overlayContent.style.position = 'absolute';
                    overlayContent.style.top = '0';
                    overlayContent.style.left = '0';
                    overlayContent.style.width = '100%';
                    overlayContent.style.height = '100%';
                    overlayContent.style.pointerEvents = 'none';
                }
                 
                // Check for CSS manipulation attempts
                if (overlayContent.style.transform && 
                    (overlayContent.style.transform.includes('translateX(-9999px)') ||
                     overlayContent.style.transform.includes('translateY(-9999px)') ||
                     overlayContent.style.transform.includes('scale(0)'))) {
                    console.warn('Watermark content CSS manipulation detected, restoring...');
                    overlayContent.style.transform = '';
                }
                 
                // Check for size manipulation
                if (overlayContent.style.width === '0px' || 
                    overlayContent.style.height === '0px' ||
                    overlayContent.style.maxWidth === '0px' ||
                    overlayContent.style.maxHeight === '0px') {
                    console.warn('Watermark content size manipulation detected, restoring...');
                    overlayContent.style.width = '100%';
                    overlayContent.style.height = '100%';
                    overlayContent.style.maxWidth = '';
                    overlayContent.style.maxHeight = '';
                }
                
            } catch (error) {
                console.error('Error in watermark protection:', error);
                // Try to recreate watermark on error
                recreateWatermark();
            }
        }, 1000); // Check every second
    }

    function recreateWatermark() {
        try {
            stopWatermarkProtection();
            // Note: This would need to be called with user info from the calling context
            console.warn('Watermark recreation requested - requires user info from caller');
        } catch (error) {
            console.error('Error recreating watermark:', error);
        }
    }

    function stopWatermarkProtection() {
        if (watermarkProtection.interval) {
            clearInterval(watermarkProtection.interval);
            watermarkProtection.interval = null;
        }
        watermarkProtection.active = false;
        watermarkProtection.checkCount = 0;
    }
    
    function hideExcelWatermark() {
        stopWatermarkProtection();
        const overlay = document.getElementById('excel-watermark-overlay');
        if (overlay) {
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

        // Check if onlyoffice-viewer exists
       
        // window.addEventListener('blur', showOverlay);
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
        // document.addEventListener('mouseleave', showOverlay);
        // document.addEventListener('mouseenter', hideOverlay);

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

    // Export functions to global scope for use in other scripts
    window.SecureViewer = {
        showExcelWatermark: showExcelWatermark,
        hideExcelWatermark: hideExcelWatermark,
        stopWatermarkProtection: stopWatermarkProtection,
        showOverlay: showOverlay,
        hideOverlay: hideOverlay,
        enableBlurProtection: enableBlurProtection,
        disableBlurProtection: disableBlurProtection,
        disableOverlay: disableOverlay,
        enableOverlay: enableOverlay
    };

    
    function enableBlurProtection() {
        window.addEventListener('blur', showOverlay);
        console.log('Blur protection enabled');
    }

    function disableBlurProtection() {
        window.removeEventListener('blur', showOverlay);
        console.log('Blur protection disabled');
    }

    function disableOverlay() {
        document.removeEventListener('mouseleave', showOverlay);
        document.removeEventListener('mouseenter', hideOverlay);
    }

    function enableOverlay() {
        document.addEventListener('mouseleave', showOverlay);
        document.addEventListener('mouseenter', hideOverlay);
    }

    // Initialize when document is ready
    document.addEventListener('DOMContentLoaded', function() {
        setupSecurityHandlers();
    });
})(); 