# Waafir

## Features

### Authentication
- Email/Password authentication with 2FA support
- Google OAuth authentication (no 2FA required)
- Invitation-based company access
- Role-based access control

### Transaction Analytics
- Multi-currency transaction support (USD, EUR, GBP, AED, JPY, CNY)
- Automatic currency conversion for consolidated reporting
- Real-time transaction value calculations across all currencies
- Monthly transaction trends and analytics
- See [Currency Conversion Documentation](docs/currency-conversion.md) for details

## Document Permission Model

### Transaction Document Permissions Inheritance

The document permission system in transactions uses a hierarchical inheritance model for efficient management of large document sets:

#### Key Concepts

1. **Permission Hierarchy**
   - Transaction-level default permissions (baseline for all documents)
   - Folder-level permissions override transaction defaults
   - Individual document permissions override folder permissions

2. **Inheritance Model**
   - Child documents inherit permissions from their parent folders
   - No database records are created for child documents unless explicitly overridden
   - This saves database space and improves performance

3. **Permission Resolution Process**
   - When checking permissions, the system calls `get_effective_document_permissions()`
   - This method traverses the hierarchy upward: document → parent folder → ancestor folders → transaction defaults
   - The first explicit permission record found takes precedence

#### Important Notes for Developers

- **Database Queries**: Direct database queries for child documents won't show records unless custom overrides exist
- **Folder Permission Updates**: When updating folder permissions:
  1. A permission record is created/updated for the folder
  2. Any existing overrides for descendant documents are deleted
  3. Descendants automatically inherit from the folder (no records needed)
- **UI Display**: The UI should always use `get_effective_document_permissions()` rather than direct database checks
- **Debugging**: If permissions aren't displaying correctly, check if the code is bypassing the inheritance mechanism

#### Implementation Details

- See `TransactionAccess.get_effective_document_permissions()` for the permission resolution logic
- See `TransactionAccess.apply_folder_permissions_to_hierarchy()` for how folder permissions affect descendants
- The `BulkPermissionManager` class optimizes permission operations for large document sets