// Format requirements for AI Prompt Config admin
(function($) {
    // Format requirements for each feature
    const formatRequirements = {
        'ai_organize': `
            <p><strong>⚠️ CRITICAL: Your prompt MUST instruct the AI to return ONLY valid JSON in this exact format:</strong></p>
            <pre style="background: #f8f9fa; padding: 1rem; border-radius: 0.375rem; overflow-x: auto; font-size: 0.8125rem; line-height: 1.6;">{
  "suggested_structure": {
    "Corporate Documents": {
      "Certificate of Incorporation": ["doc1.pdf", "doc2.pdf"],
      "Board Resolutions": []
    }
  },
  "document_mappings": [
    {
      "document_id": "abc-123",
      "document_name": "doc1.pdf",
      "suggested_path": "Corporate Documents/Certificate of Incorporation"
    }
  ],
  "rename_suggestions": [
    {
      "document_id": "def-456",
      "current_name": "file_v2_final.pdf",
      "suggested_name": "Shareholders Agreement 2024.pdf",
      "reason": "Generic filename lacks context - new name identifies document type and date"
    }
  ],
  "missing_sections": ["Financial Statements/Audited Accounts"],
  "completeness_score": 75
}</pre>
            <p><strong>Requirements:</strong></p>
            <ul style="margin: 0.5rem 0; padding-left: 1.5rem;">
                <li>Response MUST be valid JSON only - no markdown code blocks, no explanatory text before/after</li>
                <li><code>suggested_structure</code> must match the template structure exactly, with document names in arrays at leaf nodes</li>
                <li><code>document_mappings</code> must include all documents with their suggested paths</li>
                <li><code>rename_suggestions</code> should include 5-10 suggestions with specific reasons</li>
                <li>Use <code>max_tokens: 4000+</code> for complex structures to ensure complete JSON</li>
            </ul>
            <p style="margin-top: 0.75rem; color: #dc3545;"><strong>💡 Tip:</strong> Add this to your prompt: "Return ONLY valid JSON. Do not include markdown code blocks, explanations, or any text outside the JSON object."</p>
        `,
        'ai_summary': `
            <p><strong>⚠️ CRITICAL: Your prompt MUST instruct the AI to return plain text summary in this format:</strong></p>
            <pre style="background: #f8f9fa; padding: 1rem; border-radius: 0.375rem; overflow-x: auto; font-size: 0.8125rem; line-height: 1.6;">**Suggested VDR Folder Path:** Corporate Documents/Certificate of Incorporation

**Key Highlights:**
- Document type: Certificate of Incorporation
- Company registration details
- Incorporation date: 2020-01-15

**Summary:**
This document contains the official certificate of incorporation for the company, including registration number, date of incorporation, and registered address details.</pre>
            <p><strong>Requirements:</strong></p>
            <ul style="margin: 0.5rem 0; padding-left: 1.5rem;">
                <li>Response should be plain text or markdown - NOT JSON</li>
                <li>Include "Suggested VDR Folder Path:" section for AI Organize compatibility</li>
                <li>Include "Key Highlights:" section with bullet points</li>
                <li>Include "Summary:" section with detailed description</li>
                <li>Keep summary concise but informative (100-300 words recommended)</li>
            </ul>
            <p style="margin-top: 0.75rem; color: #dc3545;"><strong>💡 Tip:</strong> The summary format is flexible, but including the VDR folder path helps AI Organize work better.</p>
        `,
        'ai_rename': `
            <p><strong>⚠️ CRITICAL: Your prompt MUST instruct the AI to return ONLY valid JSON in this exact format:</strong></p>
            <pre style="background: #f8f9fa; padding: 1rem; border-radius: 0.375rem; overflow-x: auto; font-size: 0.8125rem; line-height: 1.6;">{
  "rename_suggestions": [
    {
      "current_name": "file_v2_final.pdf",
      "suggested_name": "Shareholders Agreement 2024.pdf",
      "reason": "Generic filename lacks context - new name identifies document type and date"
    }
  ]
}</pre>
            <p><strong>Requirements:</strong></p>
            <ul style="margin: 0.5rem 0; padding-left: 1.5rem;">
                <li>Response MUST be valid JSON only - no markdown code blocks, no explanatory text</li>
                <li><code>rename_suggestions</code> must be an array of objects</li>
                <li>Each suggestion must include: <code>current_name</code>, <code>suggested_name</code> (max 50 chars), and <code>reason</code></li>
                <li>Provide specific, actionable reasons for each rename</li>
            </ul>
            <p style="margin-top: 0.75rem; color: #dc3545;"><strong>💡 Tip:</strong> Add this to your prompt: "Return ONLY valid JSON. Do not include markdown code blocks or explanations."</p>
        `
    };

    function updateFormatRequirements() {
        const featureSelect = $('#id_feature');
        if (!featureSelect.length) {
            return;
        }
        
        const feature = featureSelect.val();
        let formatBox = $('#format-requirements-admin');
        
        // Create the format box if it doesn't exist
        if (!formatBox.length) {
            formatBox = $('<div id="format-requirements-admin" class="format-requirements-box" style="display: none; margin: 1rem 0;">' +
                '<div class="format-requirements-header">' +
                    '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor">' +
                        '<path stroke-linecap="round" stroke-linejoin="round" d="M11.25 11.25l.041-.02a.75.75 0 0 1 1.063.852l-.708 2.836a.75.75 0 0 0 1.063.853l.041-.021M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9-3.75h.008v.008H12V8.25Z" />' +
                    '</svg>' +
                    '<strong>Required Response Format</strong>' +
                '</div>' +
                '<div id="format-requirements-content-admin"></div>' +
            '</div>');
            
            // Insert after the Prompts fieldset
            const promptsFieldset = $('fieldset:contains("Prompts")');
            if (promptsFieldset.length) {
                promptsFieldset.after(formatBox);
            } else {
                // Fallback: insert after first fieldset
                $('fieldset').first().after(formatBox);
            }
        }
        
        const formatContent = $('#format-requirements-content-admin');
        
        if (formatRequirements[feature]) {
            formatBox.show();
            formatContent.html(formatRequirements[feature]);
        } else {
            formatBox.hide();
        }
    }
    
    // Wait for Django admin to be ready
    $(document).ready(function() {
        // Update on feature change
        $('#id_feature').on('change', updateFormatRequirements);
        
        // Initial update with delay to ensure form is fully loaded
        setTimeout(updateFormatRequirements, 300);
    });
})(django.jQuery);



