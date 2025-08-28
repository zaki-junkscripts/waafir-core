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
import uuid
from datetime import datetime, timezone
from django.conf import settings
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
    Handle CSV upload via real API call and return queued status
    """
    try:
        data_type = request.POST.get('data_type', '')
        file = request.FILES.get('file')

        if not file:
            return JsonResponse({'success': False, 'error': 'No file provided'})

        if not file.name.lower().endswith('.csv'):
            return JsonResponse({'success': False, 'error': 'Only CSV files are allowed'})

        # Map admin UI slugs to API path segments
        api_slug_map = {
            'borrowers': 'borrowers',
            'collateral-valuations': 'collateral-valuations',
            'collaterals': 'collaterals',
            'loans': 'loans',
            'payments': 'payments',
            'scheduled-repayments': 'scheduled-repayments',
        }

        if data_type not in api_slug_map:
            return JsonResponse({'success': False, 'error': f'Invalid data type: {data_type}'})

        # Fetch keys
        business_profile = get_object_or_404(BusinessProfile, id=business_profile_id)
        lender_api_key = business_profile.get_lender_api_key()
        master_key = getattr(settings, 'WAAFIR_MASTER_API_KEY', '')
        base_url = getattr(settings, 'WAAFIR_API_URL', 'https://staging-api.waafir.io')

        if not master_key:
            return JsonResponse({'success': False, 'error': 'Master API key not configured'})
        if not lender_api_key:
            return JsonResponse({'success': False, 'error': 'Lender API key not available for this profile'})

        endpoint = f"{base_url.rstrip('/')}/csv-uploads/{api_slug_map[data_type]}"

        files = {
            'file': (file.name, file.read(), 'text/csv')
        }
        headers = {
            'accept': 'application/json',
            'X-API-Key': lender_api_key,
            'X-Master-API-Key': master_key,
        }

        # Send request
        resp = requests.post(endpoint, headers=headers, files=files, timeout=300)

        if resp.status_code >= 200 and resp.status_code < 300:
            try:
                payload = resp.json()
            except ValueError:
                payload = None

            # Return queued status to front-end
            return JsonResponse({
                'success': True,
                'message': 'Queued for processing',
                'data_type': data_type,
                'filename': file.name,
                'api_response': payload,
            })
        else:
            # Try extract error from response
            try:
                err = resp.json()
            except ValueError:
                err = {'detail': resp.text}
            return JsonResponse({
                'success': False,
                'error': f"API error {resp.status_code}: {err if isinstance(err, str) else err.get('detail') or err}",
                'data_type': data_type,
                'filename': file.name
            })

    except requests.RequestException as e:
        return JsonResponse({'success': False, 'error': f'Network error: {str(e)}'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': f'Server error: {str(e)}'})

@login_required
@user_passes_test(is_superuser)
@require_http_methods(["GET"])
def performance_data_status(request, business_profile_id):
    """
    Proxy endpoint to fetch CSV upload statuses from Waafir API using server-side credentials.
    """
    try:
        # Mock mode for development or quick UI verification
        if request.GET.get('mock') == '1':
            now_iso = datetime.now(timezone.utc).isoformat()
            data = [
                {
                    "id": str(uuid.uuid4()),
                    "lender_id": "LENDER_MOCK_001",
                    "csv_type": "borrowers",
                    "s3_path": "s3://dev-waafir-dataroom/startup-demo/historical_data/borrowers.csv",
                    "status": "pending",
                    "failure_reason": None,
                    "records_loaded": 0,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                },
                {
                    "id": str(uuid.uuid4()),
                    "lender_id": "LENDER_MOCK_001",
                    "csv_type": "loans",
                    "s3_path": "s3://dev-waafir-dataroom/startup-demo/historical_data/loans.csv",
                    "status": "processed",
                    "failure_reason": None,
                    "records_loaded": 128,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                },
                {
                    "id": str(uuid.uuid4()),
                    "lender_id": "LENDER_MOCK_001",
                    "csv_type": "collaterals",
                    "s3_path": "s3://dev-waafir-dataroom/startup-demo/historical_data/collaterals.csv",
                    "status": "processed",
                    "failure_reason": None,
                    "records_loaded": 128,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                },
                {
                    "id": str(uuid.uuid4()),
                    "lender_id": "LENDER_MOCK_001",
                    "csv_type": "payments",
                    "s3_path": "s3://dev-waafir-dataroom/startup-demo/historical_data/payments.csv",
                    "status": "processed",
                    "failure_reason": None,
                    "records_loaded": 128,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                },
            ]
            return JsonResponse(data, safe=False)

        business_profile = get_object_or_404(BusinessProfile, id=business_profile_id)
        lender_api_key = business_profile.get_lender_api_key()
        master_key = getattr(settings, 'WAAFIR_MASTER_API_KEY', '')
        base_url = getattr(settings, 'WAAFIR_API_URL', 'https://staging-api.waafir.io')

        if not master_key:
            return JsonResponse({'detail': 'Master API key not configured'}, status=500)
        if not lender_api_key:
            return JsonResponse({'detail': 'Lender API key not available for this profile'}, status=400)

        endpoint = f"{base_url.rstrip('/')}/csv-uploads/status/"
        headers = {
            'accept': 'application/json',
            'X-API-Key': lender_api_key,
            'X-Master-API-Key': master_key,
        }

        resp = requests.get(endpoint, headers=headers, timeout=60)
        if resp.status_code >= 200 and resp.status_code < 300:
            try:
                data = resp.json()
            except ValueError:
                data = []
            return JsonResponse(data, safe=False)

        try:
            err = resp.json()
        except ValueError:
            err = {'detail': resp.text}
        return JsonResponse({'detail': err.get('detail') or err}, status=resp.status_code)

    except requests.RequestException as e:
        return JsonResponse({'detail': f'Network error: {str(e)}'}, status=502)
    except Exception as e:
        return JsonResponse({'detail': f'Server error: {str(e)}'}, status=500)
