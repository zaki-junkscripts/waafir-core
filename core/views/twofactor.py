from django.shortcuts import render, redirect
from django.core.mail import send_mail
from django.conf import settings
from core.models.otp_code import OTPCode
from django.contrib import messages
import logging

logger = logging.getLogger(__name__)

def send_otp_email(user, otp_code):
    try:
        subject = 'Two-Factor Authentication Code'
        message = f'Your verification code is: {otp_code.code}\nThis code will expire in 10 minutes.'
        from_email = settings.DEFAULT_FROM_EMAIL
        recipient_list = [user.email]

        # Send the email
        logger.info("Attempting to send email...")
        result = send_mail(
            subject=subject,
            message=message,
            from_email=from_email,
            recipient_list=recipient_list,
            fail_silently=False
        )

        if result == 1:
            logger.info("✓ Email sent successfully!")
        else:
            logger.error(f"✗ Email sending failed. Result: {result}")

    except Exception as e:
        raise

def two_factor_verification(request):
    
    # If user is not authenticated, redirect to login
    if not request.user.is_authenticated:
        logger.info("2FA View - User not authenticated, redirecting to login")
        return redirect('login')

    # If 2FA is not enabled for this user, mark as verified and redirect
    if not request.user.two_factor_enabled:
        logger.info("2FA View - 2FA not enabled for user, marking as verified")
        request.session['2fa_verified'] = True
        request.session.save()
        return redirect('home')
    
    # If user is already verified, redirect to home
    if request.session.get('2fa_verified', False):
        logger.info("2FA View - User already verified, redirecting to home")
        return redirect('home')

    try:
        # Handle POST request (OTP verification)
        if request.method == 'POST':
            code = request.POST.get('code')
            logger.info(f"Received OTP code: {code}")
            otp = OTPCode.objects.filter(user=request.user, is_used=False).first()
            
            if otp:
                logger.info(f"Found OTP record: {otp.code}, Created at: {otp.created_at}, Used: {otp.is_used}")
                logger.info(f"OTP valid: {otp.is_valid()}")
            else:
                logger.warning("No unused OTP found for user")
            
            if otp and otp.code == code and otp.is_valid():
                logger.info("2FA View - Valid OTP provided, marking as verified")
                otp.is_used = True
                otp.save()
                request.session['2fa_verified'] = True
                request.session.save()
                return redirect('home')
            else:
                logger.warning("2FA View - Invalid OTP provided")
                messages.error(request, 'Invalid or expired code. Please try again.')
        
        # For GET requests or failed POST requests
        # Generate and send OTP if none exists
        existing_otp = OTPCode.objects.filter(user=request.user, is_used=False).exists()
        logger.info(f"Existing unused OTP found: {existing_otp}")
        
        if not existing_otp:
            logger.info("Generating new OTP...")
            otp = OTPCode.generate_otp(request.user)
            logger.info(f"Generated OTP: {otp.code}")
            send_otp_email(request.user, otp)
            messages.info(request, 'A verification code has been sent to your email.')
        
        logger.info("2FA View - Rendering 2FA template")
        return render(request, 'auth/two_factor.html')
        
    except Exception as e:
        logger.error(f"2FA View - Error: {str(e)}")
        logger.error(f"Exception type: {type(e).__name__}")
        logger.error(f"Full exception details: {e.__dict__}")
        messages.error(request, 'An error occurred. Please try again.')
        return redirect('login')

def resend_otp(request):
    logger.info(f"Resend OTP View - User: {request.user}, Authenticated: {request.user.is_authenticated}")
    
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
        messages.success(request, 'A new verification code has been sent to your email.')
    except Exception as e:
        logger.error(f"Resend OTP View - Error: {str(e)}")
        messages.error(request, 'Failed to send verification code. Please try again.')
    
    return redirect('two_factor_verification')
