from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.views import PasswordResetView
from django.urls import reverse_lazy
from ..models import CustomUser

def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        remember_me = request.POST.get('remember_me')
        
        user = authenticate(request, username=username, password=password)
        print("user", user)
        if user is not None:
            login(request, user)
            if not remember_me:
                request.session.set_expiry(0)
            # Redirect to appropriate onboarding step if needed
            if not user.is_onboarding_completed:
                return redirect(user.current_onboarding_url)
            return redirect('home')
        else:
            messages.error(request, 'Invalid username or password.')
    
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

def logout_view(request):
    # Flush the session and logout the user
    request.session.flush()
    logout(request)
    messages.success(request, 'You have been successfully logged out.')
    return redirect('login')

