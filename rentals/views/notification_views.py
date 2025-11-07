"""
Views for notification management
"""
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.core.paginator import Paginator
from django.db.models import Q
from django.contrib import messages
from django.utils import timezone
from ..models import Notification, NotificationPreference
from ..views.views import get_user_company


@login_required
def notification_list_view(request):
    """Display all notifications for the current user"""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot view notifications: User not assigned to a company.")
        return redirect('home-dashboard')
    
    # Get filter parameters
    filter_type = request.GET.get('type', 'all')  # 'all', 'unread', 'read'
    notification_type = request.GET.get('notification_type', '')
    
    # Get user's notifications
    notifications = Notification.objects.filter(user=request.user, company=user_company)
    
    # Apply filters
    if filter_type == 'unread':
        notifications = notifications.filter(is_read=False)
    elif filter_type == 'read':
        notifications = notifications.filter(is_read=True)
    
    if notification_type:
        notifications = notifications.filter(notification_type=notification_type)
    
    # Order by most recent first
    notifications = notifications.order_by('-created_at')
    
    # Pagination
    paginator = Paginator(notifications, 20)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    # Get unread count
    unread_count = Notification.objects.filter(user=request.user, company=user_company, is_read=False).count()
    
    context = {
        'notifications': page_obj,
        'filter_type': filter_type,
        'notification_type': notification_type,
        'unread_count': unread_count,
        'notification_types': Notification.NOTIFICATION_TYPES,
    }
    
    return render(request, 'rentals/notification_list.html', context)


@login_required
def notification_detail_view(request, notification_id):
    """View and mark notification as read"""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot view notification: User not assigned to a company.")
        return redirect('home-dashboard')
    
    notification = get_object_or_404(Notification, id=notification_id, user=request.user, company=user_company)
    
    # Mark as read if not already read
    if not notification.is_read:
        notification.mark_as_read()
    
    # Redirect to action URL if available
    if notification.action_url:
        return redirect(notification.action_url)
    
    context = {
        'notification': notification,
    }
    
    return render(request, 'rentals/notification_detail.html', context)


@login_required
def mark_notification_read_view(request, notification_id):
    """Mark a notification as read (AJAX)"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request method'}, status=400)
    
    user_company = get_user_company(request)
    if not user_company:
        return JsonResponse({'error': 'User not assigned to a company'}, status=403)
    
    notification = get_object_or_404(Notification, id=notification_id, user=request.user, company=user_company)
    
    if not notification.is_read:
        notification.mark_as_read()
    
    return JsonResponse({'success': True, 'is_read': notification.is_read})


@login_required
def mark_all_read_view(request):
    """Mark all notifications as read"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request method'}, status=400)
    
    user_company = get_user_company(request)
    if not user_company:
        return JsonResponse({'error': 'User not assigned to a company'}, status=403)
    
    updated = Notification.objects.filter(
        user=request.user,
        company=user_company,
        is_read=False
    ).update(is_read=True, read_at=timezone.now())
    
    return JsonResponse({'success': True, 'updated_count': updated})


@login_required
def notification_count_view(request):
    """Get unread notification count (AJAX)"""
    user_company = get_user_company(request)
    if not user_company:
        return JsonResponse({'count': 0})
    
    count = Notification.objects.filter(user=request.user, company=user_company, is_read=False).count()
    return JsonResponse({'count': count})


@login_required
def notification_preferences_view(request):
    """View and edit notification preferences"""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot view preferences: User not assigned to a company.")
        return redirect('home-dashboard')
    
    preferences, created = NotificationPreference.objects.get_or_create(
        user=request.user,
        company=user_company
    )
    
    if request.method == 'POST':
        # Update preferences
        preferences.email_booking_created = request.POST.get('email_booking_created', 'off') == 'on'
        preferences.email_booking_reminder = request.POST.get('email_booking_reminder', 'off') == 'on'
        preferences.email_payment_received = request.POST.get('email_payment_received', 'off') == 'on'
        preferences.email_payment_reminder = request.POST.get('email_payment_reminder', 'off') == 'on'
        preferences.email_low_stock = request.POST.get('email_low_stock', 'off') == 'on'
        preferences.email_overdue_rental = request.POST.get('email_overdue_rental', 'off') == 'on'
        preferences.email_overdue_payment = request.POST.get('email_overdue_payment', 'off') == 'on'
        preferences.email_function_reminder = request.POST.get('email_function_reminder', 'off') == 'on'
        preferences.email_system_alerts = request.POST.get('email_system_alerts', 'off') == 'on'
        preferences.in_app_enabled = request.POST.get('in_app_enabled', 'off') == 'on'
        preferences.daily_digest = request.POST.get('daily_digest', 'off') == 'on'
        preferences.weekly_digest = request.POST.get('weekly_digest', 'off') == 'on'
        preferences.save()
        
        messages.success(request, 'Notification preferences updated successfully.')
        return redirect('notification-preferences')
    
    context = {
        'preferences': preferences,
    }
    
    return render(request, 'rentals/notification_preferences.html', context)


@login_required
def recent_notifications_view(request):
    """Get recent notifications for dropdown (AJAX)"""
    user_company = get_user_company(request)
    if not user_company:
        return JsonResponse({'notifications': []})
    
    # Get 10 most recent unread notifications
    notifications = Notification.objects.filter(
        user=request.user,
        company=user_company,
        is_read=False
    ).order_by('-created_at')[:10]
    
    notifications_data = []
    for notification in notifications:
        notifications_data.append({
            'id': notification.id,
            'title': notification.title,
            'message': notification.message[:100] + '...' if len(notification.message) > 100 else notification.message,
            'type': notification.notification_type,
            'priority': notification.priority,
            'created_at': notification.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'action_url': notification.action_url,
        })
    
    return JsonResponse({'notifications': notifications_data})

