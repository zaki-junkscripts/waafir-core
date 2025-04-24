/**
 * Onboarding form validation functions
 */

document.addEventListener('DOMContentLoaded', function() {
    const foundedDateInput = document.getElementById('founded_date');
    
    if (foundedDateInput) {
        // Set max attribute to today
        const today = new Date().toISOString().split('T')[0];
        foundedDateInput.setAttribute('max', today);
        
        // Immediately validate any existing value
        if (foundedDateInput.value) {
            validateDate(foundedDateInput);
        }
        
        // Use direct input event instead of change (works better across browsers)
        foundedDateInput.addEventListener('input', function() {
            validateDate(this);
        });
        
        // For browsers that don't respect the max attribute
        foundedDateInput.addEventListener('blur', function() {
            validateDate(this);
        });
        
        // Add form submission validation
        const form = document.querySelector('form');
        if (form) {
            form.addEventListener('submit', function(event) {
                // Revalidate the date on form submission
                if (foundedDateInput.value && !validateDate(foundedDateInput)) {
                    event.preventDefault();
                }
            });
        }
    }
});

// Function to validate date is not in the future
function validateDate(dateInput) {
    if (!dateInput.value) return true;
    
    // Get current date and user selected date
    const currentDate = new Date();
    currentDate.setHours(0, 0, 0, 0);
    
    const selectedDate = new Date(dateInput.value);
    
    // Compare the dates
    if (selectedDate > currentDate) {
        // Show error
        dateInput.setCustomValidity('Founded date cannot be in the future');
        dateInput.reportValidity();
        
        // Visual feedback
        dateInput.classList.add('is-invalid');
        
        // Try to clear the invalid date
        const errorMessage = document.createElement('div');
        errorMessage.className = 'invalid-feedback';
        errorMessage.textContent = 'Founded date cannot be in the future';
        
        // Remove any existing error message
        const existingError = dateInput.parentNode.querySelector('.invalid-feedback');
        if (existingError) {
            existingError.remove();
        }
        
        // Add the error message
        dateInput.parentNode.appendChild(errorMessage);
        
        return false;
    } else {
        // Clear error
        dateInput.setCustomValidity('');
        dateInput.classList.remove('is-invalid');
        
        // Remove any existing error message
        const existingError = dateInput.parentNode.querySelector('.invalid-feedback');
        if (existingError) {
            existingError.remove();
        }
        
        return true;
    }
} 