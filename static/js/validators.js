/**
 * Shared validators based on core/utils/validators.py
 * This file should be included in base templates to make validation available globally.
 */
(function() {
    // Phone number validator - only allows digits, +, -, spaces, and parentheses
    if (!window.validatePhoneNumber) {
        window.validatePhoneNumber = function(phone) {
            if (!phone) {
                return { isValid: true, error: null };
            }
            
            // Check for invalid characters (anything other than digits, +, -, spaces, parentheses)
            const invalidCharsMatch = phone.match(/[^\d\+\-\s\(\)]/g);
            if (invalidCharsMatch) {
                const uniqueInvalid = [...new Set(invalidCharsMatch)].slice(0, 3);
                const invalidExamples = uniqueInvalid.map(c => `'${c}'`).join(', ');
                return {
                    isValid: false,
                    error: `Invalid characters found (${invalidExamples}). Only digits, +, -, spaces, and parentheses are allowed.`
                };
            }
            
            // Count digits (should be 10-15)
            const digitsOnly = phone.replace(/\D/g, '');
            if (digitsOnly.length < 10) {
                return {
                    isValid: false,
                    error: 'Phone number must contain at least 10 digits.'
                };
            }
            if (digitsOnly.length > 15) {
                return {
                    isValid: false,
                    error: 'Phone number must not exceed 15 digits.'
                };
            }
            
            return { isValid: true, error: null };
        };
    }
    
    // Text field validator
    if (window.validateTextField) {
        return; // Already defined, skip
    }
    
    window.validateTextField = function(value, fieldType = 'general') {
        if (!value) {
            return { isValid: true, error: null };
        }
        
        // Define allowed patterns based on field type (matching Python validator)
        const allowedPatterns = {
            'name': /^[a-zA-Z\s\-\'\.]+$/,  // Letters, spaces, hyphens, apostrophes, periods
            'company_name': /^[a-zA-Z0-9\s\-\'\.\,\&]+$/,  // Letters, numbers, spaces, hyphens, apostrophes, periods, commas, ampersands
            'address': /^[a-zA-Z0-9\s\-\'\.\,\/\#]+$/,  // Letters, numbers, spaces, hyphens, apostrophes, periods, commas, slashes, hash
            'registration_number': /^[a-zA-Z0-9\s\-]+$/,  // Letters, numbers, spaces, hyphens
            'general': /^[a-zA-Z0-9\s\-\'\.\,]+$/  // Default: Letters, numbers, spaces, hyphens, apostrophes, periods, commas
        };
        
        const pattern = allowedPatterns[fieldType] || allowedPatterns['general'];
        
        if (!pattern.test(value)) {
            // Find invalid characters by checking each character against the pattern's character class
            const invalidChars = [];
            const charClassPatterns = {
                'name': /[a-zA-Z\s\-\'\.]/,
                'company_name': /[a-zA-Z0-9\s\-\'\.\,\&]/,
                'address': /[a-zA-Z0-9\s\-\'\.\,\/\#]/,
                'registration_number': /[a-zA-Z0-9\s\-]/,
                'general': /[a-zA-Z0-9\s\-\'\.\,]/
            };
            
            const charPattern = charClassPatterns[fieldType] || charClassPatterns['general'];
            
            for (let char of value) {
                if (!charPattern.test(char)) {
                    if (invalidChars.indexOf(char) === -1) {
                        invalidChars.push(char);
                        if (invalidChars.length >= 3) break;
                    }
                }
            }
            
            if (invalidChars.length > 0) {
                const invalidExamples = invalidChars.map(c => `'${c}'`).join(', ');
                return {
                    isValid: false,
                    error: `Invalid characters found (${invalidExamples}). Only letters, numbers, and common punctuation are allowed.`
                };
            } else {
                return {
                    isValid: false,
                    error: 'Invalid characters found. Only letters, numbers, and common punctuation are allowed.'
                };
            }
        }
        
        return { isValid: true, error: null };
    };
})();

