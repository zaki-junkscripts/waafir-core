from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.admin.utils import unquote
from django.contrib import messages
from core.models import Dataroom
from django.http import HttpResponseRedirect
from django.urls import reverse

@staff_member_required
def dataroom_file_size_limit_view(request, object_id):
    """Custom admin view for managing dataroom file size limits"""
    dataroom = get_object_or_404(Dataroom, id=unquote(object_id))
    
    # Calculate file size limit percentage of storage limit
    file_size_percentage = (dataroom.max_file_size / dataroom.storage_limit) * 100 if dataroom.storage_limit > 0 else 0
    
    # Handle form submission
    if request.method == 'POST':
        # Process file size limit update
        try:
            file_size_value = float(request.POST.get('max_file_size_value', 0))
            file_size_unit = request.POST.get('max_file_size_unit', 'MB')
            
            # Convert to bytes based on the selected unit
            if file_size_unit == 'MB':
                file_size_bytes = int(file_size_value * (1024**2))
            else:  # KB
                file_size_bytes = int(file_size_value * 1024)
            
            # Ensure file size limit doesn't exceed storage limit
            if file_size_bytes > dataroom.storage_limit:
                messages.error(
                    request, 
                    f"Maximum file size cannot exceed the storage limit of {dataroom.storage_limit_formatted}."
                )
                return redirect(request.path)
            
            # Update the dataroom with the new file size limit
            dataroom.max_file_size = file_size_bytes
            dataroom.save()
            
            messages.success(request, f"File size limit updated to {file_size_value} {file_size_unit}")
            
            # Redirect to the dataroom change page
            admin_change_url = reverse('admin:core_dataroom_change', args=[dataroom.id])
            return HttpResponseRedirect(admin_change_url)
            
        except (ValueError, TypeError) as e:
            messages.error(request, f"Invalid value: {str(e)}")
            return redirect(request.path)
    
    # Prepare context for the template
    context = {
        'dataroom': dataroom,
        'file_size_percentage': file_size_percentage,
        'max_file_size_mb': dataroom.max_file_size / (1024 * 1024),
        'storage_limit_formatted': dataroom.storage_limit_formatted,
        'title': f'Set File Size Limit for {dataroom.name}',
        'has_warning': file_size_percentage > 80,
        'opts': Dataroom._meta,
        'app_label': Dataroom._meta.app_label,
    }
    
    return render(request, 'admin/core/dataroom/file_size_limit.html', context) 