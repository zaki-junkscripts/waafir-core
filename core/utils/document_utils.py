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

def get_mime_type_from_file(file_obj, filename=None):
    """
    Determines the MIME type of a file based on its extension or file object.
    
    Args:
        file_obj: The file object or path
        filename: Optional filename to use for extension-based detection
        
    Returns:
        str: The MIME type of the file
    """
    import mimetypes
    import os
    
    # Initialize mimetypes if not already done
    if not mimetypes.inited:
        mimetypes.init()
    
    # Try to get the filename from the file object if not provided
    if filename is None and hasattr(file_obj, 'name'):
        filename = file_obj.name
    
    if filename:
        # Get file extension
        _, ext = os.path.splitext(filename)
        
        # Common MIME type mappings
        mime_mappings = {
            '.pdf': 'application/pdf',
            '.doc': 'application/msword',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.xls': 'application/vnd.ms-excel',
            '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            '.ppt': 'application/vnd.ms-powerpoint',
            '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            '.txt': 'text/plain',
            '.csv': 'text/csv',
            '.json': 'application/json',
            '.html': 'text/html',
            '.htm': 'text/html',
            '.zip': 'application/zip',
            '.rar': 'application/x-rar',
            '.tar': 'application/x-tar',
            '.gz': 'application/gzip',
            '.svg': 'image/svg+xml',
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.gif': 'image/gif',
            '.mp4': 'video/mp4',
            '.avi': 'video/x-msvideo',
            '.mp3': 'audio/mpeg',
            '.wav': 'audio/wav',
            '.py': 'text/x-python',
            '.js': 'application/javascript',
            '.css': 'text/css',
        }
        
        # Check our custom mappings first
        if ext.lower() in mime_mappings:
            return mime_mappings[ext.lower()]
        
        # Try to get MIME type from mimetypes module
        mime_type, _ = mimetypes.guess_type(filename)
        if mime_type:
            return mime_type
    
    # Try to use file magic if available
    try:
        import magic
        if hasattr(file_obj, 'read') and hasattr(file_obj, 'seek'):
            # Save current position
            pos = file_obj.tell()
            # Read a bit of the file for magic to analyze
            file_data = file_obj.read(2048)
            # Reset file position
            file_obj.seek(pos)
            # Use magic to determine MIME type
            mime_type = magic.from_buffer(file_data, mime=True)
            return mime_type
        elif isinstance(file_obj, str) and os.path.isfile(file_obj):
            # If file_obj is a path to a file
            return magic.from_file(file_obj, mime=True)
    except (ImportError, AttributeError, IOError, TypeError):
        pass
    
    # Default MIME type if nothing else works
    return 'application/octet-stream' 