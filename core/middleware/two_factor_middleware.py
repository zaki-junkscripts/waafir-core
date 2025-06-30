from django.shortcuts import redirect
import logging
from core.models import CustomUser, UserBusinessProfile, Transaction
import re

logger = logging.getLogger(__name__)

class TwoFactorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated:
            return self.get_response(request)

        # Paths that should bypass 2FA check
        exempt_paths = [
            '/2fa/',
            '/logout/',
            '/login/',
            '/static/',
            '/media/',
            '/admin/login/',
            '/admin/2fa/',
            '/admin/2fa/resend/',
            '/register/',
            '/password-reset/',
            '/onboarding/',
        ]

        # Don't check 2FA for exempt paths
        if any(request.path.startswith(path) for path in exempt_paths):
            return self.get_response(request)
            
        # Special handling for admin paths
        if request.path.startswith('/admin/'):
            if request.user.is_staff or request.user.is_superuser:
                if request.user.two_factor_enabled and not request.session.get('2fa_verified'):
                    logger.info(f"Redirecting admin user {request.user.email} to 2FA verification")
                    return redirect('admin_2fa')
            else:
                # Non-staff users shouldn't access admin
                logger.warning(f"Non-staff user {request.user.email} attempted to access admin")
                return redirect('home')

        try:
            user = CustomUser.objects.get(pk=request.user.pk)
            full_url = request.path + '?' + request.GET.urlencode() if request.GET else request.path
            if 'transaction' in full_url.lower():
                
                transaction_id = None
                transaction_id_match = re.search(r'/transactions?/(\d+)/', request.path)
                
                if transaction_id_match:
                    transaction_id = transaction_id_match.group(1)
                
                # If not found in path, check query parameter
                if not transaction_id and 'from_transaction' in request.GET:
                    transaction_id = request.GET.get('from_transaction')
                
                if transaction_id:
                    try:
                        # Verify the transaction exists and user has access
                        transaction = Transaction.objects.get(pk=transaction_id)
                        
                        # Check if user has access to this transaction
                        user_business_profile = UserBusinessProfile.objects.filter(
                            user=user
                        ).select_related('business_profile').first()
                        
                        if user_business_profile and user_business_profile.business_profile:
                            from core.models import TransactionAccess
                            has_access = TransactionAccess.objects.filter(
                                transaction=transaction,
                                investor=user_business_profile.business_profile,
                                invitation_accepted=True
                            ).exists()
                            
                            if has_access:
                                # Save active transaction ID in session
                                request.session['active_transaction_id'] = str(transaction_id)
                                request.session.save()
                                logger.info(f"Set active_transaction_id to {transaction_id} for user {user.email}")
                            else:
                                logger.warning(f"User {user.email} attempted to access transaction {transaction_id} without permission")
                    except Transaction.DoesNotExist:
                        logger.warning(f"Transaction {transaction_id} not found")
                    except Exception as e:
                        logger.error(f"Error processing transaction ID {transaction_id}: {str(e)}")
            else:
                # Only clear active_transaction_id when navigating away from transaction routes
                # But preserve it if we're viewing a document that was accessed from a transaction
                # Check if this is a document preview/view route and if there's an active transaction
                if (request.path.startswith('/dataroom/document/') and 
                    request.session.get('active_transaction_id')):
                    # Keep the active_transaction_id when viewing documents from transactions
                    logger.info(f"Preserving active_transaction_id {request.session.get('active_transaction_id')} for document view")
                else:
                    # Clear active_transaction_id when truly navigating away from transaction routes
                    if request.session.get('active_transaction_id'):
                        logger.info(f"Clearing active_transaction_id for user {user.email} - navigating away from transaction routes")
                        request.session.pop('active_transaction_id', None)
                        request.session.save()
            
            # Check if active_business_profile_id is missing in session
            # Only do this for paths that aren't exempt and aren't already in the 2FA flow
            if not request.session.get('active_business_profile_id') and not request.path.startswith('/2fa/'):
                # Try to get the first business profile for this user
                try:
                    user_business_profile = UserBusinessProfile.objects.filter(
                        user=user
                    ).select_related('business_profile').first()
                    
                    if user_business_profile:
                        request.session['active_business_profile_id'] = str(user_business_profile.id)
                        request.session.save()
                except Exception as e:
                    logger.error(f"TwoFactorMiddleware - Error setting active business profile: {str(e)}")
            
            # If 2FA is enabled and not verified, redirect to 2FA page
            if user.two_factor_enabled and not request.session.get('2fa_verified'):
                logger.info(f"Redirecting user {user.email} to 2FA verification")
                # Clear any existing OTP session data for security
                request.session.pop('2fa_verified', None)
                return redirect('/2fa/')  # Using direct path instead of URL name
                
        except Exception as e:
            # Log the error and force logout for security
            logger.error(f"2FA Middleware error: {str(e)}")
            request.session.flush()
            return redirect('login')

        return self.get_response(request)
