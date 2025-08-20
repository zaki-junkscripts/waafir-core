from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from datetime import datetime
from ..utils.theme import get_theme_context


@method_decorator(csrf_exempt, name='dispatch')
class ContactFormView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data if hasattr(request, 'data') else request.POST

        full_name = (data.get('fullName') or data.get('name') or '').strip()
        company_name = (data.get('companyName') or data.get('company') or '').strip()
        email = (data.get('email') or '').strip()
        mobile_number = (data.get('mobileNumber') or data.get('phone') or '').strip()
        query = (data.get('query') or data.get('message') or '').strip()

        if not email or not query:
            return Response({'success': False, 'error': 'email and query are required'}, status=400)

        try:
            context = {
                'full_name': full_name,
                'company_name': company_name,
                'email': email,
                'mobile_number': mobile_number,
                'query': query,
                'submitted_at': datetime.now(),
                'year': datetime.now().year,
                **get_theme_context(),
            }

            subject = f"New Waafir.io contact us message from {full_name or email}"

            html_message = render_to_string('emails/contact_form.html', context)
            plain_message = render_to_string('emails/contact_form.txt', context)

            recipient = getattr(settings, 'CONTACT_FORM_RECIPIENT', settings.DEFAULT_FROM_EMAIL)

            send_mail(
                subject=subject,
                message=plain_message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient],
                html_message=html_message,
                fail_silently=False,
            )

            return Response({'status': 'success'}, status=200)
        except Exception as e:
            return Response({'status': 'error', 'error': str(e)}, status=500)


