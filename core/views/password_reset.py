from django.contrib.auth.views import PasswordResetView, PasswordResetDoneView, PasswordResetConfirmView, PasswordResetCompleteView
from django.contrib.auth.forms import PasswordResetForm
from django.urls import reverse_lazy
from django.shortcuts import render
from django.contrib import messages
from django.template.loader import render_to_string
from datetime import datetime
from ..utils.theme import get_theme_context
import logging

logger = logging.getLogger(__name__)

class CustomPasswordResetForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        self.is_admin = kwargs.pop('is_admin', False)
        super().__init__(*args, **kwargs)
        
    def clean_email(self):
        email = self.cleaned_data.get('email')
        from django.contrib.auth import get_user_model
        User = get_user_model()
        if not User.objects.filter(email__iexact=email, is_active=True).exists():
            from django import forms
            raise forms.ValidationError("There is no active user registered with this email address.")
        return email

    def get_users(self, email):
        """Given an email, return matching user(s) who should receive a reset.
        We override this to allow users with unusable passwords (e.g. Google OAuth)
        to reset/set their password.
        """
        from django.contrib.auth import get_user_model
        User = get_user_model()
        email_field_name = User.get_email_field_name()
        active_users = User._default_manager.filter(
            **{
                '%s__iexact' % email_field_name: email,
                'is_active': True,
            }
        )
        return (u for u in active_users)

    def send_mail(self, subject_template_name, email_template_name,
                 context, from_email, to_email, html_email_template_name=None):
        """
        Override send_mail to use custom theme colors
        """
        try:            
            # Create email context with theme and year
            email_context = {
                **context,
                **get_theme_context(),
                'year': datetime.now().year
            }
            
            # Render the subject
            subject = render_to_string(subject_template_name, email_context)
            # Remove newlines from subject to avoid header injection
            subject = ''.join(subject.splitlines())
            
            # Render the email body
            html_message = render_to_string(email_template_name, email_context)
            plain_message = render_to_string('emails/password_reset.txt', email_context)
            
            # Send the email
            from django.core.mail import send_mail
            result = send_mail(
                subject=subject,
                message=plain_message,
                from_email=from_email,
                recipient_list=[to_email],
                html_message=html_message,
                fail_silently=False
            )
                
        except Exception as e:
            logger.error(f"Error sending password reset email: {str(e)}")
            raise

class CustomPasswordResetView(PasswordResetView):
    template_name = 'auth/password_reset.html'
    subject_template_name = 'emails/password_reset_subject.txt'
    form_class = CustomPasswordResetForm
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        # Pass information about whether this is an admin request
        kwargs['is_admin'] = '/admin/' in self.request.path
        return kwargs
    
    def get_success_url(self):
        # Check if this is an admin request based on the URL path
        if '/admin/' in self.request.path:
            return reverse_lazy('admin_password_reset_done')
        return reverse_lazy('password_reset_done')
    
    def dispatch(self, request, *args, **kwargs):
        # Set the email templates based on whether this is an admin request
        if '/admin/' in request.path:
            self.email_template_name = 'emails/password_reset_admin.html'
            self.html_email_template_name = 'emails/password_reset_admin.html'
        else:
            self.email_template_name = 'emails/password_reset.html'
            self.html_email_template_name = 'emails/password_reset.html'
        return super().dispatch(request, *args, **kwargs)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(get_theme_context())
        context['year'] = datetime.now().year
        return context

    def form_valid(self, form):
        # Set extra_email_context based on whether this is an admin request
        if '/admin/' in self.request.path:
            self.extra_email_context = {
                'reset_url_prefix': 'admin/'
            }
        return super().form_valid(form)

    def form_invalid(self, form):
        for field, errors in form.errors.items():
            for error in errors:
                messages.error(self.request, error)
        return render(self.request, self.template_name, {'form': form})

class CustomPasswordResetDoneView(PasswordResetDoneView):
    template_name = 'auth/password_reset_done.html'

class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = 'auth/password_reset_confirm.html'
    
    def get_success_url(self):
        # Check if this is an admin request based on the URL path
        if '/admin/' in self.request.path:
            return reverse_lazy('admin_password_reset_complete')
        return reverse_lazy('password_reset_complete')

class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'auth/password_reset_complete.html' 