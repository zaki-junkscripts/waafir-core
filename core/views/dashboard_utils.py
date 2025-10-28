from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.db.models import Q, Count
from django.http import JsonResponse
from django.utils import timezone
from datetime import datetime, timedelta
from ..models import UserBusinessProfile, CustomUser



@login_required(login_url='login')
def get_filtered_users(request):
    """
    AJAX endpoint to get filtered users without page reload
    """
    # Get the active business profile from session or use first available
    active_profile_id = request.session.get('active_business_profile_id')
    active_business_profile = None
    
    if active_profile_id:
        try:
            active_business_profile = UserBusinessProfile.objects.select_related(
                'business_profile'
            ).get(id=active_profile_id, user=request.user)
        except UserBusinessProfile.DoesNotExist:
            # Clear invalid session data
            if 'active_business_profile_id' in request.session:
                del request.session['active_business_profile_id']
    
    # Fallback to first profile if no active profile is set
    if not active_business_profile:
        user_business_profiles = UserBusinessProfile.objects.filter(
            user=request.user
        ).select_related('business_profile').order_by('business_profile__company_name')
        
        if user_business_profiles.exists():
            active_business_profile = user_business_profiles.first()
    
    if not active_business_profile:
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    # Get filter parameters
    search_query = request.GET.get('search', '')
    status_filter = request.GET.get('status', 'all')
    page = int(request.GET.get('page', 1))
    
    # Get all users for this business profile EXCEPT the logged-in user
    user_business_profiles = UserBusinessProfile.objects.filter(
        business_profile=active_business_profile.business_profile
    ).exclude(
        user=request.user  # Exclude the logged-in user
    ).select_related('user')
    
    # Apply search filter
    if search_query:
        user_business_profiles = user_business_profiles.filter(
            Q(user__first_name__icontains=search_query) |
            Q(user__last_name__icontains=search_query) |
            Q(user__email__icontains=search_query)
        )
    
    # Apply status filter
    if status_filter == 'active':
        user_business_profiles = user_business_profiles.filter(user__is_active=True)
    elif status_filter == 'inactive':
        user_business_profiles = user_business_profiles.filter(user__is_active=False)
    # 'all' means no additional filtering
    
    # Order by name
    user_business_profiles = user_business_profiles.order_by('user__first_name', 'user__last_name')
    
    # Get total count
    total_users = user_business_profiles.count()
    
    # Pagination - show 10 users per page
    paginator = Paginator(user_business_profiles, 10)
    
    try:
        users_page = paginator.page(page)
    except PageNotAnInteger:
        users_page = paginator.page(1)
    except EmptyPage:
        users_page = paginator.page(paginator.num_pages)
    
    # Prepare user data for JSON response
    users_data = []
    for user_profile in users_page:
        users_data.append({
            'id': user_profile.user.id,
            'name': user_profile.user.get_full_name(),
            'email': user_profile.user.email,
            'role': user_profile.get_role_display(),
            'role_class': user_profile.role.lower(),
            'status': 'Active' if user_profile.user.is_active else 'Inactive',
            'status_class': 'active' if user_profile.user.is_active else 'inactive',
            'nda_status': 'Signed' if user_profile.user.nda_signed else 'Not Signed',
            'nda_class': 'signed' if user_profile.user.nda_signed else 'not-signed',
        })
    
    # Prepare pagination data
    pagination_data = {
        'has_previous': users_page.has_previous(),
        'has_next': users_page.has_next(),
        'previous_page_number': users_page.previous_page_number() if users_page.has_previous() else None,
        'next_page_number': users_page.next_page_number() if users_page.has_next() else None,
        'current_page': users_page.number,
        'total_pages': paginator.num_pages,
        'start_index': users_page.start_index(),
        'end_index': users_page.end_index(),
        'total_users': total_users,
    }
    
    return JsonResponse({
        'users': users_data,
        'pagination': pagination_data,
        'search_query': search_query,
        'status_filter': status_filter,
    })


def get_storage_data(active_business_profile):
    """
    Generate storage data for the active business profile
    """
    if not active_business_profile:
        return {
            'total_storage': '0 MB',
            'storage_chart_data': {'labels': [], 'data': []},
            'current_date': timezone.now().strftime('%b %d, %Y')
        }
    
    from ..models.dataroom import Dataroom
    from ..models.document import Document
    from django.db.models import Sum
    from datetime import datetime, timedelta
    
    # Get all datarooms for this business profile
    datarooms = Dataroom.objects.filter(business_profile=active_business_profile.business_profile)
    
    # Calculate total storage used across all datarooms
    total_storage_bytes = 0
    for dataroom in datarooms:
        total_storage_bytes += dataroom.used_storage
    
    # Format storage size
    if total_storage_bytes < 1024 * 1024:  # Less than 1 MB
        total_storage = f"{total_storage_bytes / 1024:.1f} KB"
    elif total_storage_bytes < 1024 * 1024 * 1024:  # Less than 1 GB
        total_storage = f"{total_storage_bytes / (1024 * 1024):.1f} MB"
    else:  # 1 GB or more
        total_storage = f"{total_storage_bytes / (1024 * 1024 * 1024):.2f} GB"
    
    # Generate storage chart data for the last 6 months
    end_date = timezone.now()
    start_date = end_date - timedelta(days=180)  # 6 months
    
    # Generate month labels
    month_labels = []
    current_date = start_date.replace(day=1)
    while current_date <= end_date:
        month_labels.append(current_date.strftime('%b'))
        if current_date.month == 12:
            current_date = current_date.replace(year=current_date.year + 1, month=1, day=1)
        else:
            current_date = current_date.replace(month=current_date.month + 1, day=1)
    
    # Calculate storage growth by month
    storage_data = []
    current_date = start_date.replace(day=1)
    
    while current_date <= end_date:
        # Calculate month end
        if current_date.month == 12:
            next_month = current_date.replace(year=current_date.year + 1, month=1, day=1)
        else:
            next_month = current_date.replace(month=current_date.month + 1, day=1)
        month_end = next_month - timedelta(days=1)
        
        if month_end > end_date:
            month_end = end_date
        
        # Get total storage used by end of this month
        month_storage = 0
        for dataroom in datarooms:
            # Get documents created up to this month end
            documents = Document.objects.filter(
                dataroom=dataroom,
                archived=False,
                is_folder=False,
                created_at__lte=month_end
            ).aggregate(total=Sum('size'))['total'] or 0
            month_storage += documents
        
        # Convert to GB for chart display
        storage_gb = month_storage / (1024 * 1024 * 1024)
        storage_data.append(round(storage_gb, 2))
        
        current_date = next_month
    
    return {
        'total_storage': total_storage,
        'storage_chart_data': {
            'labels': month_labels,
            'data': storage_data
        },
        'current_date': timezone.now().strftime('%b %d, %Y')
    }


def get_chart_data(active_business_profile):
    """
    Generate chart data for Users and NDAs for the last 4 months
    """
    if not active_business_profile:
        return {
            'users_data': {'labels': [], 'data': [], 'total': 0},
            'ndas_data': {'labels': [], 'data': [], 'total': 0},
            'current_date': timezone.now().strftime('%b %d, %Y')
        }
    
    # Calculate date range for last 4 months
    end_date = timezone.now()
    start_date = end_date - timedelta(days=120)  # Approximately 4 months
    
    # Get all users for this business profile
    business_profile_users = UserBusinessProfile.objects.filter(
        business_profile=active_business_profile.business_profile
    ).select_related('user')
    
    user_ids = [ubp.user.id for ubp in business_profile_users]
    
    # Generate month labels for the last 4 months
    month_labels = []
    current_date = start_date.replace(day=1)  # Start from first day of month
    while current_date <= end_date:
        month_labels.append(current_date.strftime('%b'))
        # Move to next month
        if current_date.month == 12:
            current_date = current_date.replace(year=current_date.year + 1, month=1, day=1)
        else:
            current_date = current_date.replace(month=current_date.month + 1, day=1)
    
    # Get user registration data by month
    users_data = []
    ndas_data = []
    
    # Calculate month boundaries more accurately
    month_boundaries = []
    current_date = start_date.replace(day=1)
    while current_date <= end_date:
        # Calculate month start
        month_start = current_date
        
        # Calculate month end
        if current_date.month == 12:
            next_month = current_date.replace(year=current_date.year + 1, month=1, day=1)
        else:
            next_month = current_date.replace(month=current_date.month + 1, day=1)
        month_end = next_month - timedelta(days=1)
        
        # Don't go beyond end_date
        if month_end > end_date:
            month_end = end_date
            
        month_boundaries.append((month_start, month_end))
        
        # Move to next month
        current_date = next_month
    
    for i, (month_start, month_end) in enumerate(month_boundaries):
        
        # Count users registered in this month
        users_count = CustomUser.objects.filter(
            id__in=user_ids,
            date_joined__gte=month_start,
            date_joined__lte=month_end
        ).count()
        
        # Count NDAs signed in this month
        ndas_count = CustomUser.objects.filter(
            id__in=user_ids,
            nda_signed=True,
            nda_signed_date__gte=month_start,
            nda_signed_date__lte=month_end
        ).count()
        
        users_data.append(users_count)
        ndas_data.append(ndas_count)
    
    # Get total counts
    total_users = len(user_ids)
    total_ndas = CustomUser.objects.filter(
        id__in=user_ids,
        nda_signed=True
    ).count()
    
    return {
        'users_data': {
            'labels': month_labels,
            'data': users_data,
            'total': total_users
        },
        'ndas_data': {
            'labels': month_labels,
            'data': ndas_data,
            'total': total_ndas
        },
        'current_date': timezone.now().strftime('%b %d, %Y')
    }


