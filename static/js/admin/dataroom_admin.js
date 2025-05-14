/**
 * Dataroom Admin JavaScript
 * Provides enhanced UI functionality for Dataroom admin pages
 */
(function($) {
    'use strict';
    
    $(document).ready(function() {
        // Initialize tooltips if available
        if($.fn.tooltip) {
            $('.help-tooltip').tooltip();
        }
        
        // Validation for file size vs storage limit
        function validateFileSizeLimit() {
            const storageUnitSelect = $('#id_storage_limit_unit');
            const storageLimitInput = $('#id_storage_limit_value');
            const fileSizeUnitSelect = $('#id_max_file_size_unit');
            const fileSizeInput = $('#id_max_file_size_value');
            
            if (!storageUnitSelect.length || !storageLimitInput.length || 
                !fileSizeUnitSelect.length || !fileSizeInput.length) {
                return; // Required elements not found
            }
            
            function getValueInBytes(value, unit) {
                if (unit === 'GB') {
                    return value * 1024 * 1024 * 1024;
                } else if (unit === 'MB') {
                    return value * 1024 * 1024;
                } else if (unit === 'KB') {
                    return value * 1024;
                }
                return value;
            }
            
            function validateLimits() {
                const storageBytes = getValueInBytes(
                    parseFloat(storageLimitInput.val() || 0), 
                    storageUnitSelect.val()
                );
                
                const fileSizeBytes = getValueInBytes(
                    parseFloat(fileSizeInput.val() || 0), 
                    fileSizeUnitSelect.val()
                );
                
                const warningContainer = $('#file-size-warning');
                
                if (fileSizeBytes > storageBytes) {
                    // Show warning
                    if (!warningContainer.length) {
                        const message = $('<div id="file-size-warning" class="warning-box" style="margin-top: 10px;">' +
                            '<strong>Warning:</strong> File size limit cannot exceed storage limit.' +
                            '</div>');
                        fileSizeInput.parent().append(message);
                    }
                    return false;
                } else {
                    // Remove warning if exists
                    warningContainer.remove();
                    return true;
                }
            }
            
            // Validate on input change
            storageLimitInput.on('input', validateLimits);
            storageUnitSelect.on('change', validateLimits);
            fileSizeInput.on('input', validateLimits);
            fileSizeUnitSelect.on('change', validateLimits);
            
            // Initial validation
            validateLimits();
            
            // Form submission validation
            $('form').on('submit', function(e) {
                if (!validateLimits()) {
                    e.preventDefault();
                    alert('File size limit cannot exceed storage limit. Please adjust your values.');
                    return false;
                }
                return true;
            });
        }
        
        validateFileSizeLimit();
        
        // Display dynamic calculation of storage percentages
        function updateStorageDisplay() {
            const fileSizeInput = $('#id_max_file_size_value');
            const fileSizeUnit = $('#id_max_file_size_unit');
            const storageLimitInput = $('#id_storage_limit_value');
            const storageUnit = $('#id_storage_limit_unit');
            
            if (!fileSizeInput.length || !fileSizeUnit.length || 
                !storageLimitInput.length || !storageUnit.length) {
                return;
            }
            
            function calculatePercentage() {
                let fileSizeValue = parseFloat(fileSizeInput.val() || 0);
                let fileSizeUnitValue = fileSizeUnit.val();
                let storageLimitValue = parseFloat(storageLimitInput.val() || 0);
                let storageUnitValue = storageUnit.val();
                
                // Convert to common unit (bytes) for comparison
                let fileSizeBytes, storageBytes;
                
                if (fileSizeUnitValue === 'GB') {
                    fileSizeBytes = fileSizeValue * 1024 * 1024 * 1024;
                } else if (fileSizeUnitValue === 'MB') {
                    fileSizeBytes = fileSizeValue * 1024 * 1024;
                } else {
                    fileSizeBytes = fileSizeValue * 1024;
                }
                
                if (storageUnitValue === 'GB') {
                    storageBytes = storageLimitValue * 1024 * 1024 * 1024;
                } else {
                    storageBytes = storageLimitValue * 1024 * 1024;
                }
                
                if (storageBytes === 0) return 0;
                
                return (fileSizeBytes / storageBytes) * 100;
            }
            
            function updateUI() {
                const percentage = calculatePercentage();
                const percentageDisplay = $('#file-size-percentage');
                
                if (percentageDisplay.length) {
                    percentageDisplay.text(percentage.toFixed(1) + '%');
                    
                    // Update color based on percentage
                    if (percentage > 80) {
                        percentageDisplay.css('color', '#dc3545');
                    } else if (percentage > 50) {
                        percentageDisplay.css('color', '#ffc107');
                    } else {
                        percentageDisplay.css('color', '#28a745');
                    }
                }
            }
            
            // Update on input changes
            fileSizeInput.on('input', updateUI);
            fileSizeUnit.on('change', updateUI);
            storageLimitInput.on('input', updateUI);
            storageUnit.on('change', updateUI);
            
            // Initial update
            updateUI();
        }
        
        updateStorageDisplay();
    });
    
})(django.jQuery); 