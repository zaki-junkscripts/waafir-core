from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from PIL import Image
import os
import io
import logging
import uuid
import re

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
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email')
        phone_number = request.POST.get('phone_number', '').strip()
        bio = request.POST.get('bio', '').strip()
        
        # Handle profile picture upload
        profile_picture = request.FILES.get('profile_picture')
        
        # Dictionary to collect field-specific errors
        errors = {}
        
        # Validate required fields
        if not first_name:
            errors['first_name'] = 'First name is required.'
        
        if not last_name:
            errors['last_name'] = 'Last name is required.'
        
        # Validate phone number format if provided
        if phone_number:
            # Remove spaces and dashes for validation
            clean_phone = re.sub(r'[\s\-]', '', phone_number)
            # Check format: optional +, then 10-15 digits
            if not re.match(r'^[\+]?[0-9]{10,15}$', clean_phone):
                errors['phone_number'] = 'Phone number must be 10-15 digits, optionally starting with +'
        
        # If there are validation errors, return them
        if errors:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'errors': errors})
            for field, error in errors.items():
                messages.error(request, error)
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
                
                success_msg = 'Profile updated successfully!'
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'success': True, 'message': success_msg})
                
                messages.success(request, success_msg)
                return redirect('user_profile_view')
                
            except Exception as e:
                logger.error(f"Error updating user profile: {str(e)}")
                error_msg = f'An error occurred: {str(e)}'
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'success': False, 'error': error_msg})
                messages.error(request, error_msg)
    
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