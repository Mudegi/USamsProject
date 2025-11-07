"""
Middleware to capture current user and request for audit logging
"""
from threading import local


_thread_locals = local()


class AuditLoggingMiddleware:
    """
    Middleware to store current user and request in thread-local storage
    for use in signal handlers
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Store request and user in thread-local storage
        _thread_locals.request = request
        _thread_locals.user = getattr(request, 'user', None) if hasattr(request, 'user') else None
        
        response = self.get_response(request)
        
        # Clean up
        if hasattr(_thread_locals, 'request'):
            delattr(_thread_locals, 'request')
        if hasattr(_thread_locals, 'user'):
            delattr(_thread_locals, 'user')
        
        return response


# Make thread_locals available to signals
def get_thread_locals():
    """Get thread-local storage"""
    return _thread_locals

