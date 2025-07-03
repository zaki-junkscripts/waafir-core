import os
import django
from datetime import datetime
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'waafir.settings')
django.setup()

from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
from core.utils.theme import get_theme_context

def test_email():
    try:
        # Create mock data for the template
        test_email = 'maryambashir005@gmail.com'
        
        # Mock data for the template context
        class MockUser:
            def get_full_name(self):
                return "John Doe"
                
        class MockDocument:
            document_name = "Sample Financial Report.pdf"
            
        class MockVersion:
            version_number = 2.1
            uploaded_by = MockUser()
            upload_timestamp = datetime.now()
            change_description = "Updated quarterly figures and added appendix"
            
        class MockRequest:
            requested_by = MockUser()
            
        context = {
            'request': MockRequest(),
            'document': MockDocument(),
            'version': MockVersion(),
            'url': 'https://app.waafir.com/transactions/sample',
            'now': datetime.now(),
            **get_theme_context()  # Include theme colors
        }
        
        subject = 'Test: New Document Version Uploaded - Theme Verification'
        
        # Render the HTML template with context
        html_message = render_to_string('emails/document_version_uploaded.html', context)
        
        # Create plain text version
        plain_message = """
Test Email: New Document Version Uploaded

Hello John Doe,

A new version of the document you requested has been uploaded to the transaction dataroom.

Document Details:
- Document Name: Sample Financial Report.pdf
- New Version: 2.1
- Uploaded By: John Doe
- Upload Date: {}
- Change Description: Updated quarterly figures and added appendix

You can access this new version directly from the transaction page: https://app.waafir.com/transactions/sample

This is a test email to verify the updated email template with theme colors.

Best regards,
The Waafir Team
        """.format(datetime.now().strftime("%B %d, %Y"))
        
        result = send_mail(
            subject=subject,
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[test_email],
            html_message=html_message,
            fail_silently=False
        )
        
        if result == 1:
            print(f"✓ Test email sent successfully to {test_email}!")
            print("Email includes the updated template with theme colors.")
        else:
            print(f"✗ Email sending failed. Result: {result}")
            
    except Exception as e:
        print(f"Error sending test email: {str(e)}")
        raise

if __name__ == '__main__':
    test_email()
