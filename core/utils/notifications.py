from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from core.models import DocumentVersionRequest

def send_document_version_request_notification(request):
    """Send notification about a new document version request"""
    subject = f"New Document Version Request: {request.document.document_name}"
    message = render_to_string('emails/document_version_request.html', {
        'request': request,
        'document': request.document,
        'requested_by': request.requested_by,
    })
    
    # Get recipients (startup owners and editors)
    recipients = []
    for profile in request.document.business_profile.user_business_profiles.all():
        if profile.role in ['owner', 'editor']:
            recipients.append(profile.user.email)
    
    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        recipients,
        html_message=message,
        fail_silently=False,
    )

def send_document_version_request_status_update(request):
    """Send notification about document version request status update"""
    subject = f"Document Version Request Update: {request.document.document_name}"
    message = render_to_string('emails/document_version_request_status.html', {
        'request': request,
        'document': request.document,
        'status': request.status,
    })
    
    # Send to the investor who made the request
    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [request.requested_by.email],
        html_message=message,
        fail_silently=False,
    )

def send_document_version_uploaded_notification(request):
    """Send notification when a new document version is uploaded"""
    subject = f"New Document Version Available: {request.document.document_name}"
    message = render_to_string('emails/document_version_uploaded.html', {
        'request': request,
        'document': request.document,
        'new_version': request.new_version,
    })
    
    # Send to the investor who made the request
    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [request.requested_by.email],
        html_message=message,
        fail_silently=False,
    ) 