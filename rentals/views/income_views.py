# rentals/views/income_views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Sum, Q, Count
from django.utils import timezone
from django.core.paginator import Paginator
from decimal import Decimal
from datetime import datetime, timedelta

from ..models import Income, Company, Customer, RentalOrder, Booking, DispatchLog, RentalInvoice
from ..services import (
    record_rental_order_income, record_booking_deposit_income,
    record_asset_dispatch_income, record_asset_dispatch_fee_income,
    record_invoice_payment_income, record_manual_income
)
from .views import get_user_company


@login_required
def income_dashboard_view(request):
    """Income dashboard with analytics and summary stats."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    # Date filters
    today = timezone.now().date()
    this_month_start = today.replace(day=1)
    last_month_start = (this_month_start - timedelta(days=1)).replace(day=1)
    last_month_end = this_month_start - timedelta(days=1)
    this_year_start = today.replace(month=1, day=1)
    
    # Get all income for this company
    all_income = Income.objects.filter(company=user_company)
    
    # Today's income
    today_income = all_income.filter(payment_date__date=today).aggregate(
        total=Sum('amount')
    )['total'] or Decimal('0.00')
    
    # This month's income
    this_month_income = all_income.filter(
        payment_date__date__gte=this_month_start
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    # Last month's income
    last_month_income = all_income.filter(
        payment_date__date__gte=last_month_start,
        payment_date__date__lte=last_month_end
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    # This year's income
    this_year_income = all_income.filter(
        payment_date__date__gte=this_year_start
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    # Total income (all time)
    total_income = all_income.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    # Income by source
    income_by_source_raw = all_income.values('income_source').annotate(
        total=Sum('amount'),
        count=Count('id')
    ).order_by('-total')
    
    # Format source names for display
    income_by_source = []
    for item in income_by_source_raw:
        source_name = dict(Income.INCOME_SOURCE_CHOICES).get(item['income_source'], item['income_source'])
        income_by_source.append({
            'income_source': source_name,
            'total': item['total'],
            'count': item['count']
        })
    
    # Income by payment method
    income_by_method_raw = all_income.values('payment_method').annotate(
        total=Sum('amount'),
        count=Count('id')
    ).order_by('-total')
    
    # Format method names for display
    income_by_method = []
    for item in income_by_method_raw:
        method_name = dict(Income.PAYMENT_METHOD_CHOICES).get(item['payment_method'], item['payment_method'])
        income_by_method.append({
            'payment_method': method_name,
            'total': item['total'],
            'count': item['count']
        })
    
    # Recent income (last 10 transactions)
    recent_income = all_income.order_by('-payment_date', '-created_at')[:10]
    
    # Monthly trend (last 6 months)
    monthly_trend = []
    monthly_amounts = []
    for i in range(6):
        month_start = (today.replace(day=1) - timedelta(days=30*i)).replace(day=1)
        if i == 0:
            month_end = today
        else:
            next_month = month_start + timedelta(days=32)
            month_end = (next_month.replace(day=1) - timedelta(days=1))
        
        month_income = all_income.filter(
            payment_date__date__gte=month_start,
            payment_date__date__lte=month_end
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        
        monthly_amounts.append(float(month_income))
        monthly_trend.append({
            'month': month_start.strftime('%B %Y'),
            'month_short': month_start.strftime('%b'),
            'amount': month_income,
        })
    
    # Calculate bar heights based on maximum value
    max_amount = max(monthly_amounts) if monthly_amounts else 1
    for i, trend_item in enumerate(monthly_trend):
        trend_item['bar_height'] = (float(trend_item['amount']) / max_amount * 100) if max_amount > 0 else 0
    
    monthly_trend.reverse()
    
    context = {
        'today_income': today_income,
        'this_month_income': this_month_income,
        'last_month_income': last_month_income,
        'this_year_income': this_year_income,
        'total_income': total_income,
        'income_by_source': income_by_source,
        'income_by_method': income_by_method,
        'recent_income': recent_income,
        'monthly_trend': monthly_trend,
    }
    
    return render(request, 'rentals/income_dashboard.html', context)


@login_required
def income_list_view(request):
    """List all income records with filtering and pagination."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    # Get filter parameters
    source_filter = request.GET.get('source', '')
    method_filter = request.GET.get('method', '')
    customer_filter = request.GET.get('customer', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    search_query = request.GET.get('q', '')
    
    # Base queryset
    income_records = Income.objects.filter(company=user_company)
    
    # Apply filters
    if source_filter:
        income_records = income_records.filter(income_source=source_filter)
    
    if method_filter:
        income_records = income_records.filter(payment_method=method_filter)
    
    if customer_filter:
        income_records = income_records.filter(customer_id=customer_filter)
    
    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, '%Y-%m-%d').date()
            income_records = income_records.filter(payment_date__date__gte=date_from_obj)
        except ValueError:
            pass
    
    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, '%Y-%m-%d').date()
            income_records = income_records.filter(payment_date__date__lte=date_to_obj)
        except ValueError:
            pass
    
    if search_query:
        income_records = income_records.filter(
            Q(description__icontains=search_query) |
            Q(reference_number__icontains=search_query) |
            Q(customer__name__icontains=search_query) |
            Q(notes__icontains=search_query)
        )
    
    # Order by date (newest first)
    income_records = income_records.order_by('-payment_date', '-created_at')
    
    # Pagination
    paginator = Paginator(income_records, 25)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Get totals for filtered results
    totals = income_records.aggregate(
        total_amount=Sum('amount'),
        total_base_rental=Sum('base_rental_amount'),
        total_late_fees=Sum('late_fee_amount'),
        total_damage_fees=Sum('damage_fee_amount'),
        total_deposits=Sum('deposit_amount'),
        count=Count('id')
    )
    
    # Get filter options
    customers = Customer.objects.filter(company=user_company).order_by('name')
    
    context = {
        'page_obj': page_obj,
        'source_filter': source_filter,
        'method_filter': method_filter,
        'customer_filter': customer_filter,
        'date_from': date_from,
        'date_to': date_to,
        'search_query': search_query,
        'totals': totals,
        'customers': customers,
        'income_source_choices': Income.INCOME_SOURCE_CHOICES,
        'payment_method_choices': Income.PAYMENT_METHOD_CHOICES,
    }
    
    return render(request, 'rentals/income_list.html', context)


@login_required
def record_income_view(request):
    """Record a manual income entry."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    if request.method == 'POST':
        try:
            customer_id = request.POST.get('customer')
            amount = Decimal(request.POST.get('amount', '0.00'))
            description = request.POST.get('description', '')
            payment_method = request.POST.get('payment_method', 'cash')
            payment_date_str = request.POST.get('payment_date', '')
            reference_number = request.POST.get('reference_number', '')
            notes = request.POST.get('notes', '')
            
            # Validate
            if amount <= 0:
                messages.error(request, 'Amount must be greater than zero.')
                return redirect('record-income')
            
            if not description:
                messages.error(request, 'Description is required.')
                return redirect('record-income')
            
            # Parse payment date
            payment_date = None
            if payment_date_str:
                try:
                    payment_date = timezone.make_aware(
                        datetime.strptime(payment_date_str, '%Y-%m-%d')
                    )
                except ValueError:
                    pass
            
            # Get customer if provided
            customer = None
            if customer_id:
                customer = get_object_or_404(Customer, id=customer_id, company=user_company)
            
            # Record income
            income = record_manual_income(
                company=user_company,
                customer=customer,
                amount=amount,
                description=description,
                payment_method=payment_method,
                payment_date=payment_date,
                recorded_by=request.user,
                reference_number=reference_number,
                notes=notes
            )
            
            messages.success(request, f'Income of ${amount} recorded successfully.')
            return redirect('income-list')
            
        except Exception as e:
            messages.error(request, f'Error recording income: {str(e)}')
            return redirect('record-income')
    
    # GET request - show form
    customers = Customer.objects.filter(company=user_company).order_by('name')
    
    context = {
        'customers': customers,
        'payment_method_choices': Income.PAYMENT_METHOD_CHOICES,
    }
    
    return render(request, 'rentals/record_income.html', context)


@login_required
def income_detail_view(request, income_id):
    """View details of a specific income record."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    income = get_object_or_404(Income, id=income_id, company=user_company)
    
    context = {
        'income': income,
    }
    
    return render(request, 'rentals/income_detail.html', context)

