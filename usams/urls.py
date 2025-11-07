# usams/urls.py
from django.contrib import admin
from django.urls import path, include 
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.conf import settings
from django.conf.urls.static import static
# Import SignUpView from rentals app
from rentals.views import SignUpView 

@csrf_exempt
@require_POST
def extend_session_view(request):
    """
    Extend user session by resetting session expiry.
    This is called by JavaScript to keep the session alive.
    """
    if request.user.is_authenticated:
        # Touch the session to reset expiry
        request.session.modified = True
        return JsonResponse({'status': 'success', 'message': 'Session extended'})
    return JsonResponse({'status': 'error', 'message': 'Not authenticated'}, status=401)

urlpatterns = [
    path('admin/', admin.site.urls),
    
    # Session extension endpoint for automatic logout feature
    path('extend-session/', extend_session_view, name='extend-session'),

    # --- Authentication URLs ---
    # This line includes built-in views for login, logout, password reset, etc. 
    # It expects templates to be in a 'registration' folder.
    path('accounts/', include('django.contrib.auth.urls')), 
    # This line adds your custom signup page view
    path('accounts/signup/', SignUpView.as_view(), name='signup'), 

    # --- Include your app's main URLs ---
    # This handles all other pages (home, rentals, inventory, etc.)
    path('', include('rentals.urls')), 
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)