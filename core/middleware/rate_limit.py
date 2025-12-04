from django.core.cache import cache
from django.http import HttpResponseForbidden
from functools import wraps
from django.contrib import messages
from django.shortcuts import render
from django.conf import settings
from core.utils.ip_utils import get_client_ip


def login_rate_limit(view_func):
    @wraps(view_func)
    def wrapped_view(request, *args, **kwargs):
        if request.method == 'POST':
            ip = get_client_ip(request)
            # Support both email and username for different login forms
            email = request.POST.get('email', '') or request.POST.get('username', '')
            
            # Create unique cache keys for this IP and email/username combination
            cache_key = f"login_attempts:{ip}:{email}"
            attempts = cache.get(cache_key, 0)
            
            # Get settings
            max_attempts = getattr(settings, 'LOGIN_MAX_ATTEMPTS', 5)
            timeout = getattr(settings, 'LOGIN_TIMEOUT', 600)
            # If attempts exceed max_attempts, check if timeout has passed
            if attempts >= max_attempts:
                # Get the timestamp of when the account was locked
                lock_key = f"login_locked:{ip}:{email}"
                is_locked = cache.get(lock_key)
                
                if is_locked:
                    # Determine which template to use based on the view
                    # Check if this is an admin login by checking the URL or template context
                    template_name = 'auth/login.html'
                    if 'admin' in request.path or request.path.startswith('/admin/'):
                        template_name = 'admin/login.html'
                    
                    # Return the login page with the error message
                    return render(request, template_name, {
                        'login_failed': True,
                        'is_locked': True,
                        'remaining_time': timeout//60
                    })
            
            # Increment attempts counter
            cache.set(cache_key, attempts + 1, timeout)
            
            # If this attempt pushes us over the limit, set the lock
            if attempts + 1 >= max_attempts:
                lock_key = f"login_locked:{ip}:{email}"
                cache.set(lock_key, True, timeout)
        
        return view_func(request, *args, **kwargs)
    return wrapped_view 