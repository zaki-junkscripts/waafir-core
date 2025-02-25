from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from core.models import Document, DocumentAccess, CustomUser
import uuid
from django.urls import reverse


class ShareDocumentView(APIView):
    permission_classes = [IsAuthenticated]
    
    def post(self, request, document_id):
        document = get_object_or_404(Document, id=document_id)
        
        # Check if user has permission to share the document
        if document.owner != request.user and not document.access_permissions.filter(
            access_granted_user=request.user,
            can_share=True
        ).exists():
            return Response(
                {"error": "You don't have permission to share this document"},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # Get the email and permissions from request
        email = request.data.get('email')
        can_edit = request.data.get('can_edit', False)
        can_share = request.data.get('can_share', False)
        can_download = request.data.get('can_download', True)
        can_print = request.data.get('can_print', False)
        
        if not email:
            return Response(
                {"error": "Email is required"},
                status=status.HTTP_400_BAD_REQUEST
            )
            
        # Check if user already exists
        user = CustomUser.objects.filter(email=email).first()
        
        # Create or get the access permission
        access, created = DocumentAccess.objects.get_or_create(
            document=document,
            email=email,
            defaults={
                'granted_by': request.user,
                'access_granted_user': user,
                'can_edit': can_edit,
                'can_share': can_share,
                'can_download': can_download,
                'can_print': can_print,
                'can_view': True,
                'invitation_token': str(uuid.uuid4()) if not user else None,
                'invitation_accepted': bool(user)
            }
        )
        
        if not created:
            # Update existing permissions
            access.can_edit = can_edit
            access.can_share = can_share
            access.can_download = can_download
            access.can_print = can_print
            access.save()
        
        # Send email notification/invitation
        if user:
            # Send notification to existing user
            context = {
                'document_name': document.document_name,
                'shared_by': request.user.get_full_name() or request.user.email,
                'login_url': f"{settings.FRONTEND_URL}/login"
            }
            
            email_body = render_to_string('emails/document_shared.html', context)
            
            send_mail(
                subject=f'Document shared with you: {document.document_name}',
                message=email_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email],
                html_message=email_body
            )
        else:
            # Send invitation to new user
            invite_url = f"{settings.FRONTEND_URL}/register?token={access.invitation_token}"
            context = {
                'document_name': document.document_name,
                'shared_by': request.user.get_full_name() or request.user.email,
                'company_name': document.owner.user_business_profiles.select_related('business_profile').first().business_profile.company_name,
                'invite_url': invite_url
            }
            
            email_body = render_to_string('emails/document_share_invitation.html', context)
            
            send_mail(
                subject=f'Invitation to access shared document: {document.document_name}',
                message=email_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email],
                html_message=email_body
            )
        
        return Response({
            "message": "Document shared successfully",
            "is_new_user": not user
        }, status=status.HTTP_200_OK)


class SharedWithMeView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        # Get all documents shared with the user's email
        access_permissions = DocumentAccess.objects.filter(
            email=request.user.email,
            invitation_accepted=True
        ).select_related('document', 'granted_by')
        
        shared_documents = []
        for access in access_permissions:
            shared_documents.append({
                'id': str(access.document.id),
                'name': access.document.document_name,
                'shared_by': {
                    'name': access.granted_by.get_full_name() or access.granted_by.email,
                    'email': access.granted_by.email
                },
                'shared_at': access.created_at.isoformat(),
                'permissions': {
                    'can_edit': access.can_edit,
                    'can_share': access.can_share,
                    'can_download': access.can_download,
                    'can_print': access.can_print,
                    'can_screenshot': access.can_screenshot
                }
            })
        
        return Response(shared_documents) 