/**
 * API Debug Helper
 * This file helps debug API calls by intercepting fetch requests
 * and logging them to the console.
 */

// Store the original fetch function
const originalFetch = window.fetch;

// Override fetch with our own version that logs calls
window.fetch = function(url, options) {
    console.group("API Call");
    console.log("URL:", url);
    console.log("Options:", options);
    
    // Check if this might be an API call
    if (url.toString().includes('/api/')) {
        console.warn("API URL detected!");
        // Log the stack trace to see where this call is coming from
        console.trace("Call stack:");
    }
    
    console.groupEnd();
    
    // Call the original fetch function
    return originalFetch.apply(this, arguments)
        .then(response => {
            // Log the response status
            console.log(`Response for ${url}: ${response.status} ${response.statusText}`);
            return response;
        })
        .catch(error => {
            // Log any errors
            console.error(`Error for ${url}:`, error);
            throw error;
        });
};

console.log("API Debug Helper loaded. All fetch calls will be logged to the console."); 