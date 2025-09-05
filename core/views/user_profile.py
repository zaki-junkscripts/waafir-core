from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from PIL import Image
import os
import io
import logging
import uuid

logger = logging.getLogger(__name__)

@login_required(login_url='login')
def user_profile_view(request):
    """View personal user profile information"""
    user = request.user
    
    context = {
        'user': user,
    }
    
    return render(request, 'user_profile/profile.html', context)


@login_required(login_url='login')
def update_user_profile(request):
    """Update personal user profile information"""
    user = request.user
    
    if request.method == 'POST':
        # Extract form data
        first_name = request.POST.get('first_name')
        last_name = request.POST.get('last_name')
        email = request.POST.get('email')
        phone_number = request.POST.get('phone_number')
        bio = request.POST.get('bio')
        
        # Handle profile picture upload
        profile_picture = request.FILES.get('profile_picture')
        
        # Basic validation
        if not all([first_name, last_name, email]):
            messages.error(request, 'Name and email are required fields.')
        else:
            try:
                # Update user profile information
                user.first_name = first_name
                user.last_name = last_name
                # Email is used as username, so we don't update it directly
                # user.email = email
                user.phone_number = phone_number or ''
                user.bio = bio or ''
                
                # Process profile picture if provided
                if profile_picture:
                    try:
                        # Open the uploaded image
                        img = Image.open(profile_picture)
                        
                        # Resize to a reasonable size for profile pictures
                        img.thumbnail((300, 300))
                        
                        # Save to memory buffer
                        buffer = io.BytesIO()
                        img.save(buffer, format='PNG')
                        buffer.seek(0)
                        
                        # Generate a unique filename
                        filename = f"profile_{user.id}_{uuid.uuid4().hex}.png"
                        
                        # Delete old profile picture if it exists
                        if user.profile_picture:
                            try:
                                default_storage.delete(user.profile_picture.name)
                            except Exception as e:
                                logger.warning(f"Failed to delete old profile picture: {e}")
                        
                        # Save the new profile picture
                        user.profile_picture.save(
                            filename,
                            ContentFile(buffer.read()),
                            save=False
                        )
                    except Exception as e:
                        logger.error(f"Error processing profile picture: {e}")
                        messages.error(request, f"Error processing profile picture: {e}")
                
                # Save the user object
                user.save()
                
                messages.success(request, 'Profile updated successfully!')
                return redirect('user_profile_view')
                
            except Exception as e:
                logger.error(f"Error updating user profile: {str(e)}")
                messages.error(request, f'An error occurred: {str(e)}')
    
    context = {
        'user': user,
    }
    
    return render(request, 'user_profile/update_profile.html', context)


@login_required(login_url='login')
def delete_profile_picture(request):
    """Delete the user's profile picture"""
    if request.method != 'POST':
        return redirect('user_profile_view')
    
    user = request.user
    
    # Delete profile picture if it exists
    if user.profile_picture:
        try:
            default_storage.delete(user.profile_picture.name)
            user.profile_picture = None
            user.save()
            messages.success(request, 'Profile picture removed successfully.')
        except Exception as e:
            logger.error(f"Error deleting profile picture: {str(e)}")
            messages.error(request, f'Error deleting profile picture: {str(e)}')
    
    return redirect('user_profile_view') 