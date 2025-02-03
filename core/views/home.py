from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required

@login_required(login_url='login')
def dashboard_view(request):
    """
    Main dashboard view that users see after login and completing onboarding
    """
    context = {
        'user': request.user,
    }
    return render(request, 'home.html', context)

