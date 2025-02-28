window.addEventListener('load', function() {
    const container = document.getElementById('shareholders-container');
    const addButton = document.getElementById('add-shareholder');
    const template = document.getElementById('shareholder-template');
    
    // Initialize tooltip on the wrapper div
    const tooltipWrapper = addButton.parentElement;
    const tooltip = new bootstrap.Tooltip(tooltipWrapper, {
        trigger: 'manual'
    });

    // Initially disable the add button since no shareholder form exists
    addButton.disabled = true;

    // Show tooltip when hovering over disabled button
    tooltipWrapper.addEventListener('mouseenter', function() {
        if (addButton.disabled) {
            tooltip.show();
        }
    });

    tooltipWrapper.addEventListener('mouseleave', function() {
        tooltip.hide();
    });

    function validateCurrentShareholderForm() {
        // Get the last shareholder entry
        const lastEntry = container.querySelector('.shareholder-entry:last-child');
        if (!lastEntry) {
            // If no entries exist, enable the button to add first shareholder
            addButton.disabled = false;
            tooltip.hide();
            return;
        }

        // Check all required fields in the last entry
        const requiredFields = lastEntry.querySelectorAll('input[required]');
        let isValid = true;

        requiredFields.forEach(field => {
            if (field.type === 'file') {
                if (!field.files || field.files.length === 0) {
                    isValid = false;
                }
            } else {
                if (!field.value.trim()) {
                    isValid = false;
                }
            }
        });

        // Enable/disable add button based on validation
        addButton.disabled = !isValid;
        if (isValid) {
            tooltip.hide();
        }
    }

    function handleAddShareholder() {
        if (addButton.disabled) return;
        
        // Create a new shareholder entry
        const newEntry = template.content.firstElementChild.cloneNode(true);
        
        // Add remove functionality
        const removeButton = newEntry.querySelector('.remove-shareholder');
        removeButton.addEventListener('click', function() {
            newEntry.remove();
            validateCurrentShareholderForm();
        });

        // Add input event listeners to all required fields
        const inputs = newEntry.querySelectorAll('input[required]');
        inputs.forEach(input => {
            input.addEventListener('input', validateCurrentShareholderForm);
            input.addEventListener('change', validateCurrentShareholderForm); // For file inputs
        });
        
        // Add to container
        container.appendChild(newEntry);
        
        // Disable add button until new form is filled
        addButton.disabled = true;
    }

    // Add click handler for both enabled and disabled states
    addButton.addEventListener('click', handleAddShareholder);

    // Initial validation
    validateCurrentShareholderForm();
}); 