from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.models import User, Group
from django.contrib import messages
from django.db.models import Q, Count, Sum, F
from django.core.paginator import Paginator
from django.utils import timezone
from django.db.models.functions import TruncDay, TruncMonth
from django.http import JsonResponse
from ..models import UserProfile, Company, SubscriptionPlan, Subscription, Invoice

def is_admin(user):
    """Check if user is a superuser"""
    return user.is_authenticated and user.is_superuser

@user_passes_test(is_admin)
def admin_dashboard_view(request):
    """Admin dashboard showing system overview"""
    # Get current date for calculations
    today = timezone.now()
    thirty_days_ago = today - timezone.timedelta(days=30)
    
    # User statistics
    total_users = User.objects.count()
    active_users = User.objects.filter(is_active=True).count()
    new_users_30d = User.objects.filter(date_joined__gte=thirty_days_ago).count()
    unverified_users = UserProfile.objects.filter(email_verified=False).count()
    
    # Company statistics
    total_companies = Company.objects.count()
    active_companies = Company.objects.filter(is_active=True).count()
    companies_on_trial = Company.objects.filter(
        trial_ends_at__gt=today
    ).count()
    
    # Subscription statistics
    total_subscriptions = Subscription.objects.count()
    active_subscriptions = Subscription.objects.filter(
        status='active'
    ).count()
    
    # Get subscription distribution
    subscription_distribution = SubscriptionPlan.objects.annotate(
        subscriber_count=Count('subscription')
    ).values('name', 'subscriber_count')
    
    # Get daily signups for the last 30 days
    daily_signups = User.objects.filter(
        date_joined__gte=thirty_days_ago
    ).annotate(
        date=TruncDay('date_joined')
    ).values('date').annotate(
        count=Count('id')
    ).order_by('date')
    
    # Get monthly revenue for the last 12 months
    monthly_revenue = Invoice.objects.filter(
        created_at__gte=today - timezone.timedelta(days=365)
    ).annotate(
        month=TruncMonth('created_at')
    ).values('month').annotate(
        total=Count('amount')
    ).order_by('month')
    
    context = {
        'stats': {
            'users': {
                'total': total_users,
                'active': active_users,
                'new_30d': new_users_30d,
                'unverified': unverified_users,
            },
            'companies': {
                'total': total_companies,
                'active': active_companies,
                'on_trial': companies_on_trial,
            },
            'subscriptions': {
                'total': total_subscriptions,
                'active': active_subscriptions,
            }
        },
        'subscription_distribution': subscription_distribution,
        'daily_signups': daily_signups,
        'monthly_revenue': monthly_revenue,
    }
    
    return render(request, 'rentals/admin/dashboard.html', context)

@user_passes_test(is_admin)
def subscription_list_view(request):
    """View for listing and managing subscriptions"""
    # Get search parameters
    search_query = request.GET.get('search', '')
    status_filter = request.GET.get('status', '')
    plan_filter = request.GET.get('plan', '')
    
    # Base query
    subscriptions = Subscription.objects.select_related(
        'company', 'plan'
    ).prefetch_related('invoice_set')
    
    # Apply filters
    if search_query:
        subscriptions = subscriptions.filter(
            Q(company__name__icontains=search_query) |
            Q(company__email__icontains=search_query)
        )
    
    if status_filter:
        subscriptions = subscriptions.filter(status=status_filter)
    
    if plan_filter:
        subscriptions = subscriptions.filter(plan_id=plan_filter)
    
    # Pagination
    paginator = Paginator(subscriptions.order_by('-created_at'), 10)
    page_number = request.GET.get('page')
    subscriptions_page = paginator.get_page(page_number)
    
    # Get subscription plans for filter
    plans = SubscriptionPlan.objects.all()
    
    # Get statistics
    total_active = subscriptions.filter(status='active').count()
    total_cancelled = subscriptions.filter(status='cancelled').count()
    total_past_due = subscriptions.filter(status='past_due').count()
    
    # Get revenue statistics
    today = timezone.now()
    thirty_days_ago = today - timezone.timedelta(days=30)
    
    monthly_revenue = Invoice.objects.filter(
        created_at__gte=thirty_days_ago,
        status='paid'
    ).aggregate(total=Sum('amount'))['total'] or 0
    
    context = {
        'subscriptions': subscriptions_page,
        'plans': plans,
        'search_query': search_query,
        'status_filter': status_filter,
        'plan_filter': plan_filter,
        'stats': {
            'active': total_active,
            'cancelled': total_cancelled,
            'past_due': total_past_due,
            'monthly_revenue': monthly_revenue
        }
    }
    return render(request, 'rentals/admin/subscriptions/subscription_list.html', context)

@user_passes_test(is_admin)
def subscription_detail_view(request, subscription_id):
    """View for showing subscription details"""
    subscription = get_object_or_404(
        Subscription.objects.select_related('company', 'plan'),
        id=subscription_id
    )
    
    # Get invoices
    invoices = subscription.invoice_set.all().order_by('-created_at')
    
    # Get usage statistics
    usage_stats = subscription.company.get_usage_stats()
    
    context = {
        'subscription': subscription,
        'invoices': invoices,
        'usage_stats': usage_stats
    }
    return render(request, 'rentals/admin/subscriptions/subscription_detail.html', context)

@user_passes_test(is_admin)
def revenue_report_view(request):
    """View for revenue reporting"""
    # Get date range from request or default to last 12 months
    end_date = timezone.now()
    start_date = request.GET.get(
        'start_date',
        (end_date - timezone.timedelta(days=365)).strftime('%Y-%m-%d')
    )
    end_date = request.GET.get('end_date', end_date.strftime('%Y-%m-%d'))
    
    # Get revenue data
    revenue_data = Invoice.objects.filter(
        created_at__date__range=[start_date, end_date],
        status='paid'
    ).annotate(
        month=TruncMonth('created_at')
    ).values('month').annotate(
        total=Sum('amount'),
        count=Count('id')
    ).order_by('month')
    
    # Get plan distribution
    plan_distribution = Subscription.objects.filter(
        status='active'
    ).values(
        'plan__name'
    ).annotate(
        count=Count('id'),
        revenue=Sum('plan__price')
    ).order_by('-count')
    
    # Calculate key metrics
    total_revenue = sum(data['total'] for data in revenue_data)
    total_invoices = sum(data['count'] for data in revenue_data)
    avg_revenue_per_invoice = total_revenue / total_invoices if total_invoices > 0 else 0
    
    context = {
        'start_date': start_date,
        'end_date': end_date,
        'revenue_data': revenue_data,
        'plan_distribution': plan_distribution,
        'metrics': {
            'total_revenue': total_revenue,
            'total_invoices': total_invoices,
            'avg_revenue': avg_revenue_per_invoice
        }
    }
    return render(request, 'rentals/admin/subscriptions/revenue_report.html', context)

@user_passes_test(is_admin)
def manage_plans_view(request):
    """View for managing subscription plans"""
    if request.method == 'POST':
        action = request.POST.get('action')
        plan_id = request.POST.get('plan_id')
        
        if action == 'create':
            name = request.POST.get('name')
            price = request.POST.get('price')
            features = request.POST.get('features', '').split('\n')
            max_users = request.POST.get('max_users')
            max_items = request.POST.get('max_items')
            
            plan = SubscriptionPlan.objects.create(
                name=name,
                price=price,
                features=features,
                max_users=max_users,
                max_items=max_items
            )
            messages.success(request, f'Plan "{plan.name}" created successfully.')
            
        elif action == 'update':
            plan = get_object_or_404(SubscriptionPlan, id=plan_id)
            plan.name = request.POST.get('name', plan.name)
            plan.price = request.POST.get('price', plan.price)
            plan.features = request.POST.get('features', '').split('\n')
            plan.max_users = request.POST.get('max_users', plan.max_users)
            plan.max_items = request.POST.get('max_items', plan.max_items)
            plan.is_active = request.POST.get('is_active') == 'true'
            plan.save()
            messages.success(request, f'Plan "{plan.name}" updated successfully.')
            
        elif action == 'delete':
            plan = get_object_or_404(SubscriptionPlan, id=plan_id)
            if plan.subscription_set.exists():
                messages.error(
                    request,
                    f'Cannot delete plan "{plan.name}" as it has active subscriptions.'
                )
            else:
                plan.delete()
                messages.success(request, f'Plan "{plan.name}" deleted successfully.')
        
        return redirect('manage-plans')
    
    # Get all plans with their subscription counts
    plans = SubscriptionPlan.objects.annotate(
        subscriber_count=Count('subscription'),
        monthly_revenue=Sum('subscription__invoice__amount', filter=Q(
            subscription__invoice__created_at__gte=timezone.now() - timezone.timedelta(days=30),
            subscription__invoice__status='paid'
        ))
    )
    
    context = {
        'plans': plans
    }
    return render(request, 'rentals/admin/subscriptions/manage_plans.html', context)

def manage_users_view(request):
    """Admin view for managing users"""
    # Get search parameters
    search_query = request.GET.get('search', '')
    status_filter = request.GET.get('status', '')
    role_filter = request.GET.get('role', '')

    # Base query
    users = User.objects.select_related('profile').exclude(id=request.user.id)

    # Apply filters
    if search_query:
        users = users.filter(
            Q(username__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query)
        )

    if status_filter:
        if status_filter == 'active':
            users = users.filter(is_active=True)
        elif status_filter == 'inactive':
            users = users.filter(is_active=False)
        elif status_filter == 'unverified':
            users = users.filter(profile__email_verified=False)

    if role_filter:
        if role_filter == 'admin':
            users = users.filter(is_superuser=True)
        elif role_filter == 'staff':
            users = users.filter(is_staff=True, is_superuser=False)
        elif role_filter == 'user':
            users = users.filter(is_staff=False, is_superuser=False)

    # Pagination
    paginator = Paginator(users.order_by('-date_joined'), 10)
    page_number = request.GET.get('page')
    users_page = paginator.get_page(page_number)

    context = {
        'users': users_page,
        'search_query': search_query,
        'status_filter': status_filter,
        'role_filter': role_filter,
        'total_users': User.objects.count(),
        'active_users': User.objects.filter(is_active=True).count(),
        'admin_users': User.objects.filter(is_superuser=True).count(),
    }
    return render(request, 'rentals/admin/users/manage_users.html', context)

@user_passes_test(is_admin)
def edit_user_view(request, user_id):
    """Edit user details and permissions"""
    user_to_edit = get_object_or_404(User, id=user_id)
    
    if request.method == 'POST':
        # Update user details
        user_to_edit.first_name = request.POST.get('first_name', '')
        user_to_edit.last_name = request.POST.get('last_name', '')
        user_to_edit.email = request.POST.get('email', '')
        user_to_edit.is_active = request.POST.get('is_active') == 'true'
        
        # Update roles
        is_staff = request.POST.get('is_staff') == 'true'
        is_superuser = request.POST.get('is_superuser') == 'true'
        
        # Prevent removing the last superuser
        if user_to_edit.is_superuser and not is_superuser:
            superuser_count = User.objects.filter(is_superuser=True).count()
            if superuser_count <= 1:
                messages.error(request, "Cannot remove the last administrator.")
                return redirect('edit-user', user_id=user_id)
        
        user_to_edit.is_staff = is_staff
        user_to_edit.is_superuser = is_superuser
        user_to_edit.save()
        
        messages.success(request, f"User {user_to_edit.username} updated successfully.")
        return redirect('manage-users')
    
    context = {
        'user_to_edit': user_to_edit,
    }
    return render(request, 'rentals/admin/users/edit_user.html', context)

@user_passes_test(is_admin)
def deactivate_user_view(request, user_id):
    """Deactivate a user account"""
    if request.method != 'POST':
        return redirect('manage-users')
        
    user_to_deactivate = get_object_or_404(User, id=user_id)
    
    # Prevent deactivating yourself
    if user_to_deactivate == request.user:
        messages.error(request, "You cannot deactivate your own account.")
        return redirect('manage-users')
    
    # Prevent deactivating the last superuser
    if user_to_deactivate.is_superuser:
        superuser_count = User.objects.filter(is_superuser=True).count()
        if superuser_count <= 1:
            messages.error(request, "Cannot deactivate the last administrator.")
            return redirect('manage-users')
    
    user_to_deactivate.is_active = False
    user_to_deactivate.save()
    
    messages.success(request, f"User {user_to_deactivate.username} has been deactivated.")
    return redirect('manage-users')

@user_passes_test(is_admin)
def activate_user_view(request, user_id):
    """Activate a user account"""
    if request.method != 'POST':
        return redirect('manage-users')
        
    user_to_activate = get_object_or_404(User, id=user_id)
    user_to_activate.is_active = True
    user_to_activate.save()
    
    messages.success(request, f"User {user_to_activate.username} has been activated.")
    return redirect('manage-users')