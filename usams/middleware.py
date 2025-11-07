"""
Rate limiting middleware for Django.
Prevents abuse and brute force attacks.
"""
import time
from django.core.cache import cache
from django.http import HttpResponseTooManyRequests
from django.conf import settings


class RateLimitMiddleware:
    """
    Rate limiting middleware that limits requests per IP address.
    
    Configure in settings.py:
    RATE_LIMIT_ENABLED = True
    RATE_LIMIT_REQUESTS = 100  # requests per window
    RATE_LIMIT_WINDOW = 60     # seconds
    """
    
    def __init__(self, get_response):
        self.get_response = get_response
        self.rate_limit_enabled = getattr(settings, 'RATE_LIMIT_ENABLED', False)
        self.rate_limit_requests = getattr(settings, 'RATE_LIMIT_REQUESTS', 100)
        self.rate_limit_window = getattr(settings, 'RATE_LIMIT_WINDOW', 60)
    
    def __call__(self, request):
        if self.rate_limit_enabled:
            if not self._check_rate_limit(request):
                return HttpResponseTooManyRequests(
                    "Too many requests. Please try again later.",
                    content_type='text/plain'
                )
        
        response = self.get_response(request)
        return response
    
    def _check_rate_limit(self, request):
        """Check if request is within rate limit"""
        # Get client IP
        ip_address = self._get_client_ip(request)
        
        # Skip rate limiting for admin users (optional)
        if hasattr(request, 'user') and request.user.is_staff:
            return True
        
        # Skip rate limiting for certain paths
        excluded_paths = getattr(settings, 'RATE_LIMIT_EXCLUDED_PATHS', [
            '/static/',
            '/media/',
            '/admin/',
        ])
        
        for path in excluded_paths:
            if request.path.startswith(path):
                return True
        
        # Check rate limit
        cache_key = f'rate_limit:{ip_address}'
        current_requests = cache.get(cache_key, 0)
        
        if current_requests >= self.rate_limit_requests:
            return False
        
        # Increment counter
        cache.set(cache_key, current_requests + 1, self.rate_limit_window)
        return True
    
    def _get_client_ip(self, request):
        """Get client IP address from request"""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip

