from django.conf import settings

def get_invitation_url(token):
    """Generate a consistent invitation URL for the given token"""
    return f"{settings.FRONTEND_URL}/register/?token={token}" 