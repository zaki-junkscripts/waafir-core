# Waafir Application - Comprehensive Testing Checklist

## Pre-Production Checklist

### Environment Configuration
- [ ] Set `DEBUG=False` in production environment
- [ ] Configure `ALLOWED_HOSTS` with your domain
- [ ] Set `CSRF_TRUSTED_ORIGINS` with your domain
- [ ] Enable secure cookies: `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`
- [ ] Configure HTTPS redirect: `SECURE_SSL_REDIRECT=True`
- [ ] Set up logging to file with appropriate rotation
- [ ] Verify static files are being served correctly (WhiteNoise or CDN)

### Stripe Production Setup
- [ ] Get production Stripe Public Key from Stripe Dashboard
- [ ] Get production Stripe Secret Key from Stripe Dashboard
- [ ] Create live Stripe Products and Prices (IDs will be different from test)
- [ ] Update `SubscriptionPlan` records in production database with live price IDs
- [ ] Create webhook endpoint in Stripe Dashboard:
  - [ ] Endpoint URL: `https://yourdomain.com/api/stripe/webhook/`
  - [ ] Subscribe to events:
    - [ ] `checkout.session.completed`
    - [ ] `customer.subscription.updated`
    - [ ] `customer.subscription.deleted`
    - [ ] `invoice.payment_failed`
    - [ ] `invoice.payment_succeeded`
    - [ ] `invoice_payment.paid` (new Stripe API event)
  - [ ] Copy webhook signing secret to `STRIPE_WEBHOOK_SECRET` environment variable
- [ ] Test webhook endpoint is accessible from Stripe (use Stripe CLI: `stripe listen --forward-to https://yourdomain.com/api/stripe/webhook/`)

---

## Authentication & User Onboarding

### User Registration
- [ ] Register new user with email
- [ ] Verify email confirmation sent
- [ ] Complete email verification
- [ ] Login with credentials

### User Login
- [ ] Login with correct credentials
- [ ] Test incorrect password shows error
- [ ] Test non-existent user shows error
- [ ] Test logout functionality

### Two-Factor Authentication
- [ ] Login triggers 2FA email
- [ ] Enter OTP code correctly → access granted
- [ ] Enter wrong OTP code → error shown
- [ ] Test resend OTP functionality
- [ ] Verify OTP expires after timeout

### Password Reset
- [ ] Request password reset from login page
- [ ] Verify reset email received
- [ ] Click reset link (opens form)
- [ ] Enter new password
- [ ] Login with new password
- [ ] Verify old password no longer works

### Onboarding Flow
- [ ] **Step 1: Business Profile**
  - [ ] Upload business documents
  - [ ] Enter business information
  - [ ] Submit form
  - [ ] Verify progression to next step

- [ ] **Step 2: Terms of Use (NDA)**
  - [ ] Read NDA content
  - [ ] Accept terms checkbox
  - [ ] Sign NDA
  - [ ] Verify progression to subscription step

- [ ] **Step 3: Subscription Selection**
  - [ ] If profile type is Startup: subscription is mandatory
  - [ ] If profile type is Investor: subscription step is skipped automatically
  - [ ] View all available plans (Startup only)
  - [ ] Select plan (Startup only)
  - [ ] Click subscribe button (Startup only)
  - [ ] Redirected to Stripe Checkout (Startup only)

- [ ] **After Payment**
  - [ ] Complete Stripe checkout
  - [ ] Redirected to success page
  - [ ] Subscription shows in management page
  - [ ] Can proceed to next onboarding step

- [ ] **Step 4: KYC/Additional Setup**
  - [ ] Complete KYC information
  - [ ] Upload KYC documents
  - [ ] Submit form
  - [ ] Should reach dashboard/home

---

## Subscription Management

### Viewing Current Subscription
- [ ] Navigate to Subscription page (`/subscription/`)
- [ ] Current plan displays correctly
- [ ] Status badge shows correct state (active/canceled)
- [ ] Next billing date displays
- [ ] Usage summary shows:
  - [ ] Storage usage bar
  - [ ] Users count (Startup users only; investors excluded)
  - [ ] Transactions count

### Upgrading Subscription (User has active subscription)
- [ ] Click "Subscribe" button on a different plan card
- [ ] Should redirect to Stripe Customer Portal
- [ ] Portal shows plan change interface
- [ ] Select upgrade option
- [ ] Confirm prorated charge (only difference, not full amount)
- [ ] Complete payment in portal
- [ ] Return to website
- [ ] Refresh subscription page
- [ ] New plan displays correctly
- [ ] Status still shows as active

### Downgrading Subscription
- [ ] Click "Subscribe" on lower tier plan
- [ ] Redirected to Customer Portal
- [ ] Select downgrade option
- [ ] Verify downgrade scheduled for period end
- [ ] Return to website
- [ ] Check that downgrade is scheduled (not immediate)

### Cancel Subscription
- [ ] Click "Manage Subscription" button
- [ ] Portal opens
- [ ] Cancel subscription option present
- [ ] Cancel at period end (test this flow)
- [ ] Cancel immediately (test this flow)
- [ ] Return to website
- [ ] Refresh page
- [ ] Status updated to "canceled"

### Subscription Usage Details
- [ ] Navigate to Usage Details page
- [ ] Displays current usage:
  - [ ] Storage usage
  - [ ] Bandwidth usage (downloads only; uploads do not count)
  - [ ] User count (Startup users only; investors excluded)
  - [ ] Transaction count
- [ ] Recent usage logs visible (if any)
- [ ] Usage resets correctly on new billing period

### Billing History
- [ ] Navigate to Billing History page
- [ ] Page loads without errors
- [ ] Shows current subscription information
- [ ] Placeholder for future invoice integration

### Plan Comparison
- [ ] Navigate to Plan Comparison page
- [ ] All plans displayed side-by-side
- [ ] Features clearly listed for each tier
- [ ] Current plan highlighted
- [ ] Upgrade/downgrade buttons work

---

## Dataroom Management

### Document Upload
- [ ] Navigate to Dataroom
- [ ] Upload single document
- [ ] Verify document appears in list
- [ ] Upload multiple documents at once
- [ ] Verify all documents appear
- [ ] Upload document to specific folder
- [ ] Verify document appears in folder

### Document Organization
- [ ] Create new folder
- [ ] Move document to folder
- [ ] Rename document
- [ ] Delete document (with confirmation)
- [ ] Archive document
- [ ] View archived documents
- [ ] Unarchive document

### Document Access & Sharing
- [ ] Share document with team member
- [ ] Share document via link
- [ ] Accept shared document invitation
- [ ] Reject shared document invitation
- [ ] Update document permissions
- [ ] Remove document access
- [ ] Revoke shared link

### Document Preview & Download
- [ ] Preview document (PDF viewer)
- [ ] Download document
- [ ] Download specific version
- [ ] Test watermark on downloaded file (if enabled)
- [ ] Test encryption on downloaded file (if enabled)

### Document Versioning
- [ ] Upload new version of document
- [ ] View version history
- [ ] Download specific version
- [ ] Request document version (as investor)
- [ ] Upload new version for request
- [ ] Archive specific version

### Document Search
- [ ] Search by document name
- [ ] Search archived documents
- [ ] Filter by document type
- [ ] Clear search results

### Favorites
- [ ] Mark document as favorite
- [ ] View favorites section
- [ ] Remove from favorites
- [ ] Bulk toggle favorites

### Bulk Operations
- [ ] Select multiple documents
- [ ] Bulk archive
- [ ] Bulk toggle favorites
- [ ] Verify bulk operations complete successfully

---

## Transaction Management

### Create Transaction
- [ ] Click "Create Transaction"
- [ ] Fill in transaction details
- [ ] Upload initial documents
- [ ] Assign investors
- [ ] Set permissions
- [ ] Submit transaction
- [ ] Verify transaction appears in list

### Edit Transaction
- [ ] Open existing transaction
- [ ] Update transaction details
- [ ] Add/remove documents
- [ ] Modify investor list
- [ ] Update permissions
- [ ] Save changes
- [ ] Verify changes reflected

### Transaction Status Management
- [ ] Activate transaction
- [ ] Deactivate transaction
- [ ] Complete transaction
- [ ] Verify status updates correctly

### Document Management in Transactions
- [ ] Upload documents to transaction
- [ ] Preview documents within transaction
- [ ] Download documents
- [ ] Remove documents
- [ ] Set document-level permissions

### Investor Management
- [ ] Invite investors to transaction
- [ ] Search for investors
- [ ] Resend invitation
- [ ] Revoke investor access
- [ ] Update investor permissions

---

## Investor Dashboard

### View Assigned Transactions
- [ ] Login as investor user
- [ ] Navigate to investor dashboard
- [ ] View list of accessible transactions
- [ ] Filter by transaction status
- [ ] Search transactions

### Access Transaction Details
- [ ] Click on transaction
- [ ] View transaction information
- [ ] See assigned documents
- [ ] Check commitment status
- [ ] View transaction timeline

### Document Access (Investor)
- [ ] Preview shared documents
- [ ] Download documents
- [ ] Request document version
- [ ] Submit commitment
- [ ] Verify access restrictions are enforced

### Investor Permissions
- [ ] Verify only assigned documents are visible
- [ ] Test permission-based access restrictions
- [ ] Confirm can't access unassigned documents

---

## User Management

### Invite Team Members
- [ ] Navigate to Users page
- [ ] Click "Invite User"
- [ ] Enter email and select role
- [ ] Send invitation
- [ ] Verify invitation email sent
- [ ] Check invitation appears in pending list

### Manage Invitations
- [ ] View pending invitations
- [ ] Resend invitation
- [ ] Cancel invitation
- [ ] Verify invitation removed from list

### User Roles & Permissions
- [ ] Update user role (Admin/Member/Viewer)
- [ ] Verify role change takes effect
- [ ] Test permissions based on role

### Deactivate Users
- [ ] Deactivate user account
- [ ] Verify user can no longer login
- [ ] User's documents remain accessible
- [ ] Reactivate user (if needed)

---

## Profile Management

### Personal Profile
- [ ] Navigate to User Profile page
- [ ] Update personal information
- [ ] Upload profile picture
- [ ] Delete profile picture
- [ ] Change email
- [ ] Update password

### Business Profile
- [ ] Navigate to Business Profile
- [ ] Update business information
- [ ] Upload business documents
- [ ] Update company details
- [ ] Verify changes saved

### KYC Information
- [ ] Navigate to KYC section
- [ ] Upload KYC documents
- [ ] Update compliance information
- [ ] Submit KYC information
- [ ] Verify KYC status updates

---

## Notifications & Alerts

### Toast Notifications
- [ ] Success messages display
- [ ] Error messages display
- [ ] Warning messages display
- [ ] Info messages display
- [ ] Messages auto-dismiss after timeout

### Email Notifications
- [ ] Receive invitation emails
- [ ] Receive 2FA emails
- [ ] Receive password reset emails
- [ ] Receive document shared notifications
- [ ] Email formatting is correct

---

## Error Handling

### Form Validation
- [ ] Required fields show error if empty
- [ ] Email format validation
- [ ] Password strength validation
- [ ] File upload validation (size, type)
- [ ] Custom error messages display

### Server Errors
- [ ] 404 errors handled gracefully
- [ ] 500 errors show user-friendly message
- [ ] Error logs captured in file
- [ ] CSRF errors handled properly

---

## Performance & Usability

### Page Load Times
- [ ] Dashboard loads in <3 seconds
- [ ] Dataroom loads in <3 seconds
- [ ] Document preview loads in <5 seconds
- [ ] No blocking JavaScript errors

### Mobile Responsiveness
- [ ] Test on mobile device viewport
- [ ] Navigation menu responsive
- [ ] Forms usable on mobile
- [ ] Documents viewable on mobile
- [ ] Tables scrollable on mobile

### Browser Compatibility
- [ ] Chrome (latest)
- [ ] Safari (latest)
- [ ] Firefox (latest)
- [ ] Edge (latest)

---

## Stripe Integration Testing

### Test Payment Flow (Development)
- [ ] Use test card: `4242 4242 4242 4242`
- [ ] Any future expiry date
- [ ] Any 3-digit CVC
- [ ] Complete checkout
- [ ] Verify webhook received
- [ ] Subscription created in database

### Test Plan Changes
- [ ] Upgrade from Basic to Premium
- [ ] Verify prorated charge only
- [ ] Downgrade from Premium to Basic
- [ ] Verify downgrade scheduled
- [ ] Cancel subscription
- [ ] Verify cancellation processed

### Webhook Testing
- [ ] Manually trigger webhook events via Stripe CLI
- [ ] Verify webhook processing logs
- [ ] Test invalid signature (should reject)
- [ ] Test missing signature (should reject)
- [ ] Verify webhook idempotency (send twice, no duplicate)

---

## Security Testing

### CSRF Protection
- [ ] All forms require CSRF token
- [ ] Webhook endpoint exempt from CSRF (correctly)
- [ ] API endpoints validate requests

### Authentication
- [ ] Unauthenticated users redirected to login
- [ ] Session timeout works correctly
- [ ] Multi-factor authentication enforced
- [ ] Password reset tokens expire

### Authorization
- [ ] Users can only access their organization's data
- [ ] Investors can only access assigned transactions
- [ ] Document permissions enforced
- [ ] Admin-only features restricted

---

## Production Deployment Checklist

### Pre-Deployment
- [ ] Run database migrations
- [ ] Collect static files
- [ ] Set up production database
- [ ] Configure production environment variables
- [ ] Set up SSL certificate
- [ ] Configure domain DNS

### Deployment
- [ ] Deploy application code
- [ ] Restart application server
- [ ] Verify application is running
- [ ] Test all critical flows

### Post-Deployment
- [ ] Monitor application logs
- [ ] Check error rates
- [ ] Verify webhook processing
- [ ] Test subscription flows with real payments
- [ ] Monitor server resources

---

## Notes for Testing

### Test Data
- Create test organizations with different subscription tiers
- Create test users with different roles
- Generate test transactions and documents
- Use Stripe test mode for payment testing

### Common Issues to Watch For
- Webhook signature verification failures
- Missing subscription updates after payment
- CORS issues with Stripe
- Static file serving problems
- Database connection timeouts
- Email delivery issues

### Reporting Issues
When reporting issues, include:
- Date and time of issue
- User role affected
- Steps to reproduce
- Error messages/screenshots
- Browser and version
- Network logs if applicable

---

## Quick Smoketest (5-minute check)

Before going live, do this quick check:
- [ ] Login works
- [ ] Dashboard loads
- [ ] Can view subscription page
- [ ] Can access dataroom
- [ ] Can upload a test document
- [ ] Stripe checkout opens (doesn't need to complete)
- [ ] Webhook endpoint responds (curl test)
- [ ] No console errors in browser
- [ ] No errors in application logs

---

**Testing Completed By:** _________________

**Date:** _________________

**Status:** [ ] Development | [ ] Staging | [ ] Production Ready

