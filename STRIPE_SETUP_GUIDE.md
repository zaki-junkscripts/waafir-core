# Waafir Stripe Integration Setup Guide

This guide will help you set up the Stripe subscription integration for your Waafir application.

## 🚀 What's Been Implemented

### ✅ Backend Components
- **Subscription Models**: `SubscriptionPlan`, `Subscription`, `UsageLog`
- **Stripe Service**: Complete API integration for checkout, portal, and webhooks
- **Subscription Views**: Management, checkout, portal, and webhook handling
- **Subscription Middleware**: Enforces subscription limits across the application
- **Dataroom Integration**: Updated to use subscription limits instead of hardcoded values
- **Investor Flow**: Automatic free plan assignment for investor profiles
- **Bandwidth Policy**: Outbound bandwidth only (downloads), uploads don't count

### ✅ Frontend Components
- **Subscription Management Page**: Complete UI for managing subscriptions
- **Plan Selection**: Visual plan comparison and selection
- **Usage Display**: Real-time usage statistics and limits

### ✅ Configuration
- **Settings**: Stripe configuration added to Django settings
- **URLs**: All subscription routes configured
- **Middleware**: Subscription enforcement middleware added

## 📋 Setup Steps

### 1. Install Dependencies
```bash
pip install stripe==7.8.0
```

### 2. Environment Variables
Add these to your `.env` file:

```env
# Stripe Configuration
STRIPE_PUBLIC_KEY=pk_test_your_public_key_here
STRIPE_SECRET_KEY=sk_test_your_secret_key_here
STRIPE_WEBHOOK_SECRET=whsec_your_webhook_secret_here
```

### 3. Create Stripe Products and Prices

#### In Stripe Dashboard:
1. **Create Products** (for startup users only - investors use free access):
   - Basic Plan: $29/month
   - Premium Plan: $99/month  
   - Enterprise Plan: $299/month

2. **Create Prices** for each product (monthly recurring)

3. **Update Price IDs** in the management command:
   - Edit `core/management/commands/setup_stripe_plans.py`
   - Replace `price_basic_monthly`, `price_premium_monthly`, `price_enterprise_monthly` with your actual Stripe price IDs
   - Note: Investors get a local free subscription automatically (no Stripe product needed)

### 4. Database Setup
```bash
# Create migrations
python manage.py makemigrations core

# Run migrations
python manage.py migrate

# Setup default plans
python manage.py setup_stripe_plans
```

### 5. Webhook Configuration

#### In Stripe Dashboard:
1. Go to **Developers > Webhooks**
2. Click **Add endpoint**
3. Set URL to: `https://yourdomain.com/api/stripe/webhook/`
4. Select these events:
   - `checkout.session.completed`
   - `customer.subscription.updated`
   - `customer.subscription.deleted`
   - `invoice.payment_failed`
   - `invoice.payment_succeeded`
   - `invoice_payment.paid` (new Stripe API event)
5. Copy the webhook secret to your `.env` file

### 6. Test the Integration

#### Using Stripe CLI (Recommended for Development):
```bash
# Install Stripe CLI
# Forward webhooks to your local server
stripe listen --forward-to localhost:8000/api/stripe/webhook/

# Test webhook events
stripe trigger checkout.session.completed
```

## 🎯 Usage

### For Users:
1. **Access Subscription Page**: Navigate to `/subscription/`
2. **Choose Plan**: Select from Basic, Premium, or Enterprise (Startups only)
3. **Subscribe**: Click subscribe button → redirected to Stripe Checkout
4. **Manage Subscription**: Use "Manage Subscription" button → redirected to Stripe Customer Portal
5. **Investors**: Automatically get free plan, skip subscription step

### For Developers:

#### Check Subscription Status in Views:
```python
# In any view, you can access subscription via request
if hasattr(request, 'subscription'):
    subscription = request.subscription
    if subscription.is_active:
        # User has active subscription
        pass
```

#### Enforce Limits in Upload Views:
```python
# In your upload views, use the dataroom's new methods
allowed, message = dataroom.check_upload_allowed(file.size)
if not allowed:
    return JsonResponse({'error': message}, status=400)
```

#### Update Usage Counters:
```python
# When users perform actions, update usage
subscription.update_usage('file_upload', file_size)  # Only tracks storage
subscription.update_usage('file_download', file_size)  # Tracks bandwidth (downloads only)
subscription.update_usage('user_added')  # Only counts startup users
subscription.update_usage('transaction_created')
```

## 🔧 Plan Configuration

### Current Plan Limits:

#### Automatic Free Access (Investors Only):
- Automatically assigned when investor profile is created (no Stripe product)
- 1 GB Storage
- 5 GB Bandwidth (downloads only)
- Unlimited Transactions
- Unlimited Users
- 10 MB Max File Size

#### Basic Plan ($29/month):
- 2 GB Storage
- 10 GB Bandwidth (downloads only)
- 1 Transaction
- 3 Users (startup users only)
- 100 MB Max File Size

#### Premium Plan ($99/month):
- 25 GB Storage
- 100 GB Bandwidth (downloads only)
- 5 Transactions
- 25 Users (startup users only)
- 1 GB Max File Size

#### Enterprise Plan ($299/month):
- 100 GB Storage
- 500 GB Bandwidth (downloads only)
- Unlimited Transactions
- Unlimited Users (startup users only)
- 5 GB Max File Size

## 🛡️ Security Features

1. **Webhook Signature Verification**: All webhooks are verified using Stripe signatures
2. **Subscription Middleware**: Automatically enforces subscription limits
3. **Usage Tracking**: All usage is logged for billing and analytics
4. **Trial Support**: Full trial period support with automatic conversion

## 📊 Monitoring & Analytics

### Usage Logs:
- All user actions are logged in the `UsageLog` model
- Track storage, bandwidth, user, and transaction usage
- Available for billing and analytics

### Subscription Status:
- Real-time subscription status from Stripe
- Automatic handling of expired/canceled subscriptions
- Trial period management

## 🚨 Important Notes

1. **Price IDs**: Make sure to update the price IDs in the management command with your actual Stripe price IDs
2. **Webhook Security**: Keep your webhook secret secure and never commit it to version control
3. **Testing**: Always test with Stripe test mode before going live
4. **Error Handling**: The system includes comprehensive error handling and logging

## 🔄 Next Steps

1. **Set up Stripe account** and create products/prices
2. **Update environment variables** with your Stripe keys
3. **Run database migrations** and setup commands
4. **Configure webhooks** in Stripe dashboard
5. **Test the integration** using Stripe CLI
6. **Deploy to production** with live Stripe keys

## 📞 Support

If you encounter any issues:
1. Check the Django logs for error messages
2. Verify your Stripe configuration
3. Test webhook delivery in Stripe dashboard
4. Ensure all environment variables are set correctly

The integration is now complete and ready for testing! 🎉
