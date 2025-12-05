# Waafir Developer Onboarding Guide

A comprehensive checklist to explore and understand the entire Waafir application. Follow this guide to get hands-on experience with all features and understand the complete user journey.

## 🚀 Quick Start

### 1. Setup & Access
```bash
# Start the application
docker-compose up -d

# Check if everything is running
docker-compose ps

# Access the application
# Main App: http://localhost:8000
# Admin: http://localhost:8000/admin
```

### 2. Default Credentials
- **Admin**: `admin@waafir.com` / `admin123`
- **Demo User**: `demo@waafir.com` / `demo123`

### 3. Stripe Integration Setup (Required for Testing)
Before testing the full application, you need to set up Stripe integration:

1. **Install Stripe CLI** (for local webhook testing):
   ```bash
   # macOS
   brew install stripe/stripe-cli/stripe
   
   # Windows/Linux - Download from:
   # https://github.com/stripe/stripe-cli/releases
   ```

2. **Login to Stripe**:
   ```bash
   stripe login
   ```

3. **Set up Environment Variables**:
   Add to your `.env` file:
   ```env
   # Stripe Configuration
   STRIPE_PUBLIC_KEY=pk_test_your_public_key_here
   STRIPE_SECRET_KEY=sk_test_your_secret_key_here
   STRIPE_WEBHOOK_SECRET=whsec_you_will_get_this_from_stripe_cli
   ```

4. **Create Stripe Products & Prices**:
   - Go to [Stripe Dashboard](https://dashboard.stripe.com)
   - Create 3 products: Basic ($29), Premium ($99), Enterprise ($299)
   - Create monthly recurring prices for each
   - Copy the Price IDs (they look like `price_1ABC123...`)

5. **Update Price IDs in Code**:
   Edit `core/management/commands/setup_stripe_plans.py` and replace placeholder price IDs with your actual Stripe price IDs.

6. **Set up Database and Plans**:
   ```bash
   python manage.py makemigrations core
   python manage.py migrate
   python manage.py setup_stripe_plans
   ```

7. **Start Webhook Forwarding** (in a separate terminal):
   ```bash
   stripe listen --forward-to localhost:8000/api/stripe/webhook/
   ```
   Copy the webhook secret (starts with `whsec_`) to your `.env` file.

---

## 📋 Complete Exploration Checklist

### Phase 1: Understanding the Foundation (15 minutes)

#### ✅ 1.1 Admin Overview
**Goal**: Understand the platform from an admin perspective

1. **Login as Admin**
   - Go to http://localhost:8000/admin
   - Login with `admin@waafir.com` / `admin123`
   - Explore the Django admin interface

2. **Explore Core Models**
   - Navigate to **Core** section
   - Check out:
     - `Custom Users` - See user management
     - `Business Profiles` - See startup/investor organizations
     - `User Business Profiles` - See user-organization relationships
     - `Datarooms` - See document storage containers
     - `Documents` - See file management
     - `Transactions` - See fundraising rounds
     - `Transaction Access` - See investor invitations
     - `Investor Commitments` - See investment tracking

3. **Admin Capabilities**
   - Try creating a new user
   - Try creating a new business profile
   - Check the audit logs in the **Audit** section

**Key Learning**: Understand the data model and admin capabilities

---

### Phase 2: Startup User Journey

#### ✅ 2.1 Startup Registration & Onboarding
**Goal**: Experience the startup user registration and setup process

1. **Register as Startup**
   - Go to http://localhost:8000/register/
   - Create account with email: `startup@example.com`
   - Complete the registration form

2. **Complete Onboarding**
   - Choose "Startup" as business profile type
   - Fill out company information:
     - Company Name: "TechCorp Inc"
     - Business Segment: "Early Stage"
     - Team Size: "5-10"
     - Founded Date: "2023-01-01"
     - Address: "123 Tech Street, San Francisco, CA"
     - Website: "https://techcorp.com"
   - Upload company documents (use dummy files)

3. **Accept Terms of Use (NDA)**
   - Read and accept the platform NDA
   - This step is mandatory before continuing

4. **Choose Subscription Plan (MANDATORY for Startups)**
   - **Startups**: You'll be redirected to subscription selection
   - **Investors**: Subscription step is automatically skipped
   - Choose a plan (Basic, Premium, or Enterprise)
   - All plans include a 7-day free trial
   - Use test card: `4242 4242 4242 4242` (any future date, any CVC)
   - Complete the Stripe Checkout process
   - You'll be redirected back to continue onboarding

5. **Complete KYC/AML (Optional)**
   - Fill out KYC information (optional but recommended)
   - Upload required documents
   - Or skip for now and complete later

6. **Explore Startup Dashboard**
   - Check the home dashboard
   - Notice the business profile context in the session
   - Explore the navigation menu
   - Notice subscription status and usage information

**Key Learning**: Understand startup onboarding flow and business profile creation

#### ✅ 2.2 Document Management (Dataroom)
**Goal**: Understand how startups manage and organize documents

1. **Access Dataroom**
   - Navigate to **Dataroom** from the main menu
   - Notice the folder structure (initially empty)

2. **Create Folder Structure**
   - Create folders: "Financials", "Legal", "Marketing", "Technical"
   - Create subfolders: "Financials/Models", "Legal/Contracts"

3. **Upload Documents**
   - Upload sample files to different folders:
     - `financial_model.xlsx` to Financials/Models
     - `term_sheet.pdf` to Legal/Contracts
     - `pitch_deck.pdf` to Marketing
     - `technical_specs.pdf` to Technical
   - Try uploading multiple files at once
   - Try uploading a file with the same name (should create new version)

4. **Document Operations**
   - Try moving documents between folders
   - Try archiving a document
   - Try downloading a document
   - Check document version history

5. **Storage Management**
   - Notice the storage usage indicator
   - Check the storage limit settings
   - Try uploading a large file to test limits

**Key Learning**: Understand document hierarchy, version control, and storage management

#### ✅ 2.3 Transaction Creation (Fundraising)
**Goal**: Understand how startups create and manage fundraising rounds

1. **Create a Transaction**
   - Navigate to **Transactions** from the main menu
   - Click "Create New Transaction"
   - Fill out transaction details:
     - Transaction Type: "Equity"
     - Target Size: "$2,000,000"
     - Currency: "USD"
     - Target Closing Date: "2024-06-01"
   - Save the transaction

2. **Link Documents to Transaction**
   - Go to the transaction detail page
   - Click "Add Documents"
   - Select relevant documents from your dataroom
   - Link them to the transaction

3. **Transaction Management**
   - Try editing transaction details
   - Check the transaction status
   - Explore transaction settings

**Key Learning**: Understand fundraising round creation and document linking

#### ✅ 2.4 Investor Invitation Process
**Goal**: Understand how startups invite investors to transactions

1. **Invite Investors**
   - Go to your transaction detail page
   - Click "Invite Investors"
   - Add investor emails:
     - `investor1@vc.com`
     - `investor2@angel.com`
     - `investor3@fund.com`
   - Set permissions for each investor
   - Send invitations

2. **Manage Investor Access**
   - Check the "Investor Access" tab
   - Try modifying investor permissions
   - Try removing an investor

3. **Track Commitments**
   - Check if any investors have made commitments
   - View the commitment tracking dashboard

**Key Learning**: Understand investor invitation workflow and access management

---

### Phase 3: Investor User Journey

#### ✅ 3.1 Investor Registration & Setup
**Goal**: Experience the investor user registration and setup process

1. **Register as Investor**
   - Open a new browser/incognito window
   - Go to http://localhost:8000/register/
   - Create account with email: `investor@vc.com`
   - Complete the registration form

2. **Complete Investor Onboarding**
   - Choose "Investor" as business profile type
   - Fill out investment firm information:
     - Company Name: "Venture Capital Partners"
     - Business Segment: "Growth"
     - Team Size: "20-50"
     - Founded Date: "2015-01-01"
     - Address: "456 Investment Ave, New York, NY"
     - Website: "https://vcpartners.com"
   - Accept Terms of Use (NDA)
   - **Subscription step is automatically skipped** - investors get free plan
   - Complete KYC (optional)

**Key Learning**: Understand investor onboarding and automatic free plan assignment

#### ✅ 3.2 Investor Transaction Access
**Goal**: Understand how investors access and interact with transactions

1. **Check for Invitations**
   - Login as the investor you just created
   - Check if you received any transaction invitations
   - If not, go back to startup account and invite this investor

2. **Access Transaction**
   - Click on the transaction invitation
   - Explore the transaction details
   - Check the target amount, closing date, etc.

3. **Review Documents**
   - Navigate to the "Documents" tab
   - Try viewing different documents
   - Check if you can download documents (based on permissions)
   - Try accessing documents you don't have permission for

4. **Make Investment Commitment**
   - Go to the "Commitments" tab
   - Make a commitment:
     - Amount: "$500,000"
     - Add notes: "Interested in Series A round"
   - Submit the commitment

**Key Learning**: Understand investor access, document review, and commitment process

#### ✅ 3.4 Subscription Management Testing
**Goal**: Test subscription features and trial functionality

1. **Test Subscription Management**
   - Login as startup user
   - Go to **Subscription** from the main menu
   - Check current plan details and usage statistics
   - Test the "Manage Subscription" button (opens Stripe Customer Portal)

2. **Test Usage Enforcement**
   - Try uploading files to test storage limits
   - Try creating transactions to test transaction limits
   - Try inviting users to test user limits (startup users only; investors unlimited)
   - Notice how limits are enforced based on your plan
   - **Bandwidth limits apply only to downloads, not uploads**

3. **Test Trial Expiration (Simulation)**
   ```bash
   # In a separate terminal, simulate webhook events
   stripe trigger invoice.payment_failed  # Simulate payment failure
   stripe trigger customer.subscription.updated  # Simulate subscription update
   ```

4. **Test Subscription Upgrade/Downgrade**
   - Use Stripe Customer Portal to change plans
   - Check how usage limits update in real-time
   - Test different plan features

**Key Learning**: Understand subscription enforcement and trial management

#### ✅ 3.3 Investor Document Management
**Goal**: Understand how investors manage their own documents

1. **Access Investor Dataroom**
   - Navigate to **Dataroom** from investor account
   - Notice this is separate from startup dataroom

2. **Create Portfolio Structure**
   - Create folders: "Portfolio Companies", "Due Diligence", "Reports"
   - Upload sample documents to organize investor materials

3. **Document Operations**
   - Try the same operations as startup (upload, move, archive)
   - Notice the separate storage and limits

**Key Learning**: Understand that investors have their own document storage

---

### Phase 4: Multi-User Scenarios

#### ✅ 4.1 User Role Management
**Goal**: Understand how multiple users can work within the same organization

1. **Add Team Members to Startup**
   - Login as startup user
   - Go to **User Management** (if available) or use admin
   - Invite additional users to your business profile:
     - `team1@techcorp.com` (Admin role)
     - `team2@techcorp.com` (Member role)
     - `team3@techcorp.com` (Viewer role)

2. **Test Different Roles**
   - Login as each team member
   - Try different operations:
     - **Admin**: Should be able to manage users, transactions
     - **Member**: Should be able to edit documents, limited transaction access
     - **Viewer**: Should have read-only access

**Key Learning**: Understand role-based permissions and multi-user collaboration

#### ✅ 4.2 Cross-Organization Access
**Goal**: Understand how users can belong to multiple organizations

1. **Create Second Business Profile**
   - Login as startup user
   - Try creating a second business profile (if allowed)
   - Or use admin to create another business profile for the same user

2. **Switch Between Organizations**
   - Notice how the session manages active business profile
   - Try switching between different business profiles
   - Check how data is scoped to the active profile

**Key Learning**: Understand multi-organization user management

---

### Phase 5: Advanced Features

#### ✅ 5.1 Document Version Control
**Goal**: Understand document versioning and history

1. **Create Document Versions**
   - Login as startup user
   - Go to dataroom
   - Upload a document
   - Upload a new version of the same document
   - Check version history

2. **Version Management**
   - Try reverting to a previous version
   - Check how versions are linked to transactions
   - Test version-specific permissions

**Key Learning**: Understand document version control system

#### ✅ 5.2 Transaction Document Permissions
**Goal**: Understand granular document permissions within transactions

1. **Set Document-Specific Permissions**
   - Go to a transaction with linked documents
   - Try setting different permissions for different documents
   - Test investor access with different permission levels

2. **Permission Inheritance**
   - Check how document permissions inherit from transaction level
   - Test permission overrides

**Key Learning**: Understand granular permission system

#### ✅ 5.3 Security Features
**Goal**: Understand security and audit features

1. **Two-Factor Authentication**
   - Try enabling 2FA on your account
   - Test the 2FA flow

2. **Audit Logs**
   - Login as admin
   - Check audit logs for user activities
   - Look for document access, transaction modifications, etc.

3. **Session Management**
   - Test session timeout
   - Check business profile switching
   - Test logout functionality

**Key Learning**: Understand security measures and audit capabilities

---

### Phase 6: Technical Exploration

#### ✅ 6.1 Database Exploration
**Goal**: Understand the database structure and relationships

1. **Access Database**
   ```bash
   docker-compose exec postgres psql -U waafir_user -d waafir_dev
   ```

2. **Explore Key Tables**
   ```sql
   -- Check users and business profiles
   SELECT u.email, bp.company_name, bp.user_profile_type 
   FROM core_customuser u 
   JOIN core_userbusinessprofile ubp ON u.id = ubp.user_id 
   JOIN core_businessprofile bp ON ubp.business_profile_id = bp.id;

   -- Check transactions and commitments
   SELECT t.id, bp.company_name, t.target_size, t.status
   FROM core_transaction t
   JOIN core_businessprofile bp ON t.startup_id = bp.id;

   -- Check document storage
   SELECT d.document_name, d.size, dr.name as dataroom_name
   FROM core_document d
   JOIN core_dataroom dr ON d.dataroom_id = dr.id;
   ```

**Key Learning**: Understand database relationships and data flow

#### ✅ 6.2 Code Structure Exploration
**Goal**: Understand the codebase organization

1. **Explore Key Files**
   - `core/models/` - Check the model definitions
   - `core/views/` - Check the view implementations
   - `core/permissions.py` - Check permission logic
   - `core/utils/` - Check utility functions

2. **Trace a User Action**
   - Pick an action (e.g., document upload)
   - Trace it from frontend → view → model → database
   - Check the S3 upload process

**Key Learning**: Understand code organization and data flow

#### ✅ 6.3 API Exploration
**Goal**: Understand the REST API structure

1. **Check API Endpoints**
   - Look at `core/urls.py` for URL patterns
   - Check `core/views/transaction_views.py` for API views
   - Try accessing API endpoints directly

2. **Test API Responses**
   - Use browser dev tools to check API calls
   - Look at JSON responses
   - Check error handling

**Key Learning**: Understand API structure and responses

---
