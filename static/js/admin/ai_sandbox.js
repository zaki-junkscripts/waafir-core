// JSON Syntax Highlighter for AI Sandbox
function formatJSON(jsonString) {
    try {
        const obj = typeof jsonString === 'string' ? JSON.parse(jsonString) : jsonString;
        const formatted = JSON.stringify(obj, null, 2);
        return escapeHtml(formatted);
    } catch (e) {
        // If not valid JSON, just escape and return
        return escapeHtml(String(jsonString));
    }
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function syntaxHighlightJSON(jsonString) {
    try {
        const obj = typeof jsonString === 'string' ? JSON.parse(jsonString) : jsonString;
        const json = JSON.stringify(obj, null, 2);
        
        // Replace with syntax highlighting
        return json
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?)/g, function (match) {
                let cls = 'json-number';
                if (/^"/.test(match)) {
                    if (/:$/.test(match)) {
                        cls = 'json-key';
                    } else {
                        cls = 'json-string';
                    }
                } else if (/true|false/.test(match)) {
                    cls = 'json-boolean';
                } else if (/null/.test(match)) {
                    cls = 'json-null';
                }
                return '<span class="' + cls + '">' + match + '</span>';
            });
    } catch (e) {
        // If not valid JSON, just escape
        return escapeHtml(String(jsonString));
    }
}

// Format JSON element content
function formatJSONElement(elementId) {
    const element = document.getElementById(elementId);
    if (!element) return;
    
    const text = element.textContent;
    if (!text) return;
    
    try {
        // Try to parse and format
        const formatted = syntaxHighlightJSON(text);
        element.innerHTML = formatted;
    } catch (e) {
        // If parsing fails, just escape HTML
        element.innerHTML = escapeHtml(text);
    }
}



