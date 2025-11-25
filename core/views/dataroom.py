"""
Legacy dataroom.py module file.

This file is kept for backward compatibility. All view functions have been
refactored into separate modules within the dataroom package:
- main_views.py: Main page views
- document_operations.py: Document CRUD operations
- sharing.py: Document sharing and permissions
- search.py: Search functionality
- favorites.py: Favorites management
- archive.py: Archive operations
- dataroom_settings.py: Document settings and toggles
- transactions.py: Transaction-related operations
- file_serving.py: File serving endpoints
- watermarking.py: Watermarking processing

All functions are now imported directly in __init__.py from their respective modules.
"""

import logging

logger = logging.getLogger(__name__)
