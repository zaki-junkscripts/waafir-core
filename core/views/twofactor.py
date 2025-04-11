from django.shortcuts import render, redirect
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from core.models.otp_code import OTPCode
from django.contrib import messages
from ..utils.theme import ThemeColors
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

def send_otp_email(user, otp_code):
    try:
        subject = 'Two-Factor Authentication Code'
        
        # Prepare theme colors for the template
        theme_context = {
            'theme': {
                'colors': {
                    'primary': ThemeColors.PRIMARY,
                    'primary_light': ThemeColors.PRIMARY_LIGHT,
                    'primary_dark': ThemeColors.PRIMARY_DARK,
                    'gray_text': ThemeColors.GRAY_TEXT,
                    'gray_light': ThemeColors.GRAY_LIGHT,
                    'gray_lighter': ThemeColors.GRAY_LIGHTER,
                    'white': ThemeColors.WHITE,
                    'border': ThemeColors.BORDER,
                    'background': ThemeColors.BACKGROUND,
                }
            }
        }
        
        # Render HTML email with complete context
        context = {
            'user': user,
            'otp_code': otp_code.plain_code,
            'year': datetime.now().year,
            **theme_context  # Include theme colors
        }
        
        html_message = render_to_string('emails/two_factor_otp.html', context)
        
        # Plain text version
        plain_message = f'Your verification code is: {otp_code.plain_code}\nThis code will expire in 10 minutes.'
        
        from_email = settings.DEFAULT_FROM_EMAIL
        recipient_list = [user.email]

        result = send_mail(
            subject=subject,
            message=plain_message,
            from_email=from_email,
            recipient_list=recipient_list,
            html_message=html_message,
            fail_silently=False
        )

        if result == 1:
            logger.info("✓ Email sent successfully!")
        else:
            logger.error(f"✗ Email sending failed. Result: {result}")

    except Exception as e:
        logger.error(f"Error sending OTP email: {str(e)}")
        raise

def two_factor_verification(request):
    # Check if request is coming from admin route
    is_admin_route = request.path.startswith('/admin/')
    redirect_url = 'admin:index' if is_admin_route else 'home'
    logger.info(f"2FA View - User: {request}, Authenticated: {request.user.is_authenticated}")
    # If user is not authenticated, redirect to login
    if not request.user.is_authenticated:
        logger.info("2FA View - User not authenticated, redirecting to login")
        return redirect('login')

    # If 2FA is not enabled for this user, mark as verified and redirect
    if not request.user.two_factor_enabled:
        logger.info("2FA View - 2FA not enabled for user, marking as verified")
        request.session['2fa_verified'] = True
        request.session.save()
        return redirect(redirect_url)
    
    # If user is already verified, redirect to home
    if request.session.get('2fa_verified', False):
        logger.info("2FA View - User already verified, redirecting to home")
        return redirect(redirect_url)

    try:
        # Handle POST request (OTP verification)
        if request.method == 'POST':
            code = request.POST.get('code', '').strip()
            otp = OTPCode.objects.filter(user=request.user, is_used=False).first()
            
            if otp and otp.verify_code(code):
                logger.info("2FA View - Valid OTP provided, marking as verified")
                otp.is_used = True
                otp.save()
                request.session['2fa_verified'] = True
                request.session.save()
                return redirect(redirect_url)
            else:
                logger.warning("2FA View - Invalid OTP provided")
                messages.error(request, 'Invalid or expired code. Please try again.')
        
        # For GET requests or failed POST requests
        # Generate and send OTP if none exists
        existing_otp = OTPCode.objects.filter(user=request.user, is_used=False).exists()
        
        if not existing_otp:
            otp = OTPCode.generate_otp(request.user)
            send_otp_email(request.user, otp)
            messages.info(request, 'A verification code has been sent to your email.')
        
        return render(request, 'auth/two_factor.html')
        
    except Exception as e:
        logger.error(f"2FA View - Error: {str(e)}")
        messages.error(request, 'An error occurred. Please try again.')
        return redirect('login')

def resend_otp(request):
    logger.info(f"Resend OTP View - User: {request.path}, Authenticated: {request.user.is_authenticated}")
    redirect_url = '/admin/2fa' if request.path.startswith('/admin/') else 'two_factor_verification'
    logger.info(f"Resend OTP View - Redirect URL: {redirect_url}")
    if not request.user.is_authenticated:
        logger.info("Resend OTP View - User not authenticated, redirecting to login")
        return redirect('login')
    
    if not request.user.two_factor_enabled:
        logger.info("Resend OTP View - 2FA not enabled, redirecting to home")
        return redirect('home')
    
    try:
        logger.info("Resend OTP View - Generating new OTP")
        otp = OTPCode.generate_otp(request.user)
        send_otp_email(request.user, otp)
        logger.info(f"Resend OTP View - OTP: {otp.plain_code}")
        messages.success(request, 'A new verification code has been sent to your email.')
    except Exception as e:
        logger.error(f"Resend OTP View - Error: {str(e)}")
        messages.error(request, 'Failed to send verification code. Please try again.')
    
    return redirect(redirect_url)
