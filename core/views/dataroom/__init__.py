"""
Dataroom views package.

This package contains all views related to dataroom functionality.
Helper functions and view functions are exported for backward compatibility.
"""
import sys
import importlib.machinery
import importlib.util
from pathlib import Path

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

# Import all view functions from the parent dataroom.py module
# We need to import from the sibling module file, not the package
_parent_dir = Path(__file__).parent.parent
_dataroom_module_path = _parent_dir / 'dataroom.py'

if _dataroom_module_path.exists():
    # Load the module file with proper package context using SourceFileLoader
    module_name = "core.views.dataroom_views"
    
    # Ensure parent packages exist in sys.modules for relative imports
    if 'core' not in sys.modules:
        import core
        sys.modules['core'] = core
    if 'core.views' not in sys.modules:
        import core.views
        sys.modules['core.views'] = core.views
    
    # Use SourceFileLoader which properly handles package context
    loader = importlib.machinery.SourceFileLoader(module_name, str(_dataroom_module_path))
    spec = importlib.util.spec_from_loader(module_name, loader, origin=str(_dataroom_module_path))
    
    if spec:
        dataroom_views = importlib.util.module_from_spec(spec)
        # Set package context BEFORE loading
        dataroom_views.__package__ = 'core.views'
        # Register in sys.modules BEFORE execution (critical for relative imports)
        sys.modules[module_name] = dataroom_views
        # Now load the module - this will properly handle relative imports
        loader.exec_module(dataroom_views)
    
        # Import all public view functions (excluding main views which are imported above)
        _view_functions = [
            'upload_document',
            'upload_new_version',
            'get_versions',
            'download_document',
            'download_version',
            'delete_item',
            'move_document',
            'move_folder',
            'rename_item',
            'get_document_details',
            'view_document',
            'create_folder',
    ]
    
    for func_name in _view_functions:
        if hasattr(dataroom_views, func_name):
            globals()[func_name] = getattr(dataroom_views, func_name)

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
    # Other views
    'upload_document',
    'upload_new_version',
    'get_versions',
    'download_document',
    'download_version',
    'delete_item',
    'move_document',
    'move_folder',
    'rename_item',
    'get_document_details',
    'view_document',
    'create_folder',
]

