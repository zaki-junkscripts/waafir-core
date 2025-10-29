# Stripe Integration Testing Guide

This guide will help you test the Stripe integration locally and set up everything you need.

## 🚀 **Quick Setup for Local Development**

### **1. Install Stripe CLI (Required for Local Testing)**
```bash
# macOS
brew install stripe/stripe-cli/stripe

# Windows/Linux - Download from:
# https://github.com/stripe/stripe-cli/releases

# Login to your Stripe account
stripe login
```

### **2. Set Up Stripe Dashboard**

#### **Create Products and Prices:**
1. Go to [Stripe Dashboard](https://dashboard.stripe.com)
2. **Create Products** (for startup users only):
   - Basic Plan: $29/month
   - Premium Plan: $99/month  
   - Enterprise Plan: $299/month
   - Note: Investors automatically get free access (no Stripe product needed)

3. **Create Prices** for each product (monthly recurring)

4. **Copy the Price IDs** (they look like `price_1ABC123...`)

### **3. Update Your Environment**

Add to your `.env` file:
```env
# Stripe Configuration
STRIPE_PUBLIC_KEY=pk_test_your_public_key_here
STRIPE_SECRET_KEY=sk_test_your_secret_key_here
STRIPE_WEBHOOK_SECRET=whsec_you_will_get_this_from_stripe_cli
```

### **4. Update Price IDs in Code**

Edit `core/management/commands/setup_stripe_plans.py` and replace the placeholder price IDs:

```python
plans = [
    {
        'name': 'basic',
        'stripe_price_id': 'price_1ABC123...',  # Replace with your actual Basic plan price ID
        # ... rest of the config
    },
    {
        'name': 'premium', 
        'stripe_price_id': 'price_1DEF456...',  # Replace with your actual Premium plan price ID
        # ... rest of the config
    },
    {
        'name': 'enterprise',
        'stripe_price_id': 'price_1GHI789...',  # Replace with your actual Enterprise plan price ID
        # ... rest of the config
    },
]
```

### **5. Set Up Database and Plans**

```bash
# Create and run migrations
python manage.py makemigrations core
python manage.py migrate

# Setup default plans (this creates the plan records in your database)
python manage.py setup_stripe_plans
```

### **6. Start Webhook Forwarding**

```bash
# In a separate terminal, start webhook forwarding
stripe listen --forward-to localhost:8000/api/stripe/webhook/
```

This will give you a webhook secret like `whsec_1234567890...` - copy this to your `.env` file.

### **7. Start Your Django Server**

```bash
python manage.py runserver
```

## 🧪 **Testing the Integration**

### **Test 1: Onboarding Flow**
1. **Register a new user** at `/register/`
2. **Complete Step 1**: Business profile creation
3. **Complete Step 2**: NDA signing
4. **Step 3**: 
   - **For Startups**: You should see the subscription selection page
   - **For Investors**: Subscription step is automatically skipped
5. **Choose a plan** (Startups only) and click "Choose [Plan Name]"
6. **You'll be redirected to Stripe Checkout**
7. **Use test card**: `4242 4242 4242 4242` (any future date, any CVC)
8. **Complete payment** - you should be redirected back to your app
9. **Continue to Step 4**: KYC/AML (or skip if you want)

### **Test 2: Subscription Management**
1. **Login as a user with a subscription**
2. **Go to `/subscription/`**
3. **You should see your current plan and usage**
4. **Click "Manage Subscription"** - should open Stripe Customer Portal
5. **Test upgrading/downgrading** (in test mode, no real charges)
6. **Test pro-rated billing** - upgrades should only charge the difference

### **Test 3: Usage Enforcement**
1. **Try uploading files** - should respect subscription limits
2. **Try creating transactions** - should respect transaction limits
3. **Try inviting users** - should respect user limits (startup users only)
4. **Test bandwidth limits** - only downloads count toward bandwidth, uploads don't

### **Test 4: Webhook Events**
```bash
# Test webhook events using Stripe CLI
stripe trigger checkout.session.completed
stripe trigger customer.subscription.updated
stripe trigger invoice.payment_failed
```

## 🔧 **Troubleshooting**

### **Common Issues:**

#### **1. "Invalid Price ID" Error**
- Make sure you updated the price IDs in `setup_stripe_plans.py`
- Verify the price IDs exist in your Stripe dashboard
- Run `python manage.py setup_stripe_plans` again

#### **2. Webhook Not Working**
- Make sure Stripe CLI is running: `stripe listen --forward-to localhost:8000/api/stripe/webhook/`
- Check that the webhook secret in `.env` matches what Stripe CLI shows
- Check Django logs for webhook errors

#### **3. "No Active Business Profile" Error**
- Make sure you completed the onboarding steps in order
- Check that the user has a business profile created

#### **4. Subscription Not Created After Payment**
- Check webhook delivery in Stripe dashboard
- Check Django logs for webhook processing errors
- Make sure the webhook secret is correct

### **Debug Commands:**

```bash
# Check if plans are created
python manage.py shell
>>> from core.models import SubscriptionPlan
>>> SubscriptionPlan.objects.all()

# Check if subscription was created
>>> from core.models import Subscription
>>> Subscription.objects.all()

# Check webhook logs
stripe logs tail
```

## 📊 **Test Data**

### **Stripe Test Cards:**
- **Success**: `4242 4242 4242 4242`
- **Decline**: `4000 0000 0000 0002`
- **Requires Authentication**: `4000 0025 0000 3155`

### **Test Scenarios:**
1. **New Startup User** → Subscription Selection → Payment → KYC
2. **New Investor User** → Skip Subscription → Free Plan → KYC
3. **Existing User** → Subscription Management → Upgrade/Downgrade
4. **Expired Subscription** → Should be blocked from features
5. **Trial User** → Should have full access until trial ends
6. **Pro-rated Upgrades** → Should only charge difference, not full amount

## 🎯 **What to Test:**

### **✅ Onboarding Integration:**
- [ ] Subscription selection appears after NDA signing (Startups only)
- [ ] Investors automatically skip subscription step
- [ ] Users can choose a plan during onboarding (Startups only)
- [ ] Payment flow works correctly
- [ ] Users are redirected to KYC after subscription
- [ ] Pro-rated upgrades work correctly (only charge difference)

### **✅ Subscription Management:**
- [ ] Current plan and usage display correctly
- [ ] Stripe Customer Portal opens correctly
- [ ] Plan upgrades/downgrades work
- [ ] Usage statistics are accurate

### **✅ Usage Enforcement:**
- [ ] File uploads respect storage limits
- [ ] File size limits are enforced
- [ ] User limits are enforced (startup users only; investors unlimited)
- [ ] Transaction limits are enforced
- [ ] Bandwidth limits are enforced (downloads only; uploads don't count)
- [ ] Expired subscriptions are blocked

### **✅ Webhook Processing:**
- [ ] Successful payments create subscriptions
- [ ] Failed payments update subscription status
- [ ] Subscription updates are processed
- [ ] Cancellations are handled

## 🚨 **Important Notes:**

1. **Always use test mode** for development
2. **Never commit real API keys** to version control
3. **Test with different user scenarios** (new users, existing users, expired subscriptions)
4. **Check logs regularly** for any errors
5. **Verify webhook delivery** in Stripe dashboard

## 🎉 **You're Ready!**

Once you've completed these steps and tests, your Stripe integration should be working perfectly! The system will:

- ✅ Collect subscriptions during onboarding
- ✅ Enforce usage limits based on plans
- ✅ Handle payments and billing automatically
- ✅ Provide subscription management via Stripe Customer Portal
- ✅ Track usage for billing and analytics

Happy testing! 🚀
