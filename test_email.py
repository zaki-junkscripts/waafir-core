import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'waafir.settings')
django.setup()
from django.core.mail import send_mail
from django.conf import settings
def test_email():
    try:
        result = send_mail(
            subject='Test Email from Waafir',
            message='This is a test email to verify email sending functionality.',
