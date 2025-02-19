def get_document_icon_class(is_folder, document_type, document_name):
    """Returns the appropriate Bootstrap icon class based on document type"""
    if is_folder:
        return "bi-folder-fill text-warning"
    
    # Map common MIME types and extensions to icons
    mime_to_icon = {
        'application/pdf': 'bi-file-pdf text-danger',
        'application/msword': 'bi-file-word text-primary',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'bi-file-word text-primary',
        'application/vnd.ms-excel': 'bi-file-excel text-success',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'bi-file-excel text-success',
        'application/vnd.ms-powerpoint': 'bi-file-ppt text-warning',
        'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'bi-file-ppt text-warning',
        'image/': 'bi-file-image text-info',
        'video/': 'bi-file-play text-danger',
        'audio/': 'bi-file-music text-success',
        'text/plain': 'bi-file-text text-secondary',
        'text/csv': 'bi-filetype-csv text-success',
        'application/json': 'bi-filetype-json text-primary',
        'text/html': 'bi-filetype-html text-danger',
        'application/zip': 'bi-file-zip text-primary',
        'application/x-rar': 'bi-file-zip text-primary'
    }
    
    # Check for exact MIME type match
    if document_type in mime_to_icon:
        return mime_to_icon[document_type]
    
    # Check for MIME type category match (e.g., image/, video/, etc.)
    for mime_prefix, icon in mime_to_icon.items():
        if mime_prefix.endswith('/') and document_type.startswith(mime_prefix):
            return icon
    
    # Check file extension for additional matching
    if document_name:
        extension = document_name.lower().split('.')[-1] if '.' in document_name else ''
        ext_to_icon = {
            'pdf': 'bi-file-pdf text-danger',
            'doc': 'bi-file-word text-primary',
            'docx': 'bi-file-word text-primary',
            'xls': 'bi-file-excel text-success',
            'xlsx': 'bi-file-excel text-success',
            'ppt': 'bi-file-ppt text-warning',
            'pptx': 'bi-file-ppt text-warning',
            'txt': 'bi-file-text text-secondary',
            'csv': 'bi-filetype-csv text-success',
            'json': 'bi-filetype-json text-primary',
            'html': 'bi-filetype-html text-danger',
            'htm': 'bi-filetype-html text-danger',
            'zip': 'bi-file-zip text-primary',
            'rar': 'bi-file-zip text-primary',
            'md': 'bi-markdown text-primary',
            'py': 'bi-filetype-py text-primary',
            'js': 'bi-filetype-js text-warning',
            'css': 'bi-filetype-css text-primary',
            'sql': 'bi-filetype-sql text-info'
        }
        if extension in ext_to_icon:
            return ext_to_icon[extension]
    
    # Default icon for unknown types
    return "bi-file text-secondary" 