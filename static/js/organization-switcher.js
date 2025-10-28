/**
 * Organization Switcher Common JavaScript
 * Handles organization switching functionality across all pages
 */

// Organization switcher handler
function handleOrganizationChange(event) {
    const selectedValue = event.detail.value;
    if (selectedValue) {
        // Redirect to set active profile URL
        window.location.href = `/set-active-profile/${selectedValue}/?next=${encodeURIComponent(window.location.pathname)}`;
    }
}

// Initialize organization switcher functionality
document.addEventListener('DOMContentLoaded', function() {
    // Listen for organization dropdown changes
    const organizationDropdown = document.querySelector('[data-dropdown-id="organizationDropdown"]');
    if (organizationDropdown) {
        organizationDropdown.addEventListener('dropdownChange', handleOrganizationChange);
    }
});
