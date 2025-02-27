// Initialize all dropdowns when the DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    // Initialize all dropdowns
    var dropdowns = [].slice.call(document.querySelectorAll('[data-bs-toggle="dropdown"]'));
    dropdowns.map(function(dropdownToggle) {
        return new bootstrap.Dropdown(dropdownToggle);
    });
}); 