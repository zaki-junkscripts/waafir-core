// Use Django's jQuery instance correctly with a self-executing function
(function($) {
    $(document).ready(function() {
        // Target the storage_limit field directly 
        var storageLimitField = $('#id_storage_limit');
        
        // Display current usage info next to the field
        if (storageLimitField.length) {
            console.log('Storage limit field found, value:', storageLimitField.val());
            
            // Check if the value is in bytes (large number) and convert to GB if needed
            var currentValue = parseFloat(storageLimitField.val());
            if (currentValue > 1000000) { // If value is very large, it's probably in bytes
                // Convert from bytes to GB
                var gbValue = (currentValue / (1024 * 1024 * 1024)).toFixed(2);
                console.log('Converting from bytes to GB:', currentValue, '->', gbValue);
                storageLimitField.val(gbValue);
            }
            
            // Add event listener to log changes and update display
            storageLimitField.on('change', function() {
                var newValue = $(this).val();
                console.log('Storage limit changed to:', newValue, 'GB');
                
                // Update the display limit in the UI
                $('#display-limit').text(newValue + ' GB');
            });
            
            // Look for the usage information from meta tags
            var currentUsage = $('meta[name="current-storage-usage"]').attr('content') || '0';
            var usagePercentage = $('meta[name="storage-usage-percentage"]').attr('content') || '0';
            
            // Create info element
            var infoText = 'Current usage: ' + currentUsage + ' GB (' + usagePercentage + '% of limit)';
            var infoElement = $('<div class="help text-info" style="color:#666; margin-top:5px;">' + infoText + '</div>');
            
            // Add after the field
            storageLimitField.parent().append(infoElement);
            
            // Format the input for better UX
            storageLimitField.attr('step', '0.1');
            storageLimitField.attr('min', '0.1');
            storageLimitField.attr('placeholder', 'Enter GB value');
            
            // Ensure the field displays as a number input with GB format
            storageLimitField.attr('type', 'number');
            
            // Initial UI update - make sure display-limit shows the same value as the input field
            if (storageLimitField.val()) {
                $('#display-limit').text(storageLimitField.val() + ' GB');
            }
        } else {
            console.log('Storage limit field NOT found!');
            // Log all form fields for debugging
            console.log('Form fields:', $('form input').map(function() { 
                return { id: this.id, name: this.name, value: this.value }; 
            }).get());
        }
    });
})(window.django && django.jQuery); 