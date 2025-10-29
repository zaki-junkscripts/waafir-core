# Waafir - Investment Management Platform

```
██╗    ██╗ █████╗  █████╗ ███████╗██╗██████╗ 
██║    ██║██╔══██╗██╔══██╗██╔════╝██║██╔══██╗
██║ █╗ ██║███████║███████║█████╗  ██║██████╔╝
██║███╗██║██╔══██║██╔══██║██╔══╝  ██║██╔══██╗
╚███╔███╔╝██║  ██║██║  ██║██║     ██║██║  ██║
 ╚══╝╚══╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝     ╚═╝╚═╝  ╚═╝
```

A Django-based investment management platform for startups and investors to manage fundraising transactions, share documents securely, and track investment commitments. **Now with integrated Stripe subscription management and 7-day free trials.**

## 🎯 What is Waafir?

Waafir is a **fundraising and due diligence platform** that enables:

- **Startups** to create fundraising rounds, upload due diligence documents, invite investors, and track investment commitments
- **Investors** to access transaction details, review documents, and record their investment commitments  
- **Admins** to oversee the platform, manage users, and ensure compliance
- **Subscription Management** with Stripe integration, 7-day free trials, and usage-based enforcement

### Core Business Logic

**Transactions** = Fundraising rounds (Series A, Seed, etc.) where startups raise money from investors
- Each transaction has a target amount, closing date, and tracks commitments from investors
- Documents are linked to transactions for due diligence
- Investors get access to specific transactions they're invited to

**Dataroom** = Secure document storage system for each startup
- Hierarchical folder structure (like Google Drive)
- Version control for documents
- Permission-based access control
- Documents can be linked to specific transactions

**Subscriptions** = Usage-based service with automatic investor access
- Three paid tiers: Basic ($29), Premium ($99), Enterprise ($299)
- **Investors**: Automatically get free access (no payment needed, unlimited users, 5GB bandwidth, 1GB storage)
- **Startups**: 7-day free trial, then paid subscription required via Stripe
- Usage enforcement: storage, **outbound bandwidth only** (downloads), users, transactions, file size
- Stripe integration for billing and payment processing (startups only)
- Automatic trial-to-paid conversion (startups only)

## 🏗️ Core Architecture

### User Types & Roles

```
┌─────────────────────────────────────────────────────────────┐
│                    USER ECOSYSTEM                          │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  👤 CustomUser (Base User Model)                            │
│  ├── email (unique identifier)                              │
│  ├── first_name, last_name                                  │
│  ├── two_factor_enabled                                     │
│  ├── nda_signed                                             │
│  └── is_onboarding_completed                                │
│                                                             │
│  🏢 BusinessProfile (Organization)                          │
│  ├── owner (FK → CustomUser)                                │
│  ├── company_name, address, website                         │
│  ├── business_segment (seed/early_stage/growth/expansion)   │
│  ├── user_profile_type (investor/startup)                   │
│  └── team_size, founded_date                                │
│                                                             │
│  👥 UserBusinessProfile (Junction Table)                    │
│  ├── user (FK → CustomUser)                                 │
│  ├── business_profile (FK → BusinessProfile)                │
│  ├── role (owner/admin/member/viewer)                       │
│  └── is_active                                              │
│                                                             │
│  💳 Subscription System                                      │
│  ├── SubscriptionPlan: Plan definitions and limits          │
│  ├── Subscription: User subscription status                 │
│  ├── UsageLog: Track usage for billing                      │
│  └── Stripe integration for payments                        │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### Key Concepts Explained

**BusinessProfile Types:**
- `STARTUP`: Companies raising money (creates transactions, uploads documents)
- `INVESTOR`: Investment firms/individuals (gets invited to transactions, makes commitments)

**User Roles (within a BusinessProfile):**
- `OWNER`: Full control, can modify everything
- `ADMIN`: Can manage users, transactions, documents
- `MEMBER`: Can view and edit documents, limited transaction access
- `VIEWER`: Read-only access to documents and transactions

**Session Management:**
- Users can belong to multiple BusinessProfiles
- `active_business_profile_id` stored in session determines current context
- All operations are scoped to the active BusinessProfile

## 📁 Main Components & How They Work

### 1. Document Management System
**Location**: `core/models/document.py`, `core/models/dataroom.py`, `core/views/dataroom.py`

```
Document Storage Architecture:
┌─────────────────────────────────────────────────────────────┐
│                    S3 Storage Structure                    │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Single S3 Bucket: waafir-dev-bucket                        │
│  │                                                         │
│  ├── startup-{uuid}/dataroom-{uuid}/                       │
│  │   ├── financials/                                       │
│  │   │   ├── financial_model_v1.xlsx                       │
│  │   │   └── p&l_2023.pdf                                  │
│  │   ├── legal/                                            │
│  │   │   ├── term_sheet.pdf                                │
│  │   │   └── cap_table.xlsx                                │
│  │   └── pitch_deck.pdf                                    │
│  │                                                         │
│  └── investor-{uuid}/dataroom-{uuid}/                      │
│      └── portfolio_companies/                              │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

**How File Upload Works:**

1. **Frontend**: User selects files in dataroom interface
2. **Backend**: `upload_document()` in `core/views/dataroom.py` (line 380)
3. **Validation**: Check permissions, storage limits, file size
4. **S3 Upload**: `upload_dataroom_file_to_s3()` in `core/utils/s3_utils.py` (line 165)
5. **Database**: Create `Document` record with S3 URL
6. **Version Control**: Create `DocumentVersion` record

**Key Models:**
- `Dataroom`: Container for documents (1 per BusinessProfile)
- `Document`: Files/folders with hierarchical structure (`parent` field)
- `DocumentVersion`: Version history for each document
- `DocumentAccess`: Permission system for individual documents

**Storage Calculation:**
- `Dataroom.used_storage` = Sum of all non-archived document sizes
- Storage limits enforced at upload time
- File size limits per document enforced

### 2. Transaction Management System
**Location**: `core/models/transaction/`, `core/views/transaction_views.py`

```
Transaction Flow:
┌─────────────────────────────────────────────────────────────┐
│                    Fundraising Process                      │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  1. Startup creates Transaction                             │
│     ├── Transaction Type (Equity, Debt, Convertible)        │
│     ├── Target Amount ($2M, $5M, etc.)                      │
│     ├── Target Closing Date                                 │
│     └── Currency (USD, EUR, etc.)                           │
│                                                             │
│  2. Startup invites Investors                               │
│     ├── TransactionAccess created per investor              │
│     ├── Email invitation sent                               │
│     └── Access granted to transaction documents             │
│                                                             │
│  3. Investors review & commit                               │
│     ├── InvestorCommitment records created                 │
│     ├── Total commitment tracked                            │
│     └── Status: pending → confirmed → completed            │
│                                                             │
│  4. Documents linked to Transaction                         │
│     ├── TransactionDocument junction table                 │
│     ├── Specific version linked                             │
│     └── Investor permissions per document                   │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

**What Transactions Are:**
- **Fundraising rounds** (Series A, Seed, Bridge, etc.)
- **Investment opportunities** where startups raise capital
- **Due diligence processes** with document sharing
- **Commitment tracking** for investor participation

**Key Models:**
- `Transaction`: The fundraising round itself
- `TransactionAccess`: Investor invitations and permissions
- `InvestorCommitment`: Investment amounts committed by investors
- `TransactionDocument`: Links documents to specific transactions
- `TransactionInvestorDocumentPermission`: Granular document permissions per investor

**Transaction States:**
- `ACTIVE`: Currently fundraising
- `ARCHIVED`: No longer active but kept for records
- `CLOSED`: Fundraising completed
- `COMPLETED`: All commitments finalized

### 3. Permission System
**Location**: `core/permissions.py`, `core/middleware/`

```
Permission Hierarchy:
┌─────────────────────────────────────────────────────────────┐
│                PERMISSION MODEL                            │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  BusinessProfile Level (Default)                            │
│  ├── OWNER: Full control over everything                    │
│  ├── ADMIN: Manage users, transactions, documents           │
│  ├── MEMBER: Edit documents, limited transaction access      │
│  └── VIEWER: Read-only access                               │
│                                                             │
│  Transaction Level (Override)                                │
│  ├── TransactionAccess: Specific investor permissions       │
│  ├── can_view, can_download, can_edit                       │
│  └── Email-based invitations                                │
│                                                             │
│  Document Level (Override)                                   │
│  ├── DocumentAccess: Per-document permissions               │
│  ├── TransactionInvestorDocumentPermission: Granular       │
│  └── Inherits from transaction if not set                   │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

**How Permissions Work:**

1. **Role-Based**: Users have roles within BusinessProfiles
2. **Transaction-Level**: Investors get specific access to transactions
3. **Document-Level**: Granular permissions per document/folder
4. **Inheritance**: Document permissions inherit from transaction level

**Key Permission Functions** (in `core/permissions.py`):
- `can_modify_documents()`: Check if user can upload/edit documents
- `can_manage_transaction_documents()`: Check transaction document management
- `can_modify_transaction_attributes()`: Check transaction modification rights
- `is_business_owner()`: Check if user owns the business profile

### 5. Subscription Management System
**Location**: `core/models/subscription.py`, `core/services/stripe_service.py`, `core/middleware/subscription_middleware.py`

```
Subscription Flow:
┌─────────────────────────────────────────────────────────────┐
│                    Subscription Lifecycle                   │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  1. User Registration & Onboarding                          │
│     ├── Business Profile Creation                           │
│     ├── NDA Acceptance                                      │
│     ├── **Investor**: Skip subscription, get free plan      │
│     └── **Startup**: MANDATORY Subscription Selection       │
│                                                             │
│  2. Subscription Selection (Startups Only)                  │
│     ├── Choose Plan (Basic/Premium/Enterprise)             │
│     ├── Stripe Checkout with 7-day trial                   │
│     ├── Payment method collection                           │
│     └── Subscription creation in database                  │
│                                                             │
│  3. Trial Period (7 days for Startups)                    │
│     ├── Full access to all features                        │
│     ├── Usage tracking and monitoring                       │
│     └── Automatic billing attempt on day 8                 │
│                                                             │
│  4. Post-Trial Management                                   │
│     ├── Payment Success → Continue service                 │
│     ├── Payment Failure → Block access                     │
│     └── Stripe Customer Portal for management              │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

**What Subscriptions Control:**
- **Storage limits**: Maximum file storage per plan
- **Bandwidth limits**: Monthly **outbound** data transfer limits (downloads only)
- **User limits**: Maximum **startup** team members per plan (investors unlimited)
- **Transaction limits**: Maximum fundraising rounds per plan
- **File size limits**: Maximum individual file size

**Key Models:**
- `SubscriptionPlan`: Plan definitions with limits and pricing
- `Subscription`: User subscription status and usage tracking
- `UsageLog`: Detailed usage tracking for billing and analytics

**Subscription Enforcement:**
- **Middleware**: `SubscriptionMiddleware` checks subscription status on every request
- **Usage tracking**: Real-time monitoring of storage, users, transactions
- **Limit enforcement**: Blocks actions that exceed plan limits
- **Trial management**: Handles 7-day trial period and conversion

**Stripe Integration:**
- **Checkout Sessions**: Secure payment collection with trials
- **Customer Portal**: Self-service subscription management
- **Webhooks**: Real-time subscription status updates
- **Billing**: Automatic recurring payments and invoicing

### 4. Authentication & Security
**Location**: `core/views/auth.py`, `core/middleware/two_factor_middleware.py`

**Authentication Flow:**
1. Email/password login
2. Two-factor authentication (OTP via email) if enabled
3. Session management with business profile context
4. Rate limiting on login attempts

**Security Features:**
- Email-based authentication (no username)
- Two-factor authentication (OTP)
- Rate limiting middleware
- Session-based business profile switching
- Audit logging for all actions

## 🛠️ Technology Stack & Utilities

### Backend
- **Django 5.1.6** - Web framework
- **PostgreSQL** - Primary database
- **AWS S3** - File storage
- **Stripe** - Payment processing and subscription management
- **Gunicorn** - WSGI server
- **Docker** - Containerization

### Frontend
- **Bootstrap 5** - UI framework
- **jQuery** - JavaScript interactions
- **PDF.js** - Document preview
- **OnlyOffice** - Document editing

### Key Utilities & How They Work

**S3 Storage** (`core/utils/s3_utils.py`):
- `upload_dataroom_file_to_s3()`: Upload files to S3 with proper folder structure
- `generate_presigned_url()`: Generate secure URLs for file access
- `generate_presigned_upload_url()`: Direct upload to S3 (for onboarding)

**Document Utils** (`core/utils/document_utils.py`):
- `get_mime_type_from_file()`: Determine file type from content
- `get_document_icon_class()`: Get Bootstrap icon class for file type

**Permission Utils** (`core/permissions.py`):
- Role-based permission checking functions
- Business profile ownership validation
- Document modification rights

**Middleware** (`core/middleware/`):
- `two_factor_middleware.py`: Enforce 2FA for sensitive operations
- `organization_context.py`: Handle business profile switching
- `rate_limit.py`: Prevent brute force attacks

## 🚀 Quick Setup

### Prerequisites
- Docker & Docker Compose
- Git

### 1. Clone and Setup

```bash
git clone <repository-url>
cd Waafir
```

### 2. Environment Configuration

Create `.env` file:

```env
# Database
DB_NAME=waafir_dev
DB_USER=waafir_user
DB_PASSWORD=waafir_dev_password
DB_HOST=postgres
DB_PORT=5432

# Django
SECRET_KEY=your-secret-key-here
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1,0.0.0.0
CSRF_TRUSTED_ORIGINS=http://localhost:8000

# Security
ENCRYPTION_KEY=your-32-character-encryption-key-here

# AWS (Development)
AWS_ACCESS_KEY_ID=dummy_access_key_for_dev
AWS_SECRET_ACCESS_KEY=dummy_secret_key_for_dev
AWS_STORAGE_BUCKET_NAME=waafir-dev-bucket
AWS_S3_REGION_NAME=us-east-1
AWS_PARQUET_STORAGE_BUCKET_NAME=waafir-dev-analytics

# Email (Development)
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
DEFAULT_FROM_EMAIL=noreply@waafir.com

# OnlyOffice
ONLYOFFICE_SERVER_URL=http://localhost:8080
ONLYOFFICE_PUBLIC_URL=http://localhost:8080
ONLYOFFICE_ALLOWED_IPS=127.0.0.1,host.docker.internal

# Application
FRONTEND_URL=http://localhost:8000
WAAFIR_API_URL=http://localhost:8001
WAAFIR_MASTER_API_KEY=dev_api_key
DOCUMENT_SHARE_EXPIRY_DAYS=7

# Stripe (Development)
STRIPE_PUBLIC_KEY=pk_test_your_public_key_here
STRIPE_SECRET_KEY=sk_test_your_secret_key_here
STRIPE_WEBHOOK_SECRET=whsec_you_will_get_this_from_stripe_cli
```

### 3. Run with Docker

```bash
# Start services
docker-compose up -d

# Check status
docker-compose ps

# View logs
docker-compose logs waafir-app
```

### 4. Set Up Stripe Integration

```bash
# Install Stripe CLI (required for local webhook testing)
brew install stripe/stripe-cli/stripe  # macOS
# or download from: https://github.com/stripe/stripe-cli/releases

# Login to Stripe
stripe login

# Create Stripe products and prices in dashboard
# Go to: https://dashboard.stripe.com
# Create 3 products: Basic ($29), Premium ($99), Enterprise ($299)
# Create monthly recurring prices for each
# Copy the Price IDs (look like price_1ABC123...)

# Update price IDs in code
# Edit: core/management/commands/setup_stripe_plans.py
# Replace placeholder price IDs with your actual Stripe price IDs

# Set up database and plans
python manage.py makemigrations core
python manage.py migrate
python manage.py setup_stripe_plans

# Start webhook forwarding (in separate terminal)
stripe listen --forward-to localhost:8000/api/stripe/webhook/
# Copy the webhook secret (starts with whsec_) to your .env file
```

### 5. Access Application

- **Main App**: http://localhost:8000
- **Admin**: http://localhost:8000/admin
- **Default Credentials**:
  - Admin: `admin@waafir.com` / `admin123`
  - Demo User: `demo@waafir.com` / `demo123`

## 📁 Code Structure

```
Waafir/
├── 📁 core/                          # Main application
│   ├── 📁 models/                    # Data models
│   │   ├── 📄 custom_user.py         # User management
│   │   ├── 📄 business_profile.py    # Organization profiles
│   │   ├── 📄 document.py            # Document management
│   │   ├── 📄 dataroom.py            # Document containers
│   │   ├── 📄 subscription.py        # Subscription models
│   │   └── 📁 transaction/            # Transaction models
│   ├── 📁 views/                     # View controllers
│   │   ├── 📄 auth.py                # Authentication
│   │   ├── 📄 home.py                # Dashboard
│   │   ├── 📄 dataroom.py            # Document management
│   │   ├── 📄 transaction_views.py   # Transaction management
│   │   ├── 📄 subscription.py        # Subscription management
│   │   └── 📄 onboarding_subscription.py  # Onboarding subscription flow
│   ├── 📁 services/                  # Business logic services
│   │   └── 📄 stripe_service.py      # Stripe integration
│   ├── 📁 middleware/                # Custom middleware
│   │   ├── 📄 two_factor_middleware.py
│   │   ├── 📄 organization_context.py
│   │   ├── 📄 subscription_middleware.py  # Subscription enforcement
│   │   └── 📄 rate_limit.py
│   ├── 📁 management/commands/       # Django management commands
│   │   └── 📄 setup_stripe_plans.py  # Initialize subscription plans
│   └── 📄 permissions.py             # Permission system
├── 📁 audit/                         # Audit logging
├── 📁 templates/                     # HTML templates
├── 📁 static/                        # Static assets
└── 📁 waafir/                       # Django settings
```

## 👥 User Workflows & Where to Find Code

### Startup User Workflow
1. **Registration** → `core/views/auth.py` → `register_user()`
2. **Onboarding** → `core/views/onboarding.py` → Complete company setup
3. **Accept NDA** → `core/views/onboarding.py` → `onboarding_step_two()`
4. **Choose Subscription** → `core/views/onboarding_subscription.py` → `onboarding_subscription()`
5. **Stripe Checkout** → `core/services/stripe_service.py` → `create_checkout_session()`
6. **Complete KYC** → `core/views/onboarding.py` → `onboarding_step_three()`
7. **Create Transaction** → `core/views/transaction_views.py` → `TransactionViewSet.create()`
8. **Upload Documents** → `core/views/dataroom.py` → `upload_document()`
9. **Invite Investors** → `core/views/transaction_views.py` → `invite_investors()`
10. **Track Commitments** → `core/views/transaction_views.py` → `TransactionViewSet.commitments`
11. **Manage Subscription** → `core/views/subscription.py` → `subscription_management()`

### Investor User Workflow
1. **Registration** → `core/views/auth.py` → `register_user()`
2. **Onboarding** → `core/views/onboarding.py` → Investment firm setup
3. **Accept NDA** → `core/views/onboarding.py` → `onboarding_step_two()` → **Skip subscription**
4. **Complete KYC** → `core/views/onboarding.py` → `onboarding_step_three()`
5. **Access Transactions** → `core/views/transaction_views.py` → `TransactionViewSet.list()`
6. **Review Documents** → `core/views/dataroom.py` → `dataroom_view()`
7. **Make Commitments** → `core/views/transaction_views.py` → `create_commitment()`

### Admin User Workflow
1. **User Management** → Django Admin (`/admin/`) + `core/admin.py`
2. **Transaction Oversight** → `core/views/admin_views.py`
3. **Document Management** → `core/views/dataroom.py` → Admin functions
4. **System Monitoring** → `audit/` app for logging

### Key View Files & What They Do

**Authentication** (`core/views/auth.py`):
- `login_user()`: Handle user login with 2FA
- `register_user()`: User registration and business profile creation
- `logout_user()`: Session cleanup

**Dataroom** (`core/views/dataroom.py`):
- `dataroom_view()`: Main document management interface
- `upload_document()`: File upload with validation and S3 storage
- `upload_new_version()`: Version control for existing documents
- `download_document()`: Secure document download

**Transactions** (`core/views/transaction_views.py`):
- `TransactionViewSet`: REST API for transaction CRUD operations
- `invite_investors()`: Send investor invitations
- `create_commitment()`: Record investment commitments
- `upload_documents()`: Link documents to transactions

**Onboarding** (`core/views/onboarding.py`):
- `company_choice()`: Business profile type selection
- `business_profile_form()`: Company details form
- `get_presigned_url()`: Direct S3 upload for onboarding documents

**Subscription Management** (`core/views/subscription.py`):
- `subscription_management()`: Main subscription dashboard
- `create_checkout_session()`: Create Stripe Checkout for new subscriptions
- `create_portal_session()`: Open Stripe Customer Portal
- `stripe_webhook()`: Handle Stripe webhook events

**Onboarding Subscription** (`core/views/onboarding_subscription.py`):
- `onboarding_subscription()`: Mandatory subscription selection during onboarding
- `onboarding_create_checkout()`: Create checkout session during onboarding
- `onboarding_subscription_success()`: Handle successful subscription creation

**Stripe Service** (`core/services/stripe_service.py`):
- `create_checkout_session()`: Create Stripe Checkout with trial
- `create_customer_portal_session()`: Create Customer Portal session
- `handle_webhook()`: Process Stripe webhook events

## 🔧 Development Guide - Where to Modify What

### Common Modifications & Where to Find Code

**Want to modify file upload behavior?**
- **Storage limits**: `core/models/dataroom.py` → `storage_limit`, `max_file_size` fields
- **Upload validation**: `core/views/dataroom.py` → `upload_document()` (line 380)
- **S3 upload logic**: `core/utils/s3_utils.py` → `upload_dataroom_file_to_s3()`
- **File type validation**: `core/utils/document_utils.py` → `get_mime_type_from_file()`

**Want to modify transaction/fundraising logic?**
- **Transaction creation**: `core/views/transaction_views.py` → `TransactionViewSet.create()`
- **Investor invitations**: `core/views/transaction_views.py` → `invite_investors()`
- **Commitment tracking**: `core/models/transaction/investor_commitment.py`
- **Transaction types**: `core/models/transaction/transaction.py` → `TRANSACTION_TYPE_CHOICES`

**Want to modify permissions?**
- **Role-based permissions**: `core/permissions.py` → All permission functions
- **Document permissions**: `core/models/document_access.py`
- **Transaction permissions**: `core/models/transaction/transaction_access.py`

**Want to modify user management?**
- **User registration**: `core/views/auth.py` → `register_user()`
- **Business profile creation**: `core/views/onboarding.py` → `business_profile_form()`
- **User roles**: `core/models/user_business_profile.py` → `role` field choices

**Want to modify subscription features?**
- **Plan definitions**: `core/models/subscription.py` → `SubscriptionPlan` model
- **Usage limits**: `core/models/subscription.py` → `Subscription` model limits
- **Subscription enforcement**: `core/middleware/subscription_middleware.py`
- **Stripe integration**: `core/services/stripe_service.py`
- **Subscription UI**: `templates/subscription/` and `templates/onboarding/subscription.html`
- **Plan setup**: `core/management/commands/setup_stripe_plans.py`

**Want to modify the UI?**
- **Main layout**: `templates/base.html`
- **Dataroom interface**: `templates/dataroom/`
- **Transaction interface**: `templates/transactions/`
- **Authentication**: `templates/auth/`

### Adding New Features

**1. Adding a New Document Type:**
```python
# 1. Update core/models/document.py
DOCUMENT_TYPE_CHOICES = [
    ('FINANCIAL', 'Financial'),
    ('LEGAL', 'Legal'),
    ('YOUR_NEW_TYPE', 'Your New Type'),  # Add here
]

# 2. Update core/utils/document_utils.py
def get_document_icon_class(document_type):
    icon_map = {
        'FINANCIAL': 'fas fa-chart-line',
        'LEGAL': 'fas fa-gavel',
        'YOUR_NEW_TYPE': 'fas fa-your-icon',  # Add here
    }
    return icon_map.get(document_type, 'fas fa-file')

# 3. Update templates to handle new type
```

**2. Adding a New Transaction Type:**
```python
# 1. Update core/models/transaction/transaction.py
TRANSACTION_TYPE_CHOICES = [
    ('EQUITY', 'Equity'),
    ('CONVERTIBLE_DEBT', 'Convertible Debt'),
    ('YOUR_NEW_TYPE', 'Your New Type'),  # Add here
]

# 2. Update transaction creation forms in templates
# 3. Add any type-specific logic in core/views/transaction_views.py
```

**3. Adding New User Roles:**
```python
# 1. Update core/models/user_business_profile.py
ROLE_CHOICES = [
    ('OWNER', 'Owner'),
    ('ADMIN', 'Admin'),
    ('MEMBER', 'Member'),
    ('VIEWER', 'Viewer'),
    ('YOUR_NEW_ROLE', 'Your New Role'),  # Add here
]

# 2. Update core/permissions.py with new role logic
def is_your_new_role(user, business_profile):
    return user.user_business_profiles.filter(
        business_profile=business_profile,
        role='YOUR_NEW_ROLE',
        is_active=True
    ).exists()

# 3. Update permission functions to include new role
```

**4. Adding New File Storage Options:**
```python
# 1. Create new utility in core/utils/
# 2. Update core/views/dataroom.py upload_document() to use new storage
# 3. Update settings.py with new storage configuration
```

## 📊 Key Models & Relationships Explained

### Core Models & What They Do

**User Management:**
- `CustomUser`: Base user model (email-based authentication)
- `BusinessProfile`: Organization (startup or investor firm)
- `UserBusinessProfile`: Many-to-many relationship with roles

**Document System:**
- `Dataroom`: Document container (1 per BusinessProfile)
- `Document`: Files/folders with hierarchical structure
- `DocumentVersion`: Version history for each document
- `DocumentAccess`: Permission system for individual documents

**Transaction System:**
- `Transaction`: Fundraising round (Series A, Seed, etc.)
- `TransactionAccess`: Investor invitations and permissions
- `InvestorCommitment`: Investment amounts committed by investors
- `TransactionDocument`: Links documents to specific transactions
- `TransactionInvestorDocumentPermission`: Granular document permissions per investor

### Key Relationships
```
CustomUser (1) ←→ (M) UserBusinessProfile (M) ←→ (1) BusinessProfile
BusinessProfile (1) ←→ (1) Dataroom (1) ←→ (M) Document
Document (1) ←→ (M) DocumentVersion
BusinessProfile (1) ←→ (M) Transaction
Transaction (1) ←→ (M) TransactionAccess (M) ←→ (1) BusinessProfile
Transaction (1) ←→ (M) InvestorCommitment (M) ←→ (1) BusinessProfile
Transaction (1) ←→ (M) TransactionDocument (M) ←→ (1) Document
```

### Database Migrations

```bash
# Create migration
python manage.py makemigrations

# Apply migration
python manage.py migrate

# Check migration status
python manage.py showmigrations
```

### Testing

```bash
# Run tests
python manage.py test

# Run specific test
python manage.py test core.tests.test_new_feature

# Run with coverage
coverage run --source='.' manage.py test
coverage report
```

### Stripe Integration Testing

```bash
# Test webhook events
stripe trigger checkout.session.completed
stripe trigger customer.subscription.updated
stripe trigger invoice.payment_failed
stripe trigger customer.subscription.deleted

# Test webhook forwarding
stripe listen --forward-to localhost:8000/api/stripe/webhook/

# Test Stripe CLI
stripe --version
stripe config --list
```

## 🔐 Security Features & Implementation

### Authentication & Authorization
- **Email-based login**: No usernames, email as unique identifier
- **Two-factor authentication**: OTP sent via email for sensitive operations
- **Session management**: Business profile context stored in session
- **Rate limiting**: Prevents brute force attacks on login

### Data Protection
- **Encryption at rest**: Sensitive data encrypted using Fernet
- **Secure file storage**: AWS S3 with presigned URLs
- **Permission inheritance**: Document permissions inherit from transaction level
- **Audit logging**: All actions logged in `audit/` app

### File Security
- **S3 bucket structure**: Logical folders per business profile
- **Presigned URLs**: Time-limited access to files
- **Document watermarking**: Optional watermarking for sensitive documents
- **Access control**: Granular permissions per document/folder

## 📝 Useful Commands & Debugging

### Development Commands
```bash
# Development
docker-compose up -d                    # Start services
docker-compose down                     # Stop services
docker-compose logs waafir-app         # View app logs
docker-compose exec waafir-app bash    # Access container

# Django
python manage.py migrate               # Run migrations
python manage.py collectstatic         # Collect static files
python manage.py createsuperuser       # Create admin user
python manage.py shell                 # Django shell

# Database
docker-compose exec postgres psql -U waafir_user -d waafir_dev  # Access DB
```

### Debugging Common Issues

**1. File Upload Issues:**
```bash
# Check S3 configuration
docker-compose exec waafir-app python manage.py shell
>>> from django.conf import settings
>>> print(settings.AWS_STORAGE_BUCKET_NAME)
>>> print(settings.AWS_ACCESS_KEY_ID)

# Test S3 connection
>>> from core.utils.s3_utils import get_s3_client
>>> client = get_s3_client()
>>> client.list_buckets()
```

**2. Permission Issues:**
```bash
# Check user permissions
>>> from core.models import CustomUser, BusinessProfile
>>> user = CustomUser.objects.get(email='user@example.com')
>>> profile = BusinessProfile.objects.get(company_name='Company')
>>> from core.permissions import can_modify_documents
>>> can_modify_documents(user, profile)
```

**3. Transaction Issues:**
```bash
# Check transaction access
>>> from core.models import Transaction, TransactionAccess
>>> transaction = Transaction.objects.get(id=1)
>>> access = TransactionAccess.objects.filter(transaction=transaction)
>>> for a in access: print(f"{a.email} - {a.can_view}")
```

### Environment Variables Reference

**Required for Development:**
```env
# Database
DB_HOST=postgres
DB_NAME=waafir_dev
DB_USER=waafir_user
DB_PASSWORD=waafir_dev_password
DB_PORT=5432

# Django
SECRET_KEY=your-development-secret-key
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1,0.0.0.0

# AWS (can use dummy values for dev)
AWS_ACCESS_KEY_ID=dummy_access_key
AWS_SECRET_ACCESS_KEY=dummy_secret_key
AWS_STORAGE_BUCKET_NAME=waafir-dev-bucket

# Security
ENCRYPTION_KEY=your-32-character-encryption-key
```

## 🚀 Deployment

### Production Environment Variables
```env
# Security
SECRET_KEY=your-production-secret-key
ENCRYPTION_KEY=your-production-encryption-key
DEBUG=False
ALLOWED_HOSTS=yourdomain.com

# Database (AWS RDS)
DB_HOST=your-rds-endpoint.amazonaws.com
DB_NAME=waafir_production
DB_USER=waafir_prod_user
DB_PASSWORD=secure-password

# AWS S3
AWS_ACCESS_KEY_ID=your-production-key
AWS_SECRET_ACCESS_KEY=your-production-secret
AWS_STORAGE_BUCKET_NAME=waafir-prod-documents

# Email (AWS SES)
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=email-smtp.us-east-1.amazonaws.com
```

### Docker Production
```bash
# Build production image
docker build -f docker/Dockerfile -t waafir-prod .

# Run production container
docker run -d \
  -p 8000:8000 \
  --env-file .env.production \
  --name waafir-prod \
  --restart unless-stopped \
  waafir-prod
```

---

## 🧪 Complete Testing Guide

### Quick Test Checklist

**✅ Basic Functionality:**
- [ ] User registration and login
- [ ] Business profile creation
- [ ] Document upload and management
- [ ] Transaction creation and management
- [ ] Investor invitation process

**✅ Stripe Integration:**
- [ ] Subscription plan selection during onboarding
- [ ] Stripe Checkout with 7-day trial
- [ ] Webhook processing (use `stripe trigger` commands)
- [ ] Subscription management via Customer Portal
- [ ] Usage enforcement based on plan limits
- [ ] Trial expiration handling

**✅ End-to-End User Journey:**
- [ ] New user: Register → Onboard → Subscribe → Use features
- [ ] Existing user: Login → Manage subscription → Use features
- [ ] Trial user: Full access during trial → Conversion after trial
- [ ] Expired user: Blocked access → Renewal process

### Testing Commands

```bash
# 1. Start the application
docker-compose up -d

# 2. Set up Stripe (in separate terminal)
stripe listen --forward-to localhost:8000/api/stripe/webhook/

# 3. Test webhook events
stripe trigger checkout.session.completed
stripe trigger invoice.payment_failed

# 4. Test subscription management
# Go to http://localhost:8000/subscription/
# Test plan selection, Customer Portal, usage limits

# 5. Test onboarding flow
# Register new user at http://localhost:8000/register/
# Complete full onboarding with subscription
```

### Common Test Scenarios

1. **New User Onboarding**: Register → Complete profile → Accept NDA → **Choose subscription** → Complete KYC
2. **Trial Period**: Use all features during 7-day trial
3. **Payment Success**: Simulate successful payment after trial
4. **Payment Failure**: Simulate failed payment and verify blocking
5. **Plan Changes**: Test upgrading/downgrading plans
6. **Usage Limits**: Test storage, user, and transaction limits

**Ready to develop?** 

1. **Start with user workflows** above to understand the application flow
2. **Explore the models** in `core/models/` to understand data structure  
3. **Check the views** in `core/views/` to see how everything connects
4. **Use the modification guide** above to find where to make changes
5. **Test with Docker** using the setup guide below
6. **Test Stripe integration** using the testing guide above