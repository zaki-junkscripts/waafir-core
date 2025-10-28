from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect
from django.utils import timezone
from django.urls import reverse
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from core.models import (
    DocumentVersionRequest,
    Document,
    Transaction,
    TransactionDocument,
    TransactionAccess,
    UserBusinessProfile,
    DocumentVersion
)
from core.permissions import is_investor, is_startup_owner_or_editor
import logging
from django.http import JsonResponse
from core.utils.s3_utils import upload_dataroom_file_to_s3
from core.utils.document_utils import get_mime_type_from_file
from core.utils.theme import get_theme_context

logger = logging.getLogger(__name__)

@login_required(login_url='login')
@require_POST
@csrf_protect
def request_document_version(request, pk):
    """
    Handle document version requests from investors.
    This view is used when an investor requests a new version of a document in a transaction.
    """
    try:
        # Get the transaction
        transaction = get_object_or_404(Transaction, pk=pk)
        
        # Validate user is an investor with access to this transaction
        if not is_investor(request.user):
            if request.headers.get('Content-Type') == 'application/json' or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': 'Only investors can request document versions.'}, status=403)
            messages.error(request, 'Only investors can request document versions.')
            return redirect('investor-transaction-detail', pk=transaction.pk)
            
        # Get the active business profile from session
        active_profile_id = request.session.get('active_business_profile_id')
        if not active_profile_id:
            if request.headers.get('Content-Type') == 'application/json' or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': 'No active business profile selected.'}, status=400)
            messages.error(request, 'No active business profile selected.')
            return redirect('investor-transaction-detail', pk=transaction.pk)
            
        try:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').get(
                id=active_profile_id,
                user=request.user
            )
        except UserBusinessProfile.DoesNotExist:
            if request.headers.get('Content-Type') == 'application/json' or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': 'Invalid business profile selected.'}, status=400)
            messages.error(request, 'Invalid business profile selected.')
            return redirect('investor-transaction-detail', pk=transaction.pk)
            
        transaction_access = TransactionAccess.objects.filter(
            transaction=transaction,
            investor=user_business_profile.business_profile,
            invitation_accepted=True
        ).first()
        
        if not transaction_access:
            if request.headers.get('Content-Type') == 'application/json' or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': 'You do not have access to this transaction.'}, status=403)
            messages.error(request, 'You do not have access to this transaction.')
            return redirect('investor-transaction-detail', pk=transaction.pk)
        
        # Check if transaction is completed
        if transaction.status == 'COMPLETED':
            if request.headers.get('Content-Type') == 'application/json' or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': 'Cannot request document versions from completed transactions.'}, status=400)
            messages.error(request, 'Cannot request document versions from completed transactions.')
            return redirect('investor-transaction-detail', pk=transaction.pk)
        
        # Get and validate form data
        document_id = request.POST.get('document_id')
        reason = request.POST.get('reason')
        notes = request.POST.get('notes', '')
        
        if not document_id or not reason:
            if request.headers.get('Content-Type') == 'application/json' or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': 'Document ID and reason are required.'}, status=400)
            messages.error(request, 'Document ID and reason are required.')
            return redirect('investor-transaction-detail', pk=transaction.pk)
            
        # Ensure document exists in this transaction
        try:
            transaction_document = TransactionDocument.objects.get(
                transaction=transaction,
                document_id=document_id,
                is_latest=True
            )
        except TransactionDocument.DoesNotExist:
            if request.headers.get('Content-Type') == 'application/json' or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': 'Document not found in this transaction.'}, status=404)
            messages.error(request, 'Document not found in this transaction.')
            return redirect('investor-transaction-detail', pk=transaction.pk)
            
        # Create the version request
        version_request = DocumentVersionRequest.objects.create(
            document=transaction_document.document,
            requested_by=request.user,
            transaction=transaction,
            request_reason=reason,
            additional_notes=notes,
            status='PENDING'
        )
        
        # Send notification email to transaction owner
        try:
            # Build the document URL for viewing (startup owner uses different URL pattern than investors)
            document_url = request.build_absolute_uri(
                reverse('transaction-document-preview', kwargs={
                    'pk': transaction.pk,
                    'document_id': transaction_document.document.id
                })
            )
            
            context = {
                'transaction': transaction,
                'document': transaction_document.document,
                'requester': request.user,
                'requester_company': user_business_profile.business_profile.company_name,
                'reason': reason,
                'notes': notes,
                'document_url': document_url,
                'url': request.build_absolute_uri(reverse('transaction-detail', kwargs={'pk': transaction.pk})),
                **get_theme_context()
            }
            
            subject = f"New document version requested - {transaction.startup.company_name}"
            html_message = render_to_string('emails/document_version_requested.html', context)
            plain_message = render_to_string('emails/document_version_requested.txt', context)
            
            send_mail(
                subject=subject,
                message=plain_message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[transaction.owner.email],
                html_message=html_message
            )
        except Exception as e:
            logger.error(f"Error sending document version request email: {str(e)}")
            # Continue even if email fails
        
        success_message = f'Your request for a new version of "{transaction_document.document.document_name}" has been submitted.'
        
        # Return appropriate response based on request type
        if request.headers.get('Content-Type') == 'application/json' or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': True, 
                'message': success_message,
                'document_name': transaction_document.document.document_name
            })
        
        messages.success(request, success_message)
        
        # Preserve folder context when redirecting
        folder_param = request.GET.get('folder')
        redirect_url = reverse('investor-transaction-detail', kwargs={'pk': transaction.pk})
        if folder_param:
            redirect_url += f'?folder={folder_param}'
        
        return redirect(redirect_url)
        
    except Exception as e:
        logger.exception(f"Error requesting document version: {str(e)}")
        error_message = 'An error occurred while processing your request.'
        
        if request.headers.get('Content-Type') == 'application/json' or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'success': False, 'error': error_message}, status=500)
        
        messages.error(request, error_message)
        
        # Preserve folder context when redirecting
        folder_param = request.GET.get('folder')
        redirect_url = reverse('investor-transaction-detail', kwargs={'pk': transaction.pk})
        if folder_param:
            redirect_url += f'?folder={folder_param}'
            
        return redirect(redirect_url)

@login_required(login_url='login')
@require_POST
@csrf_protect
def approve_document_version_request(request, request_id):
    """
    Handle approval of document version requests by startup owners/editors.
    """
    try:
        version_request = get_object_or_404(DocumentVersionRequest, id=request_id)
        
        # Check if transaction is completed
        if version_request.transaction.status == 'COMPLETED':
            messages.error(request, 'Cannot approve version requests for completed transactions.')
            return redirect('transaction-detail', pk=version_request.transaction.pk)
            
        # Validate user has permission to approve
        if not is_startup_owner_or_editor(request.user):
            messages.error(request, 'You do not have permission to approve version requests.')
            return redirect('transaction-detail', pk=version_request.transaction.pk)
            
        if version_request.transaction.owner != request.user:
            messages.error(request, 'You can only approve requests for your own transactions.')
            return redirect('transaction-detail', pk=version_request.transaction.pk)
            
        # Update request status
        version_request.status = 'APPROVED'
        version_request.approved_by = request.user
        version_request.approved_at = timezone.now()
        version_request.save()
        
        # Send notification to investor
        try:
            context = {
                'request': version_request,
                'url': request.build_absolute_uri(
                    reverse('investor-transaction-detail', kwargs={'pk': version_request.transaction.pk})
                ),
                **get_theme_context()  # Include theme colors
            }
            
            subject = f"Document version request approved - {version_request.transaction.startup.company_name}"
            html_message = render_to_string('emails/document_version_request_approved.html', context)
            plain_message = render_to_string('emails/document_version_request_approved.txt', context)
            
            send_mail(
                subject=subject,
                message=plain_message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[version_request.requested_by.email],
                html_message=html_message
            )
        except Exception as e:
            logger.error(f"Error sending approval notification: {str(e)}")
            
        messages.success(request, 'Document version request approved successfully.')
        return redirect('transaction-detail', pk=version_request.transaction.pk)
        
    except Exception as e:
        logger.exception(f"Error approving document version request: {str(e)}")
        messages.error(request, 'An error occurred while processing your request.')
        return redirect('transaction-detail', pk=version_request.transaction.pk)

@login_required(login_url='login')
@require_POST
@csrf_protect
def reject_document_version_request(request, request_id):
    """
    Handle rejection of document version requests by startup owners/editors.
    """
    try:
        version_request = get_object_or_404(DocumentVersionRequest, id=request_id)
        rejection_reason = request.POST.get('rejection_reason')
        
        if not rejection_reason:
            messages.error(request, 'Please provide a reason for rejecting the request.')
            return redirect('transaction-detail', pk=version_request.transaction.pk)
            
        # Check if transaction is completed
        if version_request.transaction.status == 'COMPLETED':
            messages.error(request, 'Cannot reject version requests for completed transactions.')
            return redirect('transaction-detail', pk=version_request.transaction.pk)
            
        # Validate user has permission to reject
        if not is_startup_owner_or_editor(request.user):
            messages.error(request, 'You do not have permission to reject version requests.')
            return redirect('transaction-detail', pk=version_request.transaction.pk)
            
        if version_request.transaction.owner != request.user:
            messages.error(request, 'You can only reject requests for your own transactions.')
            return redirect('transaction-detail', pk=version_request.transaction.pk)
            
        # Update request status
        version_request.status = 'REJECTED'
        version_request.rejected_by = request.user
        version_request.rejected_at = timezone.now()
        version_request.rejection_reason = rejection_reason
        version_request.save()
        
        # Send notification to investor
        try:
            context = {
                'request': version_request,
                'rejection_reason': rejection_reason,
                'url': request.build_absolute_uri(
                    reverse('investor-transaction-detail', kwargs={'pk': version_request.transaction.pk})
                ),
                **get_theme_context()  # Include theme colors
            }
            
            subject = f"Document version request rejected - {version_request.transaction.startup.company_name}"
            html_message = render_to_string('emails/document_version_request_rejected.html', context)
            plain_message = render_to_string('emails/document_version_request_rejected.txt', context)
            
            send_mail(
                subject=subject,
                message=plain_message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[version_request.requested_by.email],
                html_message=html_message
            )
        except Exception as e:
            logger.error(f"Error sending rejection notification: {str(e)}")
            
        messages.success(request, 'Document version request rejected successfully.')
        return redirect('transaction-detail', pk=version_request.transaction.pk)
        
    except Exception as e:
        logger.exception(f"Error rejecting document version request: {str(e)}")
        messages.error(request, 'An error occurred while processing your request.')
        return redirect('transaction-detail', pk=version_request.transaction.pk)

@login_required(login_url='login')
def get_document_version_requests(request):
    """
    List document version requests for the current user.
    For investors: shows their own requests
    For startup owners/editors: shows requests for their transactions
    """
    try:
        if is_investor(request.user):
            # Get requests made by the investor
            requests = DocumentVersionRequest.objects.filter(
                requested_by=request.user
            ).select_related(
                'document',
                'transaction',
                'transaction__startup'
            ).order_by('-created_at')
        else:
            # Get requests for transactions owned by the startup owner/editor
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            if not user_business_profile or not user_business_profile.business_profile:
                return JsonResponse({'error': 'No business profile found'}, status=400)
                
            requests = DocumentVersionRequest.objects.filter(
                transaction__startup=user_business_profile.business_profile
            ).select_related(
                'document',
                'transaction',
                'transaction__startup',
                'requested_by'
            ).order_by('-created_at')
            
        # Format the response
        requests_data = []
        for req in requests:
            requests_data.append({
                'id': str(req.id),
                'document_id': str(req.document.id),
                'document_name': req.document.document_name,
                'transaction_id': req.transaction.id,
                'transaction_name': req.transaction.startup.company_name,
                'status': req.status,
                'reason': req.request_reason,
                'notes': req.additional_notes,
                'created_at': req.created_at.isoformat(),
                'requested_by': {
                    'id': req.requested_by.id,
                    'name': req.requested_by.get_full_name() or req.requested_by.email
                }
            })
            
        return JsonResponse({'requests': requests_data})
        
    except Exception as e:
        logger.exception(f"Error getting document version requests: {str(e)}")
        return JsonResponse({'error': 'An error occurred while fetching requests'}, status=500)

@login_required(login_url='login')
@require_POST
@csrf_protect
def upload_new_version_for_request(request, request_id):
    """
    Handle uploading a new document version in response to a version request.
    """
    try:
        # Get the version request
        version_request = get_object_or_404(DocumentVersionRequest, id=request_id)
        document = version_request.document
        transaction = version_request.transaction

        # Check if transaction is completed
        if transaction.status == 'COMPLETED':
            return JsonResponse({
                'error': 'Cannot upload new versions for completed transactions.'
            }, status=400)
            
        # Validate user has permission to upload new versions
        if not is_startup_owner_or_editor(request.user):
            return JsonResponse({
                'error': 'You do not have permission to upload document versions.'
            }, status=403)
            
        # Verify ownership of the transaction
        if transaction.owner != request.user and transaction.startup.owner != request.user:
            return JsonResponse({
                'error': 'You can only upload versions for your own transactions.'
            }, status=403)
            
        # Check if file is provided
        if 'file' not in request.FILES:
            return JsonResponse({
                'error': 'No file provided'
            }, status=400)
            
        file = request.FILES['file']
        
        # Use the utility to get the document type
        document_type = get_mime_type_from_file(file)
        
        # Validate file type and name
        if document_type != document.document_type:
            return JsonResponse({
                'error': 'New version must be the same file type as the original document'
            }, status=400)
        
        # Upload file to S3
        business_profile = document.dataroom.business_profile
        success, result = upload_dataroom_file_to_s3(
            file,
            business_profile.user_profile_type,
            str(business_profile.id),
            str(document.dataroom.id),
            document.document_path
        )
        
        if not success:
            return JsonResponse({
                'error': f'Failed to upload file: {result}'
            }, status=500)
        
        # Get the next version number
        latest_version = document.versions.order_by('-version_number').first()
        next_version_number = (latest_version.version_number + 1) if latest_version else 1
        
        # Create new version
        version = DocumentVersion.objects.create(
            document=document,
            uploaded_by=request.user,
            document_path=result,  # S3 URL
            change_description=request.POST.get('description', ''),
            version_number=next_version_number,
            archived=False
        )
        
        # Update document with latest version and unarchive if needed
        document.latest_version = version
        if document.archived:
            document.archived = False
        document.save()
        
        # Update transaction document to use the new version
        transaction_docs = TransactionDocument.objects.filter(
            transaction=transaction,
            document=document
        )
        if transaction_docs.exists():
            transaction_docs.update(
                version=version.version_number,
                is_latest=True
            )
            
        # Update the version request status to COMPLETED
        version_request.status = 'COMPLETED'
        version_request.completed_at = timezone.now()
        version_request.new_version = version
        version_request.save()
        
        # Notify the requester that a new version has been uploaded
        try:
            context = {
                'request': version_request,
                'document': document,
                'version': version,
                'transaction': transaction,
                'url': request.build_absolute_uri(
                    reverse('investor-transaction-detail', kwargs={'pk': transaction.pk})
                ),
                **get_theme_context()  # Include theme colors
            }
            
            subject = f"New document version uploaded - {transaction.startup.company_name}"
            html_message = render_to_string('emails/document_version_uploaded.html', context)
            plain_message = render_to_string('emails/document_version_uploaded.txt', context)
            
            send_mail(
                subject=subject,
                message=plain_message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[version_request.requested_by.email],
                html_message=html_message
            )
        except Exception as e:
            logger.error(f"Error sending new version upload notification: {str(e)}")
            # Continue even if email fails
        
        return JsonResponse({
            'success': True,
            'version': version.version_number,
            'message': 'New version uploaded successfully.'
        })
        
    except Exception as e:
        logger.exception(f"Error uploading new version for request: {str(e)}")
        return JsonResponse({
            'error': f'An error occurred: {str(e)}'
        }, status=500) 