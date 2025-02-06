from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.views import PasswordResetView, PasswordResetDoneView, PasswordResetConfirmView, PasswordResetCompleteView
from django.urls import reverse_lazy
from ..models import CustomUser
import logging

logger = logging.getLogger(__name__)

def login_view(request):
    logger.info(f"Login View - Method: {request.method}, Path: {request.path}, User: {request.user}, Session: {dict(request.session)}")
    
    # If user is already authenticated
    if request.user.is_authenticated:
        if request.user.two_factor_enabled and not request.session.get('2fa_verified', False):
            logger.info("Login View - Redirecting to 2FA")
            return redirect('two_factor_verification')
        logger.info("Login View - Already authenticated, redirecting to home")
        return redirect('home')

    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        remember_me = request.POST.get('remember_me')
        
        user = authenticate(request, username=username, password=password)
        if user is not None:
            logger.info(f"Login View - User authenticated: {user}, 2FA enabled: {user.two_factor_enabled}")
            
            # Clear any existing session data
            request.session.flush()
            
            # Log the user in
            login(request, user)
            
            # Set session expiry if remember me is not checked
            if not remember_me:
                request.session.set_expiry(0)
            
            # Set 2FA verification status
            request.session['2fa_verified'] = not user.two_factor_enabled
            request.session.save()  # Force save the session
            
            # Redirect based on 2FA status
            if user.two_factor_enabled:
                logger.info("Login View - Redirecting to 2FA verification")
                return redirect('two_factor_verification')
            
            logger.info("Login View - 2FA not enabled, redirecting to home")
            return redirect('home')
        else:
            logger.warning("Login View - Invalid credentials")
            messages.error(request, 'Invalid username or password.')
    
    logger.info("Login View - Rendering login template")
    return render(request, 'auth/login.html')

def register_view(request):
    if request.method == 'POST':
        first_name = request.POST.get('first_name')
        last_name = request.POST.get('last_name')
        email = request.POST.get('email')
        username = request.POST.get('username')
        password1 = request.POST.get('password1')
        password2 = request.POST.get('password2')

        # Basic validation
        if not all([first_name, last_name, email, username, password1, password2]):
            messages.error(request, 'All fields are required.')
            return render(request, 'auth/register.html')

        if password1 != password2:
            messages.error(request, 'Passwords do not match.')
            return render(request, 'auth/register.html')

        if CustomUser.objects.filter(username=username).exists():
            messages.error(request, 'Username already exists.')
            return render(request, 'auth/register.html')

        if CustomUser.objects.filter(email=email).exists():
            messages.error(request, 'Email already exists.')
            return render(request, 'auth/register.html')

        # Create user
        try:
            user = CustomUser.objects.create_user(
                username=username,
                email=email,
                password=password1,
                first_name=first_name,
                last_name=last_name,
                nda_signed=False,
                is_onboarding_completed=False,
                two_factor_enabled=False,
                role=CustomUser.UserRoles.ADMIN
            )
            login(request, user)
            # Redirect new users directly to step one
            return redirect('onboarding_step_one')
        except Exception as e:
            messages.error(request, str(e))
            return render(request, 'auth/register.html')

    return render(request, 'auth/register.html')

class CustomPasswordResetView(PasswordResetView):
    template_name = 'auth/password_reset.html'
    email_template_name = 'auth/password_reset_email.html'
    success_url = reverse_lazy('password_reset_done')
    
class CustomPasswordResetDoneView(PasswordResetDoneView):
    template_name = 'auth/password_reset_done.html'

class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = 'auth/password_reset_confirm.html'
    success_url = reverse_lazy('password_reset_complete')

class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'auth/password_reset_complete.html'

def logout_view(request):
    # Clear all session data
    request.session.flush()
    # Perform logout
    logout(request)
    return redirect('login')
