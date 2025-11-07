"""
Views for audit log management
"""
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.contrib import messages
from django.http import JsonResponse
from django.utils import timezone
from datetime import datetime, timedelta
from ..models import AuditLog, Company
from ..views.views import get_user_company


@login_required
def audit_log_list_view(request):
    """Display paginated list of audit logs"""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot view audit logs: User not assigned to a company.")
        return redirect('home-dashboard')
    
    # Get filter parameters
    action_filter = request.GET.get('action', '')
    model_filter = request.GET.get('model', '')
    user_filter = request.GET.get('user', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    search = request.GET.get('search', '')
    
    # Start with company's audit logs
    audit_logs = AuditLog.objects.filter(company=user_company)
    
    # Apply filters
    if action_filter:
        audit_logs = audit_logs.filter(action=action_filter)
    
    if model_filter:
        audit_logs = audit_logs.filter(model_name=model_filter)
    
    if user_filter:
        audit_logs = audit_logs.filter(
            Q(username__icontains=user_filter) | Q(user__username__icontains=user_filter)
        )
    
    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, '%Y-%m-%d')
            audit_logs = audit_logs.filter(timestamp__gte=date_from_obj)
        except ValueError:
            pass
    
    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, '%Y-%m-%d') + timedelta(days=1)
            audit_logs = audit_logs.filter(timestamp__lt=date_to_obj)
        except ValueError:
            pass
    
    if search:
        audit_logs = audit_logs.filter(
            Q(object_repr__icontains=search) |
            Q(model_name__icontains=search) |
            Q(username__icontains=search) |
            Q(additional_info__icontains=search)
        )
    
    # Order by most recent first
    audit_logs = audit_logs.order_by('-timestamp')
    
    # Pagination
    paginator = Paginator(audit_logs, 50)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    # Get unique models and actions for filter dropdowns
    unique_models = AuditLog.objects.filter(company=user_company).values_list('model_name', flat=True).distinct().order_by('model_name')
    unique_actions = AuditLog.ACTION_CHOICES
    
    context = {
        'audit_logs': page_obj,
        'action_filter': action_filter,
        'model_filter': model_filter,
        'user_filter': user_filter,
        'date_from': date_from,
        'date_to': date_to,
        'search': search,
        'unique_models': unique_models,
        'action_choices': unique_actions,
    }
    
    return render(request, 'rentals/audit_log_list.html', context)


@login_required
def audit_log_detail_view(request, audit_log_id):
    """Display detailed information about a specific audit log entry"""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot view audit log: User not assigned to a company.")
        return redirect('home-dashboard')
    
    audit_log = get_object_or_404(AuditLog, id=audit_log_id, company=user_company)
    
    context = {
        'audit_log': audit_log,
    }
    
    return render(request, 'rentals/audit_log_detail.html', context)


@login_required
def audit_log_for_object_view(request, model_name, object_id):
    """Display audit logs for a specific object"""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot view audit logs: User not assigned to a company.")
        return redirect('home-dashboard')
    
    # Get audit logs for this specific object
    audit_logs = AuditLog.objects.filter(
        company=user_company,
        model_name=model_name,
        object_id=object_id
    ).order_by('-timestamp')
    
    # Pagination
    paginator = Paginator(audit_logs, 20)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    context = {
        'audit_logs': page_obj,
        'model_name': model_name,
        'object_id': object_id,
    }
    
    return render(request, 'rentals/audit_log_for_object.html', context)

