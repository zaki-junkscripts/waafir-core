def get_document_icon_class(is_folder, document_type, document_name):
    """Returns the appropriate SVG icon path based on document type"""
    if is_folder:
        return "assets/images/new-icons/folder-upload.svg"
    
    # Map common MIME types and extensions to icons
    mime_to_icon = {
        'application/pdf': 'assets/images/new-icons/files-icons/file-pdf.svg',
        'application/msword': 'assets/images/new-icons/files-icons/file-doc.svg',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'assets/images/new-icons/files-icons/file-doc.svg',
        'application/vnd.ms-excel': 'assets/images/new-icons/files-icons/file-simple.svg',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'assets/images/new-icons/files-icons/file-simple.svg',
        'application/vnd.ms-powerpoint': 'assets/images/new-icons/files-icons/file-simple.svg',
        'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'assets/images/new-icons/files-icons/file-simple.svg',
        'image/': 'assets/images/new-icons/files-icons/image-circle.svg',
        'video/': 'assets/images/new-icons/files-icons/video.svg',
        'audio/': 'assets/images/new-icons/files-icons/audio.svg',
        'text/plain': 'assets/images/neassets/images/new-icons/files-icons/file-simple.svg',
        'text/csv': 'assets/images/new-icons/files-icons/file-simple.svg',
        'application/json': 'assets/images/new-icons/files-icons/file-simple.svg',
        'text/html': 'assets/images/new-icons/files-icons/file-simple.svg',
        'application/zip': 'assets/images/new-icons/files-icons/folder.svg',
        'application/x-rar': 'assets/images/new-icons/files-icons/folder.svg'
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
            'pdf': 'assets/images/new-icons/files-icons/file-pdf.svg',
            'doc': 'assets/images/new-icons/files-icons/file-doc.svg',
            'docx': 'assets/images/new-icons/files-icons/file-doc.svg',
            'xls': 'assets/images/new-icons/files-icons/file-simple.svg',
            'xlsx': 'assets/images/new-icons/files-icons/file-simple.svg',
            'ppt': 'assets/images/new-icons/files-icons/file-simple.svg',
            'pptx': 'assets/images/new-icons/files-icons/file-simple.svg',
            'txt': 'assets/images/new-icons/files-icons/file-simple.svg',
            'png': 'assets/images/new-icons/files-icons/image-circle.svg',
            'jpg': 'assets/images/new-icons/files-icons/image-circle.svg',
            'jpeg': 'assets/images/new-icons/files-icons/image-circle.svg',
            'gif': 'assets/images/new-icons/files-icons/image-circle.svg',
            'svg': 'assets/images/new-icons/files-icons/image-circle.svg',
            'csv': 'assets/images/new-icons/files-icons/file-simple.svg',
            'json': 'assets/images/new-icons/files-icons/file-simple.svg',
            'html': 'assets/images/new-icons/files-icons/file-simple.svg',
            'htm': 'assets/images/new-icons/files-icons/file-simple.svg',
            'zip': 'assets/images/new-icons/files-icons/file-simple.svg',
            'rar': 'assets/images/new-icons/files-icons/file-simple.svg',
            'md': 'assets/images/new-icons/files-icons/file-simple.svg',
            'py': 'assets/imagegs/new-icons/files-icons/file-simple.svg',
            'js': 'assets/images/new-icons/files-icons/file-simple.svg',
            'css': 'assets/images/new-icons/files-icons/file-simple.svg',
            'sql': 'assets/images/new-icons/files-icons/file-simple.svg'
        }
        if extension in ext_to_icon:
            return ext_to_icon[extension]
    
    # Default icon for unknown types
    return "assets/images/new-icons/files-icons/file-simple.svg" 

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
            '.doc': 'application/doc',
            '.docx': 'application/docx',
            '.xls': 'application/xls',
            '.xlsx': 'application/xlsx',
            '.ppt': 'application/ppt',
            '.pptx': 'application/pptx',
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
            '.md': 'text/markdown',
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

def can_be_converted_to_pdf(mime_type):
    """
    Determines if a file can be converted to PDF based on its MIME type.
    
    Args:
        mime_type: The MIME type of the file
        
    Returns:
        bool: Whether the file can be converted to PDF
    """
    # Common file types that can be converted to PDF
    convertible_mimes = {
        'application/pdf',
        'application/doc',
        'application/docx',
        'application/ppt',
        'application/pptx',
        'text/plain',
        'text/html',
        'text/markdown',
        'text/csv',
        'image/png',
        'image/jpeg',
        'image/gif',
        'image/svg+xml',
        'text/x-python',
        'application/javascript',
        'text/css'
    }
    
    # Check if the MIME type is in the list of convertible types
    return mime_type in convertible_mimes 