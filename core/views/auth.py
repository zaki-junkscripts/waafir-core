from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.views import PasswordResetView
from django.urls import reverse_lazy
from django.db import IntegrityError
from django.core.exceptions import ValidationError
from ..models import CustomUser
from ..utils.error_handlers import handle_exception
from ..utils.messages import ErrorMessages

def login_view(request):
    if request.method == 'POST':
        try:
            username = request.POST.get('username')
            password = request.POST.get('password')
            remember_me = request.POST.get('remember_me')
            
            if not username or not password:
                raise ValidationError(ErrorMessages.CREDENTIALS_REQUIRED)
            
            user = authenticate(request, username=username, password=password)
            
            if user is not None:
                login(request, user)
                if not remember_me:
                    request.session.set_expiry(0)
                # Redirect to appropriate onboarding step if needed
                if not user.is_onboarding_completed:
                    return redirect(user.current_onboarding_url)
                return redirect('home')
            else:
                messages.error(request, ErrorMessages.INVALID_CREDENTIALS)
        except Exception as e:
            handle_exception(request, e, ErrorMessages.LOGIN_FAILED)
            
        return render(request, 'auth/login.html')
    
    return render(request, 'auth/login.html')

def register_view(request):
    # Store form data to pass back to template
    context = {
        'form_data': {
            'first_name': '',
            'last_name': '',
            'email': '',
            'username': ''
        }
    }
    
    if request.method == 'POST':
        try:
            first_name = request.POST.get('first_name')
            last_name = request.POST.get('last_name')
            email = request.POST.get('email')
            username = request.POST.get('username')
            password1 = request.POST.get('password1')
            password2 = request.POST.get('password2')

            # Update context with submitted values
            context['form_data'].update({
                'first_name': first_name,
                'last_name': last_name,
                'email': email,
                'username': username
            })

            # Validation checks
            if not all([first_name, last_name, email, username, password1, password2]):
                raise ValidationError(ErrorMessages.ALL_FIELDS_REQUIRED)

            if password1 != password2:
                raise ValidationError(ErrorMessages.PASSWORDS_MISMATCH)

            if CustomUser.objects.filter(username=username).exists():
                raise ValidationError(ErrorMessages.USERNAME_EXISTS)

            if CustomUser.objects.filter(email=email).exists():
                raise ValidationError(ErrorMessages.EMAIL_EXISTS)

            # Create user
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
            return redirect('onboarding_step_one')

        except Exception as e:
            handle_exception(request, e, ErrorMessages.REGISTRATION_FAILED)
            return render(request, 'auth/register.html', context)

    return render(request, 'auth/register.html', context)

class CustomPasswordResetView(PasswordResetView):
    template_name = 'auth/password_reset.html'
    email_template_name = 'auth/password_reset_email.html'
    success_url = reverse_lazy('password_reset_done')

def logout_view(request):
    try:
        request.session.flush()
        logout(request)
        messages.success(request, 'You have been successfully logged out.')
    except Exception as e:
        handle_exception(request, e, ErrorMessages.LOGOUT_ERROR)
    return redirect('login')

