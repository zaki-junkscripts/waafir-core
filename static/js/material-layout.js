// Material UI Layout JavaScript
document.addEventListener('DOMContentLoaded', function() {
    const sidebarToggle = document.getElementById('sidebarToggle');
    const sidebar = document.getElementById('sidebar');
    const mainContent = document.querySelector('.main-content');
    
    // Create sidebar overlay for mobile (only if it doesn't exist)
    let sidebarOverlay = document.querySelector('.sidebar-overlay');
    if (!sidebarOverlay) {
        sidebarOverlay = document.createElement('div');
        sidebarOverlay.className = 'sidebar-overlay';
        document.body.appendChild(sidebarOverlay);
    }
    
    // Sidebar toggle functionality
    if (sidebarToggle) {
        sidebarToggle.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            toggleSidebar();
        });
        
        // Also handle click on the icon button inside the wrapper
        const iconButton = sidebarToggle.querySelector('.icon-button');
        if (iconButton) {
            iconButton.addEventListener('click', function(e) {
                e.preventDefault();
                e.stopPropagation();
                toggleSidebar();
            });
        }
    }
    
    // Close sidebar when clicking overlay
    sidebarOverlay.addEventListener('click', function() {
        closeSidebar();
    });
    
    // Close sidebar when clicking outside on mobile
    document.addEventListener('click', function(e) {
        if (window.innerWidth <= 1024) {
            const isToggleClick = sidebarToggle && (sidebarToggle.contains(e.target) || sidebarToggle === e.target);
            if (!sidebar.contains(e.target) && !isToggleClick) {
                closeSidebar();
            }
        }
    });
    
    // Handle window resize
    window.addEventListener('resize', function() {
        if (window.innerWidth > 1024) {
            // Desktop mode - ensure sidebar is open and body overflow is not restricted
            sidebar.classList.add('open');
            sidebarOverlay.classList.remove('active');
            document.body.style.overflow = '';
            // Restore collapsed state when switching to desktop
            const isCollapsed = localStorage.getItem('sidebarCollapsed') === 'true';
            if (isCollapsed) {
                collapseSidebar();
            } else {
                expandSidebar();
            }
        } else {
            closeSidebar();
            // Remove collapsed class on mobile
            sidebar.classList.remove('collapsed');
        }
    });
    
    // Initialize sidebar state based on screen size
    if (window.innerWidth <= 1024) {
        closeSidebar();
    } else {
        // On desktop, ensure sidebar is open but don't apply mobile overlay logic
        sidebar.classList.add('open');
        // Ensure body overflow is not restricted on desktop
        document.body.style.overflow = '';
        // Restore collapsed state from localStorage on desktop
        const isCollapsed = localStorage.getItem('sidebarCollapsed') === 'true';
        if (isCollapsed) {
            collapseSidebar();
        }
    }
    
    function toggleSidebar() {
        if (window.innerWidth <= 1024) {
            // Mobile behavior - show/hide sidebar
            if (sidebar.classList.contains('open')) {
                closeSidebar();
            } else {
                openSidebar();
            }
        } else {
            // Desktop behavior - collapse/expand sidebar
            if (sidebar.classList.contains('collapsed')) {
                expandSidebar();
            } else {
                collapseSidebar();
            }
        }
    }
    
    function openSidebar() {
        sidebar.classList.add('open');
        // Only apply overlay and body overflow on mobile
        if (window.innerWidth <= 1024) {
            sidebarOverlay.classList.add('active');
            document.body.style.overflow = 'hidden';
        }
    }
    
    function closeSidebar() {
        sidebar.classList.remove('open');
        sidebarOverlay.classList.remove('active');
        // Always restore body overflow when closing sidebar
        document.body.style.overflow = '';
    }
    
    function collapseSidebar() {
        sidebar.classList.add('collapsed');
        // Store collapsed state in localStorage
        localStorage.setItem('sidebarCollapsed', 'true');
    }
    
    function expandSidebar() {
        sidebar.classList.remove('collapsed');
        // Store expanded state in localStorage
        localStorage.setItem('sidebarCollapsed', 'false');
    }
    
    // Add active state to navigation items
    const navLinks = document.querySelectorAll('.nav-link');
    const currentPath = window.location.pathname;
    
    navLinks.forEach(link => {
        if (link.getAttribute('href') === currentPath) {
            link.closest('.nav-item').classList.add('active');
        }
    });
    
    // Add smooth scrolling to page content
    const pageContent = document.querySelector('.page-content');
    if (pageContent) {
        pageContent.style.scrollBehavior = 'smooth';
    }
    
    // Add loading animation to page content
    const contentElements = document.querySelectorAll('.welcome-section, .card, .widget');
    contentElements.forEach((element, index) => {
        element.style.animationDelay = `${index * 0.1}s`;
        element.classList.add('fade-in');
    });
    
    // Search functionality
    const searchInput = document.querySelector('.search-input');
    if (searchInput) {
        searchInput.addEventListener('input', function(e) {
            const query = e.target.value.toLowerCase();
            // Add search functionality here
            console.log('Searching for:', query);
        });
    }
    
    // Notification button functionality
    const notificationBtn = document.querySelector('.notification-btn');
    if (notificationBtn) {
        notificationBtn.addEventListener('click', function() {
            // Add notification functionality here
            console.log('Notifications clicked');
        });
    }
    
    // Profile dropdown functionality
    const userProfile = document.querySelector('.user-profile');
    if (userProfile) {
        userProfile.addEventListener('click', function() {
            // Add profile dropdown functionality here
            console.log('Profile clicked');
        });
    }
    
    // Add ripple effect to buttons
    const buttons = document.querySelectorAll('button, .nav-link, .user-profile');
    buttons.forEach(button => {
        button.addEventListener('click', function(e) {
            const ripple = document.createElement('span');
            const rect = this.getBoundingClientRect();
            const size = Math.max(rect.width, rect.height);
            const x = e.clientX - rect.left - size / 2;
            const y = e.clientY - rect.top - size / 2;
            
            ripple.style.width = ripple.style.height = size + 'px';
            ripple.style.left = x + 'px';
            ripple.style.top = y + 'px';
            ripple.classList.add('ripple');
            
            this.appendChild(ripple);
            
            setTimeout(() => {
                ripple.remove();
            }, 600);
        });
    });
    
    // Add CSS for ripple effect
    const style = document.createElement('style');
    style.textContent = `
        .ripple {
            position: absolute;
            border-radius: 50%;
            background: rgba(255, 255, 255, 0.3);
            transform: scale(0);
            animation: ripple-animation 0.6s linear;
            pointer-events: none;
        }
        
        @keyframes ripple-animation {
            to {
                transform: scale(4);
                opacity: 0;
            }
        }
        
        button, .nav-link, .user-profile {
            position: relative;
            overflow: hidden;
        }
    `;
    document.head.appendChild(style);
    
    // Add keyboard navigation support
    document.addEventListener('keydown', function(e) {
        // ESC key closes sidebar on mobile
        if (e.key === 'Escape' && window.innerWidth <= 1024) {
            closeSidebar();
        }
        
        // Ctrl/Cmd + K opens search
        if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
            e.preventDefault();
            const searchInput = document.querySelector('.search-input');
            if (searchInput) {
                searchInput.focus();
            }
        }
    });
    
    // Add focus management for accessibility
    const focusableElements = 'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])';
    
    function trapFocus(element) {
        const focusableContent = element.querySelectorAll(focusableElements);
        const firstFocusableElement = focusableContent[0];
        const lastFocusableElement = focusableContent[focusableContent.length - 1];
        
        element.addEventListener('keydown', function(e) {
            if (e.key === 'Tab') {
                if (e.shiftKey) {
                    if (document.activeElement === firstFocusableElement) {
                        lastFocusableElement.focus();
                        e.preventDefault();
                    }
                } else {
                    if (document.activeElement === lastFocusableElement) {
                        firstFocusableElement.focus();
                        e.preventDefault();
                    }
                }
            }
        });
    }
    
    // Apply focus trap to sidebar when open on mobile
    if (window.innerWidth <= 1024) {
        trapFocus(sidebar);
    }
    
    // Add performance optimization
    let resizeTimeout;
    window.addEventListener('resize', function() {
        clearTimeout(resizeTimeout);
        resizeTimeout = setTimeout(function() {
            // Debounced resize handling
            if (window.innerWidth > 1024) {
                // Desktop mode - ensure sidebar is open and body overflow is not restricted
                sidebar.classList.add('open');
                sidebarOverlay.classList.remove('active');
                document.body.style.overflow = '';
            } else {
                closeSidebar();
            }
        }, 250);
    });
    
    // Add intersection observer for animations
    const observerOptions = {
        threshold: 0.1,
        rootMargin: '0px 0px -50px 0px'
    };
    
    const observer = new IntersectionObserver(function(entries) {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('fade-in');
            }
        });
    }, observerOptions);
    
    // Observe elements for animation
    const animatedElements = document.querySelectorAll('.card, .widget, .welcome-section');
    animatedElements.forEach(el => observer.observe(el));
    
    
    // Initialize dropdown components
    initializeDropdowns();
    
    console.log('Material UI Layout initialized successfully');
});

// Dropdown Component Functionality
function initializeDropdowns() {
    const dropdowns = document.querySelectorAll('.dropdown-container');
    
    dropdowns.forEach(dropdown => {
        const dropdownId = dropdown.dataset.dropdownId;
        const trigger = dropdown.querySelector('.dropdown-trigger');
        const menu = dropdown.querySelector('.dropdown-menu');
        const options = dropdown.querySelectorAll('.dropdown-option');
        const searchInput = dropdown.querySelector('.dropdown-search-input');
        const hiddenInput = dropdown.querySelector('.dropdown-hidden-input');
        const isMultiple = dropdown.dataset.multiple === 'true';
        const isSearchable = dropdown.dataset.searchable === 'true';
        const isDisabled = dropdown.dataset.disabled === 'true';
        
        if (isDisabled) {
            return;
        }
        
        let selectedValues = [];
        let filteredOptions = Array.from(options);
        
        // Initialize selected values
        const selectedOption = dropdown.querySelector('.dropdown-option.selected');
        if (selectedOption) {
            if (isMultiple) {
                const checkedBoxes = dropdown.querySelectorAll('input[type="checkbox"]:checked');
                selectedValues = Array.from(checkedBoxes).map(cb => cb.closest('.dropdown-option').dataset.value);
            } else {
                selectedValues = [selectedOption.dataset.value];
            }
        }
        
        // Trigger click handler
        trigger.addEventListener('click', function(e) {
            e.stopPropagation();
            toggleDropdown(dropdown);
        });
        
        // Keyboard navigation
        trigger.addEventListener('keydown', function(e) {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                toggleDropdown(dropdown);
            } else if (e.key === 'Escape') {
                closeDropdown(dropdown);
            } else if (e.key === 'ArrowDown') {
                e.preventDefault();
                openDropdown(dropdown);
                focusFirstOption(dropdown);
            }
        });
        
        // Option click handlers
        options.forEach(option => {
            option.addEventListener('click', function(e) {
                e.stopPropagation();
                if (option.classList.contains('disabled')) return;
                
                const value = option.dataset.value;
                
                if (isMultiple) {
                    const checkbox = option.querySelector('input[type="checkbox"]');
                    if (checkbox.checked) {
                        checkbox.checked = false;
                        selectedValues = selectedValues.filter(v => v !== value);
                        option.classList.remove('selected');
                    } else {
                        checkbox.checked = true;
                        selectedValues.push(value);
                        option.classList.add('selected');
                    }
                } else {
                    // Single selection
                    options.forEach(opt => opt.classList.remove('selected'));
                    option.classList.add('selected');
                    selectedValues = [value];
                    updateTriggerText(dropdown, option);
                    updateHiddenInput(dropdown, value);
                    closeDropdown(dropdown);
                    
                    // Call custom change handler if provided
                    const onChange = dropdown.dataset.onChange;
                    if (onChange && window[onChange]) {
                        window[onChange](value, option.dataset.text, dropdown);
                    }
                }
            });
            
            // Keyboard navigation for options
            option.addEventListener('keydown', function(e) {
                if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    option.click();
                } else if (e.key === 'ArrowDown') {
                    e.preventDefault();
                    focusNextOption(dropdown, option);
                } else if (e.key === 'ArrowUp') {
                    e.preventDefault();
                    focusPreviousOption(dropdown, option);
                } else if (e.key === 'Escape') {
                    closeDropdown(dropdown);
                    trigger.focus();
                }
            });
        });
        
        // Search functionality
        if (isSearchable && searchInput) {
            const searchClear = dropdown.querySelector('.dropdown-search-clear');
            
            searchInput.addEventListener('input', function(e) {
                const query = e.target.value.toLowerCase();
                filterOptions(dropdown, query);
                
                // Show/hide clear button
                if (query.length > 0) {
                    searchClear.style.display = 'block';
                } else {
                    searchClear.style.display = 'none';
                }
            });
            
            searchClear.addEventListener('click', function() {
                searchInput.value = '';
                searchClear.style.display = 'none';
                filterOptions(dropdown, '');
                searchInput.focus();
            });
            
            searchInput.addEventListener('keydown', function(e) {
                if (e.key === 'ArrowDown') {
                    e.preventDefault();
                    focusFirstOption(dropdown);
                } else if (e.key === 'Escape') {
                    closeDropdown(dropdown);
                    trigger.focus();
                }
            });
        }
        
        // Multiple selection actions
        if (isMultiple) {
            const applyBtn = dropdown.querySelector('[data-action="apply"]');
            const clearBtn = dropdown.querySelector('[data-action="clear"]');
            
            if (applyBtn) {
                applyBtn.addEventListener('click', function() {
                    updateMultipleSelection(dropdown);
                    closeDropdown(dropdown);
                });
            }
            
            if (clearBtn) {
                clearBtn.addEventListener('click', function() {
                    clearMultipleSelection(dropdown);
                });
            }
        }
    });
    
    // Close dropdowns when clicking outside
    document.addEventListener('click', function(e) {
        if (!e.target.closest('.dropdown-container')) {
            closeAllDropdowns();
        }
    });
    
    // Close dropdowns on escape key
    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape') {
            closeAllDropdowns();
        }
    });
}

function toggleDropdown(dropdown) {
    const isOpen = dropdown.querySelector('.dropdown-menu').classList.contains('open');
    if (isOpen) {
        closeDropdown(dropdown);
    } else {
        openDropdown(dropdown);
    }
}

function openDropdown(dropdown) {
    closeAllDropdowns();
    const trigger = dropdown.querySelector('.dropdown-trigger');
    const menu = dropdown.querySelector('.dropdown-menu');
    
    trigger.classList.add('open');
    menu.classList.add('open');
    trigger.setAttribute('aria-expanded', 'true');
    
    // Focus search input if available
    const searchInput = dropdown.querySelector('.dropdown-search-input');
    if (searchInput) {
        setTimeout(() => searchInput.focus(), 100);
    }
}

function closeDropdown(dropdown) {
    const trigger = dropdown.querySelector('.dropdown-trigger');
    const menu = dropdown.querySelector('.dropdown-menu');
    
    trigger.classList.remove('open');
    menu.classList.remove('open');
    trigger.setAttribute('aria-expanded', 'false');
}

function closeAllDropdowns() {
    const openDropdowns = document.querySelectorAll('.dropdown-menu.open');
    openDropdowns.forEach(menu => {
        const dropdown = menu.closest('.dropdown-container');
        closeDropdown(dropdown);
    });
}

function updateTriggerText(dropdown, selectedOption) {
    const triggerText = dropdown.querySelector('.dropdown-selected-text');
    const triggerDescription = dropdown.querySelector('.dropdown-selected-description');
    const optionText = selectedOption.querySelector('.option-text');
    const optionDescription = selectedOption.querySelector('.option-description');
    const optionIcon = selectedOption.querySelector('.option-icon');
    
    // Clear existing content
    triggerText.innerHTML = '';
    
    // Add icon if present
    if (optionIcon) {
        const iconClone = optionIcon.cloneNode(true);
        iconClone.classList.add('option-icon');
        triggerText.appendChild(iconClone);
    }
    
    // Add text
    triggerText.appendChild(document.createTextNode(optionText.textContent));
    
    // Add description if present
    if (optionDescription && triggerDescription) {
        triggerDescription.textContent = optionDescription.textContent;
    }
}

function updateHiddenInput(dropdown, value) {
    const hiddenInput = dropdown.querySelector('.dropdown-hidden-input');
    if (hiddenInput) {
        hiddenInput.value = value;
    }
}

function filterOptions(dropdown, query) {
    const options = dropdown.querySelectorAll('.dropdown-option');
    const optionsContainer = dropdown.querySelector('.dropdown-options');
    
    let hasVisibleOptions = false;
    
    options.forEach(option => {
        const text = option.dataset.text.toLowerCase();
        const description = option.querySelector('.option-description');
        const descriptionText = description ? description.textContent.toLowerCase() : '';
        
        if (text.includes(query) || descriptionText.includes(query)) {
            option.style.display = 'flex';
            hasVisibleOptions = true;
        } else {
            option.style.display = 'none';
        }
    });
    
    // Show/hide empty state
    const emptyState = dropdown.querySelector('.dropdown-empty');
    if (emptyState) {
        emptyState.style.display = hasVisibleOptions ? 'none' : 'flex';
    }
}

function focusFirstOption(dropdown) {
    const visibleOptions = dropdown.querySelectorAll('.dropdown-option[style*="flex"], .dropdown-option:not([style*="none"])');
    if (visibleOptions.length > 0) {
        visibleOptions[0].focus();
    }
}

function focusNextOption(dropdown, currentOption) {
    const visibleOptions = Array.from(dropdown.querySelectorAll('.dropdown-option[style*="flex"], .dropdown-option:not([style*="none"])'));
    const currentIndex = visibleOptions.indexOf(currentOption);
    const nextIndex = (currentIndex + 1) % visibleOptions.length;
    visibleOptions[nextIndex].focus();
}

function focusPreviousOption(dropdown, currentOption) {
    const visibleOptions = Array.from(dropdown.querySelectorAll('.dropdown-option[style*="flex"], .dropdown-option:not([style*="none"])'));
    const currentIndex = visibleOptions.indexOf(currentOption);
    const prevIndex = currentIndex === 0 ? visibleOptions.length - 1 : currentIndex - 1;
    visibleOptions[prevIndex].focus();
}

function updateMultipleSelection(dropdown) {
    const selectedOptions = dropdown.querySelectorAll('.dropdown-option.selected');
    const selectedValues = Array.from(selectedOptions).map(opt => opt.dataset.value);
    const selectedTexts = Array.from(selectedOptions).map(opt => opt.dataset.text);
    
    // Update trigger text
    const triggerText = dropdown.querySelector('.dropdown-selected-text');
    if (selectedValues.length === 0) {
        triggerText.textContent = dropdown.querySelector('.dropdown-trigger').getAttribute('aria-label') || 'Select options';
    } else if (selectedValues.length === 1) {
        triggerText.textContent = selectedTexts[0];
    } else {
        triggerText.textContent = `${selectedValues.length} items selected`;
    }
    
    // Update hidden input
    const hiddenInput = dropdown.querySelector('.dropdown-hidden-input');
    if (hiddenInput) {
        hiddenInput.value = selectedValues.join(',');
    }
    
    // Call custom change handler if provided
    const onChange = dropdown.dataset.onChange;
    if (onChange && window[onChange]) {
        window[onChange](selectedValues, selectedTexts, dropdown);
    }
}

function clearMultipleSelection(dropdown) {
    const checkboxes = dropdown.querySelectorAll('input[type="checkbox"]');
    const options = dropdown.querySelectorAll('.dropdown-option');
    
    checkboxes.forEach(checkbox => {
        checkbox.checked = false;
    });
    
    options.forEach(option => {
        option.classList.remove('selected');
    });
    
    // Update trigger text
    const triggerText = dropdown.querySelector('.dropdown-selected-text');
    triggerText.textContent = dropdown.querySelector('.dropdown-trigger').getAttribute('aria-label') || 'Select options';
    
    // Update hidden input
    const hiddenInput = dropdown.querySelector('.dropdown-hidden-input');
    if (hiddenInput) {
        hiddenInput.value = '';
    }
}

// Public API for programmatic control
window.DropdownAPI = {
    open: function(dropdownId) {
        const dropdown = document.querySelector(`[data-dropdown-id="${dropdownId}"]`);
        if (dropdown) {
            openDropdown(dropdown);
        }
    },
    
    close: function(dropdownId) {
        const dropdown = document.querySelector(`[data-dropdown-id="${dropdownId}"]`);
        if (dropdown) {
            closeDropdown(dropdown);
        }
    },
    
    setValue: function(dropdownId, value) {
        const dropdown = document.querySelector(`[data-dropdown-id="${dropdownId}"]`);
        if (dropdown) {
            const option = dropdown.querySelector(`[data-value="${value}"]`);
            if (option) {
                option.click();
            }
        }
    },
    
    getValue: function(dropdownId) {
        const dropdown = document.querySelector(`[data-dropdown-id="${dropdownId}"]`);
        if (dropdown) {
            const hiddenInput = dropdown.querySelector('.dropdown-hidden-input');
            return hiddenInput ? hiddenInput.value : '';
        }
        return '';
    },
    
    disable: function(dropdownId) {
        const dropdown = document.querySelector(`[data-dropdown-id="${dropdownId}"]`);
        if (dropdown) {
            dropdown.dataset.disabled = 'true';
            dropdown.querySelector('.dropdown-trigger').style.pointerEvents = 'none';
        }
    },
    
    enable: function(dropdownId) {
        const dropdown = document.querySelector(`[data-dropdown-id="${dropdownId}"]`);
        if (dropdown) {
            dropdown.dataset.disabled = 'false';
            dropdown.querySelector('.dropdown-trigger').style.pointerEvents = 'auto';
        }
    }
};

// Organization switching handler
function handleOrganizationChange(value, text, dropdown) {
    // Show loading state
    const selectedText = dropdown.querySelector('.dropdown-selected-text');
    const originalText = selectedText.textContent;
    selectedText.textContent = 'Switching...';
    
    // Make request to switch organization
    const url = `/set-active-profile/${value}/`;
    
    fetch(url, {
        method: 'GET',
        headers: {
            'X-Requested-With': 'XMLHttpRequest',
        },
        credentials: 'same-origin'
    })
    .then(response => {
        if (response.ok) {
            // Reload the page to reflect the new organization
            window.location.reload();
        } else {
            // Reset the dropdown text on error
            selectedText.textContent = originalText;
            console.error('Failed to switch organization');
            // Could add a toast notification here
        }
    })
    .catch(error => {
        // Reset the dropdown text on error
        selectedText.textContent = originalText;
        console.error('Error switching organization:', error);
        // Could add a toast notification here
    });
}
