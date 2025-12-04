from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from django.shortcuts import get_object_or_404, render, redirect
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from core.models import Document, DocumentAccess, CustomUser, Favorite, Dataroom, UserBusinessProfile
from django.db.models import Exists, OuterRef
import uuid
import logging
from django.urls import reverse
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from core.utils.url_utils import get_invitation_url

logger = logging.getLogger(__name__)

def ensure_dataroom_exists(business_profile):
    """Ensure a dataroom exists for the business profile (only for startups)"""
    # Investors should not have datarooms
    if business_profile.is_investor():
        raise ValueError(f"Cannot create dataroom for investor business profile: {business_profile.company_name}")
    
    try:
        return business_profile.dataroom
    except Dataroom.DoesNotExist:
        return Dataroom.objects.create(
            name=f"{business_profile.company_name}'s Dataroom",
            business_profile=business_profile
        )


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
        can_screenshot = request.data.get('can_screenshot', False)
        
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
                'can_screenshot': can_screenshot,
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
            access.can_screenshot = can_screenshot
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
            invite_url = get_invitation_url(access.invitation_token)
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
    
    def get(self, request, format=None):
        # Get active business profile from session
        active_profile_id = request.session.get('active_business_profile_id')
        
        if active_profile_id:
            try:
                user_business_profile = UserBusinessProfile.objects.select_related('business_profile').get(
                    id=active_profile_id,
                    user=request.user
                )
            except UserBusinessProfile.DoesNotExist:
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fallback to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                if user_business_profile:
                    # Set this as active
                    request.session['active_business_profile_id'] = str(user_business_profile.id)
        else:
            # Fallback to first profile if no active profile is set
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            if user_business_profile:
                # Set this as active
                request.session['active_business_profile_id'] = str(user_business_profile.id)
        
        # If user has no business profile but has invitation info, let them proceed with onboarding
        if not user_business_profile and request.session.get('invitation_info'):
            return redirect('company_choice')
        
        # If user has no business profile, start onboarding
        if not user_business_profile:
            return redirect('onboarding_step_one')
        
        # If user hasn't signed NDA, redirect to NDA step
        if not request.user.nda_signed:
            return redirect('onboarding_step_two')
        
        # If user hasn't completed KYC/AML, redirect to that step
        if not request.user.has_completed_kyc:
            return redirect('onboarding_step_three')

        # Get all documents shared with the user's email (both pending and accepted)
        shared_documents = Document.objects.filter(
            access_permissions__email=request.user.email
        ).select_related(
            'latest_version', 
            'owner',
            'dataroom'
        ).prefetch_related(
            'access_permissions',
            'access_permissions__granted_by'
        ).annotate(
            is_favorite=Exists(
                Favorite.objects.filter(
                    user=request.user,
                    document=OuterRef('pk')
                )
            )
        ).distinct().order_by('-updated_at')

        # Add pagination
        page = request.GET.get('page', 1)
        paginator = Paginator(shared_documents, 5)  # Show 5 documents per page
        try:
            documents_page = paginator.page(page)
        except PageNotAnInteger:
            documents_page = paginator.page(1)
        except EmptyPage:
            documents_page = paginator.page(paginator.num_pages)

        # If the request is for API response
        if request.headers.get('Accept') == 'application/json':
            documents_data = []
            for doc in documents_page:
                # Get the access permission for the current user
                access = doc.access_permissions.filter(email=request.user.email).first()
                if access:
                    documents_data.append({
                        'id': str(doc.id),
                        'name': doc.document_name,
                        'shared_by': {
                            'name': access.granted_by.get_full_name() or access.granted_by.email,
                            'email': access.granted_by.email
                        },
                        'shared_at': access.created_at.isoformat() if access.created_at else None,
                        'invitation_accepted': access.invitation_accepted,
                        'permissions': {
                            'can_edit': access.can_edit,
                            'can_share': access.can_share,
                            'can_download': access.can_download,
                            'can_print': access.can_print,
                            'can_screenshot': access.can_screenshot
                        }
                    })
            return Response({
                'documents': documents_data,
                'total_pages': paginator.num_pages,
                'current_page': documents_page.number,
                'has_next': documents_page.has_next(),
                'has_previous': documents_page.has_previous()
            })

        # For template rendering
        business_profile = user_business_profile.business_profile
        dataroom = ensure_dataroom_exists(business_profile)
        
        # Prepare documents with their access permissions for the template
        documents_with_permissions = []
        for doc in documents_page:
            access = doc.access_permissions.filter(email=request.user.email).first()
            if access:
                doc.current_access = access  # Attach access permissions to the document
                documents_with_permissions.append(doc)
        
        context = {
            'dataroom': dataroom,
            'documents': documents_with_permissions,
            'is_shared_page': True,
            'breadcrumbs': [('Dataroom', '/'), ('Shared with Me', None)],
            'page_obj': documents_page,
            'is_paginated': True
        }
        return render(request, 'dataroom/shared.html', context)


class AcceptInvitationView(APIView):
    permission_classes = [IsAuthenticated]
    
    def post(self, request, document_id):
        document = get_object_or_404(Document, id=document_id)
        access = get_object_or_404(
            DocumentAccess,
            document=document,
            email=request.user.email,
            invitation_accepted=False
        )
        
        # Accept the invitation
        access.invitation_accepted = True
        access.access_granted_user = request.user
        access.save()
        
        # Send notification to document owner
        context = {
            'user_name': request.user.get_full_name() or request.user.email,
            'document_name': document.document_name
        }
        
        email_body = render_to_string('emails/invitation_accepted.html', context)
        
        send_mail(
            subject=f'Document invitation accepted: {document.document_name}',
            message=email_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[document.owner.email],
            html_message=email_body
        )
        
        return Response({
            "message": "Invitation accepted successfully"
        }, status=status.HTTP_200_OK)


class RejectInvitationView(APIView):
    permission_classes = [IsAuthenticated]
    
    def post(self, request, document_id):
        document = get_object_or_404(Document, id=document_id)
        access = get_object_or_404(
            DocumentAccess,
            document=document,
            email=request.user.email,
            invitation_accepted=False
        )
        
        # Store owner email before deleting access
        owner_email = document.owner.email
        document_name = document.document_name
        
        # Delete the access permission
        access.delete()
        
        # Send notification to document owner
        context = {
            'user_name': request.user.get_full_name() or request.user.email,
            'document_name': document_name
        }
        
        email_body = render_to_string('emails/invitation_rejected.html', context)
        
        send_mail(
            subject=f'Document invitation rejected: {document_name}',
            message=email_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[owner_email],
            html_message=email_body
        )
        
        return Response({
            "message": "Invitation rejected successfully"
        }, status=status.HTTP_200_OK) 