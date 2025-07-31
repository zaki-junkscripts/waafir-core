from django.db.models import Sum
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.utils.html import format_html
from django.urls import reverse
import logging
import json
import time
import random
import requests
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from core.models.dataroom import Dataroom
from core.models.business_profile import BusinessProfile
from core.models.document import Document
from core.models.document_version import DocumentVersion
from core.utils.s3_utils import upload_dataroom_file_to_s3
from core.utils.document_utils import get_mime_type_from_file
from django.contrib import admin
from django.template.context_processors import csrf
    

logger = logging.getLogger(__name__)

def is_superuser(user):
    """Check if user is a superuser"""
    return user.is_superuser

def admin_dashboard(request):
    """Custom admin dashboard view that includes dataroom storage statistics"""
    # Calculate storage usage for each dataroom
    dataroom_storage = []
    
    for dataroom in Dataroom.objects.all():
        # Sum the size of all documents in the dataroom
        total_size = dataroom.documents.filter(archived=False).aggregate(
            total=Sum('size')
        )['total'] or 0
        
        dataroom_storage.append({
            'name': dataroom.name,
            'storage_used': total_size
        })
    
    context = {
        'dataroom_storage': dataroom_storage,
    }
    
    return render(request, 'admin/index.html', context) 

@login_required
@user_passes_test(is_superuser)
def performance_data_upload_view(request, business_profile_id):
    """
    Admin view for performance data upload to startup organizations
    """
    business_profile = get_object_or_404(BusinessProfile, id=business_profile_id)
    
    # Check if this is a startup organization
    if business_profile.user_profile_type != BusinessProfile.UserProfileType.STARTUP:
        messages.error(request, 'Historical upload is only available for startup organizations.')
        return redirect('admin:core_businessprofile_changelist')
    
    # Get or create dataroom for the business profile
    dataroom = Dataroom.objects.get_or_create(
        business_profile=business_profile,
        defaults={
            'name': f"{business_profile.company_name}'s Dataroom",
            'storage_limit': 1024**3,  # 1GB default
            'max_file_size': 100 * 1024**2,  # 100MB default
        }
    )
    
    # Handle AJAX requests for API uploads
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return handle_csv_api_upload(request, business_profile_id)
    
    # Get admin context and add our custom variables
    context = admin.site.each_context(request)
    context.update({
        'business_profile': business_profile,
        'dataroom': dataroom
    })
    
    return render(request, 'admin/core/business_profile/performance_data_upload.html', context)


def handle_csv_api_upload(request, business_profile_id):
    """
    Handle CSV upload via API call with mocked responses
    """
    try:
        # Get form data
        data_type = request.POST.get('data_type', '')
        file = request.FILES.get('file')
        
        if not file:
            return JsonResponse({
                'success': False,
                'error': 'No file provided'
            })
        
        # Validate file type
        if not file.name.lower().endswith('.csv'):
            return JsonResponse({
                'success': False,
                'error': 'Only CSV files are allowed'
            })
        
        # Validate data type
        valid_data_types = ['borrowers', 'collateral-valuation', 'collateral', 'loan', 'payment', 'scheduled-repayment']
        if data_type not in valid_data_types:
            return JsonResponse({
                'success': False,
                'error': f'Invalid data type: {data_type}'
            })
        
        # Mock API call with random success/failure
        success_rate = 0.8  # 80% success rate for testing
        is_success = random.random() < success_rate
        
        # Simulate processing time
        time.sleep(random.uniform(0.5, 2.0))
        
        if is_success:
            # Mock successful response
            return JsonResponse({
                'success': True,
                'message': f'{data_type.replace("-", " ").title()} CSV uploaded successfully',
                'data_type': data_type,
                'filename': file.name,
                'file_size': file.size
            })
        else:
            # Mock error response
            error_messages = [
                f'Invalid CSV format in {file.name}',
                f'Missing required columns in {data_type} data',
                'API server temporarily unavailable',
                f'Duplicate entries found in {file.name}',
                'File size too large for processing'
            ]
            return JsonResponse({
                'success': False,
                'error': random.choice(error_messages),
                'data_type': data_type,
                'filename': file.name
            })
            
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': f'Server error: {str(e)}'
        })


# For future implementation with real API calls
def call_csv_upload_api(file, data_type, startup_id, lender_id=''):
    """
    Call the actual CSV upload API endpoint
    """
    api_endpoints = {
        'borrowers': 'http://localhost:8000/csv-uploads/borrowers',
        'collateral-valuation': 'http://localhost:8000/csv-uploads/collateral-valuation',
        'collateral': 'http://localhost:8000/csv-uploads/collateral',
        'loan': 'http://localhost:8000/csv-uploads/loan',
        'payment': 'http://localhost:8000/csv-uploads/payment',
        'scheduled-repayment': 'http://localhost:8000/csv-uploads/scheduled-repayment'
    }
    
    endpoint = api_endpoints.get(data_type)
    if not endpoint:
        return {'success': False, 'error': f'Unknown data type: {data_type}'}
    
    try:
        files = {'file': (file.name, file, 'text/csv')}
        data = {
            'lender_id': lender_id,
            'startup_id': startup_id
        }
        headers = {
            'X-API-Key': 'waafir-api-key-123'
        }
        
        response = requests.post(endpoint, files=files, data=data, headers=headers, timeout=30)
        
        if response.status_code == 200:
            return {'success': True, 'data': response.json()}
        else:
            return {'success': False, 'error': f'API error: {response.status_code}'}
            
    except requests.RequestException as e:
        return {'success': False, 'error': f'Network error: {str(e)}'}