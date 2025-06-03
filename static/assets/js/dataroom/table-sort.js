// Table sorting functionality
function sortTable(column, event) {
    event.preventDefault();
    const table = event.target.closest('table');
    const tbody = table.querySelector('tbody');
    const rows = Array.from(tbody.querySelectorAll('tr'));
    const currentOrder = table.getAttribute('data-sort-order') || 'asc';
    const currentColumn = table.getAttribute('data-sort-column');
    
    // Toggle sort order if clicking the same column
    const newOrder = (currentColumn === column && currentOrder === 'asc') ? 'desc' : 'asc';
    
    // Update table attributes
    table.setAttribute('data-sort-order', newOrder);
    table.setAttribute('data-sort-column', column);
    
    // Sort the rows
    rows.sort((a, b) => {
        let aValue, bValue;
        
        switch(column) {
            case 'name':
                aValue = a.querySelector('td:first-child .fw-medium').textContent.trim().toLowerCase();
                bValue = b.querySelector('td:first-child .fw-medium').textContent.trim().toLowerCase();
                break;
            case 'size':
                // Extract size in bytes for comparison
                aValue = parseSizeToBytes(a.querySelector('td:nth-child(3)').textContent.trim());
                bValue = parseSizeToBytes(b.querySelector('td:nth-child(3)').textContent.trim());
                break;
            case 'modified':
                // Compare dates
                aValue = a.querySelector('td:nth-child(4) span').getAttribute('title');
                bValue = b.querySelector('td:nth-child(4) span').getAttribute('title');
                break;
            default:
                return 0;
        }
        
        if (newOrder === 'asc') {
            return aValue > bValue ? 1 : -1;
        } else {
            return aValue < bValue ? 1 : -1;
        }
    });
    
    // Re-append rows in new order
    rows.forEach(row => tbody.appendChild(row));
    
    // Update sort indicators
    updateSortIndicators(table, column, newOrder);
}

function parseSizeToBytes(sizeStr) {
    if (!sizeStr || sizeStr === 'Folder' || sizeStr === '-') return 0;
    
    const units = {
        'B': 1,
        'KB': 1024,
        'MB': 1024 * 1024,
        'GB': 1024 * 1024 * 1024,
        'TB': 1024 * 1024 * 1024 * 1024
    };
    
    const matches = sizeStr.match(/^([\d.]+)\s*([KMGT]?B)$/i);
    if (!matches) return 0;
    
    const [, size, unit] = matches;
    return parseFloat(size) * (units[unit.toUpperCase()] || 1);
}

function updateSortIndicators(table, column, order) {
    // Remove all sort indicators
    table.querySelectorAll('th i.bi').forEach(icon => {
        icon.className = 'bi bi-arrow-down-up';
    });
    
    // Add sort indicator to current column
    const th = table.querySelector(`th a[onclick*="sortTable('${column}"]`);
    if (th) {
        const icon = th.querySelector('i');
        icon.className = `bi bi-arrow-${order === 'asc' ? 'up' : 'down'}`;
    }
} 