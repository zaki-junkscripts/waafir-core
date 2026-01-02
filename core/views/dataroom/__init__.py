"""
Dataroom views package.

This package contains all views related to dataroom functionality.
Helper functions and view functions are exported for backward compatibility.
"""

# Import helper functions
from .helpers import (
    get_document_transaction_links,
    ensure_dataroom_exists,
    get_breadcrumbs,
    get_breadcrumbs_by_folder,
    determine_content_type,
    generate_secure_document_url
)

# Import main views
from .main_views import (
    dataroom_view,
    folder_view,
    document_preview,
    favorites_view,
    archived_files_view,
    security_settings_view
)

# Import sharing views
from .sharing import (
    share_document,
    revoke_access,
    update_access_permissions
)

# Import search views
from .search import (
    search_documents,
    search_archived_documents
)

# Import favorites views
from .favorites import (
    toggle_favorite,
    get_favorites,
    bulk_toggle_favorite
)

# Import archive views
from .archive import (
    unarchive_item,
    unarchive_version,
    bulk_archive
)

# Import dataroom settings views
from .dataroom_settings import (
    toggle_encryption,
    toggle_watermark,
    check_print_permission,
    get_storage_info
)

# Import transaction views
from .transactions import (
    update_transactions
)

# Import file serving views
from .file_serving import (
    serve_pdf,
    get_file_securely
)

# Import watermarking views
from .watermarking import (
    process_document_for_watermarking
)

# Import document operations views
from .document_operations import (
    upload_document,
    upload_new_version,
    download_document,
    download_version,
    view_document,
    delete_item,
    permanently_delete_empty_folder,
    rename_item,
    move_document,
    move_folder,
    create_folder,
    get_versions,
    get_document_details
)

__all__ = [
    'get_document_transaction_links',
    'ensure_dataroom_exists',
    'get_breadcrumbs',
    'get_breadcrumbs_by_folder',
    'determine_content_type',
    'generate_secure_document_url',
    # Main views
    'dataroom_view',
    'folder_view',
    'document_preview',
    'favorites_view',
    'archived_files_view',
    'security_settings_view',
    # Sharing views
    'share_document',
    'revoke_access',
    'update_access_permissions',
    # Search views
    'search_documents',
    'search_archived_documents',
    # Favorites views
    'toggle_favorite',
    'get_favorites',
    'bulk_toggle_favorite',
    # Archive views
    'unarchive_item',
    'unarchive_version',
    'bulk_archive',
    # Dataroom settings views
    'toggle_encryption',
    'toggle_watermark',
    'check_print_permission',
    'get_storage_info',
    # Transaction views
    'update_transactions',
    # File serving views
    'serve_pdf',
    'get_file_securely',
    # Watermarking views
    'process_document_for_watermarking',
    # Document operations views
    'upload_document',
    'upload_new_version',
    'download_document',
    'download_version',
    'view_document',
    'delete_item',
    'permanently_delete_empty_folder',
    'rename_item',
    'move_document',
    'move_folder',
    'create_folder',
    'get_versions',
    'get_document_details',
]
