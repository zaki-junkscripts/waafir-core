// Initialize bulk selection functionality
function initializeBulkSelection() {
    const selectAllCheckbox = document.getElementById('select-all');
    const itemCheckboxes = document.querySelectorAll('.item-checkbox');
    const bulkActionsToolbar = document.getElementById('bulk-actions-toolbar');
    const selectedCountSpan = document.querySelector('.selected-count');
    const actionButtons = document.querySelectorAll('.btn-group button');

    // Clear existing event listeners to prevent duplicates
    if (selectAllCheckbox) {
        selectAllCheckbox.replaceWith(selectAllCheckbox.cloneNode(true));
        const newSelectAllCheckbox = document.getElementById('select-all');
        
        // Select all functionality
        newSelectAllCheckbox.addEventListener('change', function() {
            const isChecked = this.checked;
            const currentItemCheckboxes = document.querySelectorAll('.item-checkbox');
            currentItemCheckboxes.forEach(checkbox => {
                checkbox.checked = isChecked;
            });
            updateBulkActionsToolbar();
        });
    }

    // Individual checkbox functionality - remove old listeners and add new ones
    itemCheckboxes.forEach(checkbox => {
        const newCheckbox = checkbox.cloneNode(true);
        checkbox.parentNode.replaceChild(newCheckbox, checkbox);
        
        newCheckbox.addEventListener('change', function() {
            updateBulkActionsToolbar();
            
            // Update select all checkbox
            const currentItemCheckboxes = document.querySelectorAll('.item-checkbox');
            const currentSelectAllCheckbox = document.getElementById('select-all');
            if (currentSelectAllCheckbox) {
                const allChecked = Array.from(currentItemCheckboxes).every(cb => cb.checked);
                const someChecked = Array.from(currentItemCheckboxes).some(cb => cb.checked);
                currentSelectAllCheckbox.checked = allChecked;
                currentSelectAllCheckbox.indeterminate = someChecked && !allChecked;
            }
        });
    });

    function updateBulkActionsToolbar() {
        const selectedCount = document.querySelectorAll('.item-checkbox:checked').length;
        const currentBulkActionsToolbar = document.getElementById('bulk-actions-toolbar');
        const currentSelectedCountSpan = document.querySelector('.selected-count');
        const currentActionButtons = document.querySelectorAll('.btn-group button');
        
        if (selectedCount > 0) {
            if (currentBulkActionsToolbar) {
                currentBulkActionsToolbar.classList.remove('d-none');
            }
            if (currentSelectedCountSpan) {
                currentSelectedCountSpan.textContent = selectedCount;
            }
            // Disable individual action buttons when in multi-select mode
            currentActionButtons.forEach(btn => {
                btn.style.pointerEvents = 'none';
                btn.style.opacity = '0.3';
                btn.style.filter = 'grayscale(100%)';
                btn.style.cursor = 'not-allowed';
            });
        } else {
            if (currentBulkActionsToolbar) {
                currentBulkActionsToolbar.classList.add('d-none');
            }
            // Enable individual action buttons when not in multi-select mode
            currentActionButtons.forEach(btn => {
                btn.style.pointerEvents = 'auto';
                btn.style.opacity = '1';
                btn.style.filter = 'none';
                btn.style.cursor = 'pointer';
            });
        }
    }

    // Make updateBulkActionsToolbar globally accessible
    window.updateBulkActionsToolbar = updateBulkActionsToolbar;

    // Disable favorite functionality for folders
    const folderRows = document.querySelectorAll('tr:has(.folder-icon)');
    folderRows.forEach(row => {
        const checkbox = row.querySelector('.item-checkbox');
        if (checkbox) {
            checkbox.dataset.isFavorite = 'false';
            // Remove favorite-related data attributes and classes if they exist
            checkbox.removeAttribute('data-favorite-id');
            checkbox.closest('tr').classList.remove('is-favorite');
        }
    });
}

// Initialize file row click handlers
function initializeFileRowHandlers() {
    // File row click handler - open file in new tab when clicking on row
    document.querySelectorAll('.file-row').forEach(row => {
        row.addEventListener('click', function(e) {
            // Don't open if clicking on checkbox, action buttons, or their children
            if (e.target.closest('.item-checkbox') || 
                e.target.closest('.btn-group') || 
                e.target.closest('button') ||
                e.target.closest('input')) {
                return;
            }
            
            const url = this.getAttribute('data-preview-url');
            if (url) {
                window.open(url, '_blank');
            }
        });
    });

    // Folder row click handler - navigate to folder
    document.querySelectorAll('.is-folder-row').forEach(row => {
        row.addEventListener('click', function(e) {
            // Don't navigate if clicking on checkbox or action buttons
            if (e.target.closest('.item-checkbox') || 
                e.target.closest('.btn-group') ||
                e.target.closest('button') ||
                e.target.closest('input')) {
                return;
            }
            
            const folderId = this.getAttribute('data-folder-id');
            if (folderId && typeof window.navigateFolderFromTable === 'function') {
                window.navigateFolderFromTable(folderId);
            }
        });
    });
}

// Handle bulk selection
document.addEventListener('DOMContentLoaded', function() {
    // Initialize individual delete/archive triggers
    initializeDeleteTriggers();
    
    // Initialize bulk selection
    initializeBulkSelection();
    
    // Initialize file row click handlers
    initializeFileRowHandlers();

    // COMMENTED OUT - Summary feature not yet implemented
    // attachSummaryTooltips();
});

// Initialize delete triggers for individual items
function initializeDeleteTriggers() {
    const deleteTriggers = document.querySelectorAll('.delete-trigger');
    deleteTriggers.forEach(trigger => {
        trigger.addEventListener('click', function(e) {
            e.preventDefault();
            const itemId = this.dataset.itemId;
            if (itemId) {
                showDeleteConfirmation(itemId);
            }
        });
    });
}

// Make functions globally accessible for dynamic content
window.initializeDeleteTriggers = initializeDeleteTriggers;
window.initializeBulkSelection = initializeBulkSelection;

// Function to reinitialize all event handlers (useful for dynamic content)
function reinitializeEventHandlers() {
    initializeDeleteTriggers();
    initializeBulkSelection();
    initializeFileRowHandlers();
}

// Make reinitialize function globally accessible
window.reinitializeFileListEventHandlers = reinitializeEventHandlers;
window.initializeFileRowHandlers = initializeFileRowHandlers;

// ===== AI Additions =====
// COMMENTED OUT - Summary feature not yet implemented
// function attachSummaryTooltips() {
//     const nodes = document.querySelectorAll('.file-name[data-doc-id]');
//     nodes.forEach(function(node) {
//         node.addEventListener('mouseenter', function handler() {
//             const id = node.getAttribute('data-doc-id');
//             if (!id || node.getAttribute('data-summary-loaded')) return;
//             fetch('/api/documents/' + id + '/summary/', { credentials: 'same-origin' })
//                 .then(r => r.json())
//                 .then(json => {
//                     const summary = json.summary || '';
//                     if (summary) {
//                         node.setAttribute('title', summary);
//                         node.setAttribute('data-bs-toggle', 'tooltip');
//                         try { new bootstrap.Tooltip(node); } catch(e) {}
//                     }
//                     node.setAttribute('data-summary-loaded', '1');
//                 })
//                 .catch(function() { node.setAttribute('data-summary-loaded', '1'); });
//         });
//     });
// }

function showTextModal(title, text) {
    const id = 'waafirTextModal';
    let el = document.getElementById(id);
    if (!el) {
        el = document.createElement('div');
        el.id = id;
        el.className = 'modal fade';
        el.innerHTML = '\n<div class="modal-dialog modal-lg">\n  <div class="modal-content">\n    <div class="modal-header">\n      <h5 class="modal-title"></h5>\n      <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>\n    </div>\n    <div class="modal-body"><pre style="white-space: pre-wrap; font-family: inherit;"></pre></div>\n  </div>\n</div>';
        document.body.appendChild(el);
    }
    el.querySelector('.modal-title').innerText = title || '';
    el.querySelector('.modal-body pre').innerText = text || '';
    try { new bootstrap.Modal(el).show(); } catch(e) {}
}

// Individual delete/archive functionality
function showDeleteConfirmation(itemId) {
    // Try to use the global function first (from main.js)
    if (typeof window.showDeleteConfirmation === 'function') {
        window.showDeleteConfirmation(itemId);
        return;
    }
    
    // Fallback implementation
    if (confirm('Are you sure you want to archive this item?')) {
        archiveItem(itemId);
    }
}

// Fallback archive function
function archiveItem(itemId) {
    fetch(`/dataroom/document/${itemId}/delete/`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCookie('csrftoken')
        },
        body: JSON.stringify({
            confirmed: true
        })
    })
    .then(response => {
        if (!response.ok) {
            throw new Error('Network response was not ok');
        }
        return response.json();
    })
    .then(data => {
        if (data.success) {
            showNotification('Item archived successfully!', 'success');
            // Reload the page to refresh the file list
            window.location.reload();
        } else {
            showNotification(data.error || 'Failed to archive item', 'error');
        }
    })
    .catch(error => {
        console.error('Error:', error);
        showNotification('Failed to archive item', 'error');
    });
}

// Sorting functionality
let currentSort = { column: null, direction: 'asc' };

function sortTable(column, event) {
    // Prevent default link behavior
    if (event) {
        event.preventDefault();
    }

    const table = document.querySelector('.file-list-table');
    const tbody = table.querySelector('tbody');
    const rows = Array.from(tbody.querySelectorAll('tr'));

    // Update sort direction
    if (currentSort.column === column) {
        currentSort.direction = currentSort.direction === 'asc' ? 'desc' : 'asc';
    } else {
        currentSort.column = column;
        currentSort.direction = 'asc';
    }

    // Sort rows
    rows.sort((a, b) => {
        let aValue, bValue;
        
        switch (column) {
            case 'name':
                aValue = a.querySelector('.fw-medium.text-dark').textContent;
                bValue = b.querySelector('.fw-medium.text-dark').textContent;
                break;
            case 'size':
                aValue = parseFileSize(a.querySelectorAll('td')[2].textContent);
                bValue = parseFileSize(b.querySelectorAll('td')[2].textContent);
                break;
            case 'version':
                // Get version number from the version column (4th column, index 3)
                const aVersionText = a.querySelectorAll('td')[3].textContent.trim();
                const bVersionText = b.querySelectorAll('td')[3].textContent.trim();
                
                // Extract version numbers (handle "v1", "v2", etc. and "-" for folders)
                aValue = aVersionText === '-' ? -1 : parseInt(aVersionText.replace('v', '')) || 0;
                bValue = bVersionText === '-' ? -1 : parseInt(bVersionText.replace('v', '')) || 0;
                break;
            case 'modified':
                aValue = a.querySelector('[title]').getAttribute('title');
                bValue = b.querySelector('[title]').getAttribute('title');
                break;
        }

        if (currentSort.direction === 'asc') {
            return aValue > bValue ? 1 : -1;
        } else {
            return aValue < bValue ? 1 : -1;
        }
    });

    // Reorder rows in the DOM
    rows.forEach(row => tbody.appendChild(row));

    // Update sort indicators
    updateSortIndicators(column);
}

function parseFileSize(sizeStr) {
    const sizes = {'B': 1, 'KB': 1024, 'MB': 1024*1024, 'GB': 1024*1024*1024};
    const matches = sizeStr.match(/^(\d+\.?\d*)\s*(B|KB|MB|GB)$/);
    if (!matches) return 0;
    return parseFloat(matches[1]) * sizes[matches[2]];
}

function updateSortIndicators(activeColumn) {
    const headers = document.querySelectorAll('th a');
    headers.forEach(header => {
        const icon = header.querySelector('i');
        if (header.onclick.toString().includes(activeColumn)) {
            icon.className = `bi bi-arrow-${currentSort.direction === 'asc' ? 'down' : 'up'}`;
        } else {
            icon.className = 'bi bi-arrow-down-up';
        }
    });
}

// Bulk archive functionality
function bulkArchive() {
    const selectedIds = Array.from(document.querySelectorAll('.item-checkbox:checked'))
        .map(checkbox => checkbox.dataset.id);
    
    if (selectedIds.length === 0) return;

    // Update the count in the modal
    document.getElementById('bulk-archive-count').textContent = selectedIds.length;
    
    // Show the modal
    const modal = new bootstrap.Modal(document.getElementById('bulk-archive-modal'));
    modal.show();
    
    // Handle confirmation
    document.getElementById('confirm-bulk-archive').onclick = function() {
        // Send archive request to server
        fetch('/dataroom/bulk-archive/', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCookie('csrftoken')
            },
            body: JSON.stringify({
                document_ids: selectedIds
            })
        })
        .then(response => {
            if (!response.ok) {
                throw new Error('Network response was not ok');
            }
            return response.json();
        })
        .then(data => {
            if (data.success) {
                // Show success notification
                showNotification(`${selectedIds.length} item(s) archived successfully`, 'success');
                
                // Hide modal and cleanup backdrop
                modal.hide();
                setTimeout(() => {
                    $('.modal-backdrop').remove();
                    $('body').removeClass('modal-open').css('overflow', '').css('padding-right', '');
                }, 100);
                
                // Clear selections and hide bulk toolbar
                document.querySelectorAll('.item-checkbox:checked').forEach(cb => cb.checked = false);
                document.getElementById('select-all').checked = false;
                document.getElementById('bulk-actions-toolbar').classList.remove('active');
                document.getElementById('bulk-actions-toolbar').classList.add('d-none');
                
                // Refresh the document list without page reload
                if (typeof window.refreshDocumentList === 'function') {
                    window.refreshDocumentList();
                } else if (typeof window.loadDocuments === 'function') {
                    window.loadDocuments();
                } else {
                    // Fallback to page reload if refresh functions not available
                    window.location.reload();
                }
            } else {
                showNotification(data.error || 'Failed to archive selected items', 'error');
                modal.hide();
            }
        })
        .catch(error => {
            console.error('Error:', error);
            showNotification('Failed to archive selected items', 'error');
            modal.hide();
        });
    };
}

// Bulk favorite functionality
function bulkToggleFavorite() {
    const selectedCheckboxes = document.querySelectorAll('.item-checkbox:checked');
    const selectedIds = Array.from(selectedCheckboxes).map(checkbox => checkbox.dataset.id);
    
    if (selectedIds.length === 0) return;

    // Check if any folders are selected
    const hasSelectedFolders = Array.from(selectedCheckboxes).some(checkbox => {
        const row = checkbox.closest('tr');
        return row.querySelector('.folder-icon') !== null;
    });

    if (hasSelectedFolders) {
        showNotification('Folders cannot be marked as favorites. Please select only documents.', 'warning');
        return;
    }

    // Determine if we're adding or removing favorites based on majority
    const favoriteCount = Array.from(selectedCheckboxes)
        .filter(checkbox => checkbox.dataset.isFavorite === 'true').length;
    const shouldAddFavorite = favoriteCount <= selectedIds.length / 2;

    // Update modal text with natural sentence structure
    const itemText = selectedIds.length === 1 ? 'item' : 'items';
    const actionText = shouldAddFavorite 
        ? `add these ${selectedIds.length} ${itemText} to favorites` 
        : `remove these ${selectedIds.length} ${itemText} from favorites`;
    
    document.getElementById('favorite-action-text').textContent = actionText;
    
    const buttonText = document.getElementById('favorite-button-text');
    if (buttonText) {
        buttonText.textContent = shouldAddFavorite ? 'Add to Favorites' : 'Remove from Favorites';
    }
    
    // Show the modal
    const modal = new bootstrap.Modal(document.getElementById('bulk-favorite-modal'));
    modal.show();
    
    // Handle confirmation
    document.getElementById('confirm-bulk-favorite').onclick = function() {
        fetch('/dataroom/bulk-toggle-favorite/', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCookie('csrftoken')
            },
            body: JSON.stringify({
                document_ids: selectedIds,
                is_favorite: shouldAddFavorite
            })
        })
        .then(response => {
            if (!response.ok) {
                throw new Error('Network response was not ok');
            }
            return response.json();
        })
        .then(data => {
            if (data.success) {
                // Show success notification
                const action = shouldAddFavorite ? 'added to' : 'removed from';
                showNotification(`${selectedIds.length} item(s) ${action} favorites`, 'success');
                
                // Hide modal and cleanup backdrop
                modal.hide();
                setTimeout(() => {
                    $('.modal-backdrop').remove();
                    $('body').removeClass('modal-open').css('overflow', '').css('padding-right', '');
                }, 100);
                
                // Clear selections and hide bulk toolbar
                document.querySelectorAll('.item-checkbox:checked').forEach(cb => cb.checked = false);
                document.getElementById('select-all').checked = false;
                document.getElementById('bulk-actions-toolbar').classList.remove('active');
                document.getElementById('bulk-actions-toolbar').classList.add('d-none');
                
                // Refresh the document list without page reload
                if (typeof window.refreshDocumentList === 'function') {
                    window.refreshDocumentList();
                } else if (typeof window.loadDocuments === 'function') {
                    window.loadDocuments();
                } else {
                    // Fallback to page reload if refresh functions not available
                    window.location.reload();
                }
            } else {
                showNotification(data.error || 'Failed to update favorites', 'error');
                modal.hide();
            }
        })
        .catch(error => {
            console.error('Error:', error);
            showNotification('Failed to update favorites', 'error');
            modal.hide();
        });
    };
}
