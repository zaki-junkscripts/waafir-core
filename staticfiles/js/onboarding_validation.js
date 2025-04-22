/**
 * Onboarding form validation functions
 */

// Set max date for founded date to today
document.addEventListener('DOMContentLoaded', function() {
    const foundedDateInput = document.getElementById('founded_date');
    
    // Only apply if element exists on the page
    if (foundedDateInput) {
        const today = new Date().toISOString().split('T')[0];
        foundedDateInput.setAttribute('max', today);
    }
}); 