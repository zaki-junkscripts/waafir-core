from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.views import PasswordResetView, PasswordResetDoneView, PasswordResetConfirmView, PasswordResetCompleteView
from django.urls import reverse_lazy
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from ..models import CustomUser
from ..utils.error_handlers import handle_exception
from ..utils.messages import ErrorMessages, SuccessMessages

def login_view(request):    
    # If user is already authenticated
    if request.user.is_authenticated:
        # Store the original URL they were trying to access
        next_url = request.GET.get('next') or 'home'
        
        # Check if 2FA is required but not verified
        if request.user.two_factor_enabled and not request.session.get('2fa_verified', False):
            # Store the next URL in session for after 2FA
            request.session['next_url'] = next_url
            return redirect('two_factor_verification')
            
        # Check if onboarding is required
        if not request.user.is_onboarding_completed:
            return redirect(request.user.current_onboarding_url)
            
        return redirect(next_url)

    context = {
        'next': request.GET.get('next', ''),
        'email': ''
    }

    if request.method == 'POST':
        try:
            email = request.POST.get('email')
            password = request.POST.get('password')
            remember_me = request.POST.get('remember_me')
            
            context['email'] = email  # Preserve email in case of error
            
            if not email or not password:
                messages.error(request, ErrorMessages.CREDENTIALS_REQUIRED)
                return render(request, 'auth/login.html', context)
            
            # Try to get user by email and authenticate
            try:
                username = CustomUser.objects.get(email=email).username
                user = authenticate(request, username=username, password=password)
            except CustomUser.DoesNotExist:
                user = None
            
            if user is not None:
                login(request, user)
                if not remember_me:
                    request.session.set_expiry(0)
                
                # Get the next URL from either POST data or GET parameters
                next_url = request.POST.get('next') or request.GET.get('next') or 'home'
                
                # Handle 2FA if enabled
                if user.two_factor_enabled and not request.session.get('2fa_verified', False):
                    request.session['next_url'] = next_url
                    return redirect('two_factor_verification')
                
                # Handle onboarding if not completed
                if not user.is_onboarding_completed:
                    return redirect(user.current_onboarding_url)
                
                messages.success(request, SuccessMessages.LOGIN_SUCCESS)
                return redirect(next_url)
            else:
                messages.error(request, ErrorMessages.INVALID_CREDENTIALS)
                return render(request, 'auth/login.html', context)
        except Exception as e:
            handle_exception(request, e, ErrorMessages.LOGIN_FAILED)
            return render(request, 'auth/login.html', context)
    
    return render(request, 'auth/login.html', context)

def register_view(request):
    # Store form data to pass back to template
    context = {
        'form_data': {
            'first_name': '',
            'last_name': '',
            'email': ''
        }
    }
    
    if request.method == 'POST':
        try:
            first_name = request.POST.get('first_name')
            last_name = request.POST.get('last_name')
            email = request.POST.get('email')
            password1 = request.POST.get('password1')
            password2 = request.POST.get('password2')

            # Update context with submitted values
            context['form_data'].update({
                'first_name': first_name,
                'last_name': last_name,
                'email': email
            })

            # Validation checks
            if not all([first_name, last_name, email, password1, password2]):
                raise ValidationError(ErrorMessages.ALL_FIELDS_REQUIRED)

            if password1 != password2:
                raise ValidationError(ErrorMessages.PASSWORDS_MISMATCH)

            if CustomUser.objects.filter(email=email).exists():
                raise ValidationError(ErrorMessages.EMAIL_EXISTS)
                
            # Validate password against all validators
            try:
                validate_password(password1)
            except ValidationError as e:
                # Handle validation errors more cleanly
                if hasattr(e, 'error_list'):
                    for error in e.error_list:
                        if hasattr(error, 'messages'):
                            for message in error.messages:
                                messages.error(request, message)
                        else:
                            messages.error(request, str(error))
                else:
                    messages.error(request, str(e))
                return render(request, 'auth/register.html', context)

            # Create user with email as username
            user = CustomUser.objects.create_user(
                username=email,  # Use email as username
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

        except ValidationError as e:
            # Handle validation errors more cleanly
            if hasattr(e, 'error_list'):
                for error in e.error_list:
                    if hasattr(error, 'messages'):
                        for message in error.messages:
                            messages.error(request, message)
                    else:
                        messages.error(request, str(error))
            elif hasattr(e, 'messages'):
                for message in e.messages:
                    messages.error(request, message)
            else:
                messages.error(request, str(e))
            return render(request, 'auth/register.html', context)
        except Exception as e:
            handle_exception(request, e, ErrorMessages.REGISTRATION_FAILED)
            return render(request, 'auth/register.html', context)

    return render(request, 'auth/register.html', context)

class custom_password_reset_view(PasswordResetView):
    template_name = 'auth/password_reset.html'
    email_template_name = 'auth/password_reset_email.html'
    success_url = reverse_lazy('password_reset_done')
    
    def form_invalid(self, form):
        for field, errors in form.errors.items():
            for error in errors:
                messages.error(self.request, error)
        return render(self.request, self.template_name, {'form': form})

class custom_password_reset_done_view(PasswordResetDoneView):
    template_name = 'auth/password_reset_done.html'

class custom_password_reset_confirm_view(PasswordResetConfirmView):
    template_name = 'auth/password_reset_confirm.html'
    success_url = reverse_lazy('password_reset_complete')
    
    def form_valid(self, form):
        try:
            # Validate the new password
            validate_password(form.cleaned_data['new_password1'])
            return super().form_valid(form)
        except ValidationError as e:
            # Handle validation errors more cleanly
            if hasattr(e, 'error_list'):
                for error in e.error_list:
                    if hasattr(error, 'messages'):
                        for message in error.messages:
                            messages.error(self.request, message)
                    else:
                        messages.error(self.request, str(error))
            elif hasattr(e, 'messages'):
                for message in e.messages:
                    messages.error(self.request, message)
            else:
                messages.error(self.request, str(e))
            return render(self.request, self.template_name, {
                'form': form,
                'uidb64': self.kwargs['uidb64'],
                'token': self.kwargs['token']
            })
            
    def form_invalid(self, form):
        for field, errors in form.errors.items():
            for error in errors:
                messages.error(self.request, error)
        return render(self.request, self.template_name, {
            'form': form,
            'uidb64': self.kwargs['uidb64'],
            'token': self.kwargs['token']
        })

class custom_password_reset_complete_view(PasswordResetCompleteView):
    template_name = 'auth/password_reset_complete.html'

def logout_view(request):
    try:
        request.session.flush()
        logout(request)
        messages.success(request, SuccessMessages.LOGOUT_SUCCESS)
    except Exception as e:
        handle_exception(request, e, ErrorMessages.LOGOUT_ERROR)
    return redirect('login')
