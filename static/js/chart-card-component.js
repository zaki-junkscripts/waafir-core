// Chart Card Component JavaScript Functions
// This file contains all the interactive functionality for the reusable chart card component

// Toggle chart menu dropdown
function toggleChartMenu(chartId) {
    const menu = document.getElementById('menu-' + chartId);
    if (menu) {
        menu.classList.toggle('show');
        
        // Close menu when clicking outside
        document.addEventListener('click', function closeMenu(e) {
            if (!menu.contains(e.target) && !e.target.closest('.chart-menu-btn')) {
                menu.classList.remove('show');
                document.removeEventListener('click', closeMenu);
            }
        });
    }
}

// Download chart as PNG image
function downloadChart(chartId) {
    const chartElement = document.getElementById(chartId);
    if (chartElement && window.Plotly) {
        // Try to download Plotly chart
        const plotlyDiv = chartElement.querySelector('.plotly-graph-div');
        if (plotlyDiv) {
            Plotly.downloadImage(plotlyDiv, {
                format: 'png',
                width: 1200,
                height: 800,
                filename: chartId + '-chart'
            });
        } else {
            // Fallback for non-Plotly charts
            console.log('Download functionality not available for this chart type');
        }
    }
    // Close menu
    const menu = document.getElementById('menu-' + chartId);
    if (menu) menu.classList.remove('show');
}

// Refresh chart data
function refreshChart(chartId) {
    const chartElement = document.getElementById(chartId);
    if (chartElement) {
        // Add loading state
        const container = chartElement.querySelector('.chart-container');
        if (container) {
            container.innerHTML = `
                <div class="chart-loading">
                    <div class="loading-spinner"></div>
                    <span>Refreshing chart...</span>
                </div>
            `;
        }
        
        // Trigger refresh event (can be customized per implementation)
        const refreshEvent = new CustomEvent('chartRefresh', { detail: { chartId: chartId } });
        document.dispatchEvent(refreshEvent);
    }
    
    // Close menu
    const menu = document.getElementById('menu-' + chartId);
    if (menu) menu.classList.remove('show');
}

// Toggle fullscreen mode for chart
function toggleFullscreen(chartId) {
    const chartCard = document.getElementById(chartId).closest('.chart-card');
    if (chartCard) {
        chartCard.classList.toggle('fullscreen');
        
        // Update Plotly chart layout if present
        const plotlyDiv = chartCard.querySelector('.plotly-graph-div');
        if (plotlyDiv && window.Plotly) {
            Plotly.Plots.resize(plotlyDiv);
        }
    }
    
    // Close menu
    const menu = document.getElementById('menu-' + chartId);
    if (menu) menu.classList.remove('show');
}

// Initialize chart card component event listeners
document.addEventListener('DOMContentLoaded', function() {
    // Handle escape key for fullscreen mode
    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape') {
            const fullscreenCard = document.querySelector('.chart-card.fullscreen');
            if (fullscreenCard) {
                fullscreenCard.classList.remove('fullscreen');
                
                // Update Plotly chart layout if present
                const plotlyDiv = fullscreenCard.querySelector('.plotly-graph-div');
                if (plotlyDiv && window.Plotly) {
                    Plotly.Plots.resize(plotlyDiv);
                }
            }
        }
    });

    // Auto-resize Plotly charts on window resize
    window.addEventListener('resize', function() {
        document.querySelectorAll('.plotly-graph-div').forEach(function(plotlyDiv) {
            if (window.Plotly) {
                Plotly.Plots.resize(plotlyDiv);
            }
        });
    });
});
