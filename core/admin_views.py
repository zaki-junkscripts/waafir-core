from django.db.models import Sum
from django.shortcuts import render
from core.models.dataroom import Dataroom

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