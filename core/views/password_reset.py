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
            plain_message = render_to_string(email_template_name, email_context)
            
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
            
            if result == 1:
                logger.info("✓ Password reset email sent successfully!")
            else:
                logger.error(f"✗ Password reset email sending failed. Result: {result}")
                
        except Exception as e:
            logger.error(f"Error sending password reset email: {str(e)}")
            raise

class CustomPasswordResetView(PasswordResetView):
    template_name = 'auth/password_reset.html'
    email_template_name = 'emails/password_reset.html'
    html_email_template_name = 'emails/password_reset.html'
    subject_template_name = 'emails/password_reset_subject.txt'
    success_url = reverse_lazy('password_reset_done')
    form_class = CustomPasswordResetForm
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(get_theme_context())
        context['year'] = datetime.now().year
        return context
    
    def form_invalid(self, form):
        for field, errors in form.errors.items():
            for error in errors:
                messages.error(self.request, error)
        return render(self.request, self.template_name, {'form': form})

class CustomPasswordResetDoneView(PasswordResetDoneView):
    template_name = 'auth/password_reset_done.html'

class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = 'auth/password_reset_confirm.html'
    success_url = reverse_lazy('password_reset_complete')

class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'auth/password_reset_complete.html' 