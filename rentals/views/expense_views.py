# rentals/views/expense_views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Sum, Q, Count
from django.utils import timezone
from django.core.paginator import Paginator
from decimal import Decimal
from datetime import datetime, timedelta, date

from ..models import Expense, Company
from .views import get_user_company


@login_required
def expense_dashboard_view(request):
    """Expense dashboard with analytics and summary stats."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    # Date filters
    today = timezone.now().date()
    this_month_start = today.replace(day=1)
    last_month_start = (this_month_start - timedelta(days=1)).replace(day=1)
    last_month_end = this_month_start - timedelta(days=1)
    this_year_start = today.replace(month=1, day=1)
    
    # Get all expenses for this company
    all_expenses = Expense.objects.filter(company=user_company)
    
    # Today's expenses
    today_expenses = all_expenses.filter(expense_date=today).aggregate(
        total=Sum('amount')
    )['total'] or Decimal('0.00')
    
    # This month's expenses
    this_month_expenses = all_expenses.filter(
        expense_date__gte=this_month_start
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    # Last month's expenses
    last_month_expenses = all_expenses.filter(
        expense_date__gte=last_month_start,
        expense_date__lte=last_month_end
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    # This year's expenses
    this_year_expenses = all_expenses.filter(
        expense_date__gte=this_year_start
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    # Total expenses (all time)
    total_expenses = all_expenses.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    # Expenses by category
    expenses_by_category_raw = all_expenses.values('expense_category').annotate(
        total=Sum('amount'),
        count=Count('id')
    ).order_by('-total')
    
    # Format category names for display
    expenses_by_category = []
    for item in expenses_by_category_raw:
        category_name = dict(Expense.EXPENSE_CATEGORY_CHOICES).get(item['expense_category'], item['expense_category'])
        expenses_by_category.append({
            'expense_category': category_name,
            'total': item['total'],
            'count': item['count']
        })
    
    # Expenses by payment method
    expenses_by_method_raw = all_expenses.values('payment_method').annotate(
        total=Sum('amount'),
        count=Count('id')
    ).order_by('-total')
    
    # Format method names for display
    expenses_by_method = []
    for item in expenses_by_method_raw:
        method_name = dict(Expense.PAYMENT_METHOD_CHOICES).get(item['payment_method'], item['payment_method'])
        expenses_by_method.append({
            'payment_method': method_name,
            'total': item['total'],
            'count': item['count']
        })
    
    # Recent expenses (last 10 transactions)
    recent_expenses = all_expenses.order_by('-expense_date', '-created_at')[:10]
    
    # Monthly trend (last 6 months)
    monthly_trend = []
    monthly_amounts = []
    for i in range(6):
        month_date = today - timedelta(days=30 * i)
        month_start = month_date.replace(day=1)
        if i < 5:
            next_month = (month_start + timedelta(days=32)).replace(day=1)
            month_end = next_month - timedelta(days=1)
        else:
            month_end = today
        
        month_total = all_expenses.filter(
            expense_date__gte=month_start,
            expense_date__lte=month_end
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        
        monthly_trend.append({
            'month': month_start.strftime('%b %Y'),
            'total': month_total
        })
        monthly_amounts.append(float(month_total))
    
    monthly_trend.reverse()
    monthly_amounts.reverse()
    
    # Recurring expenses
    recurring_expenses = all_expenses.filter(is_recurring=True).order_by('next_due_date')
    
    context = {
        'today': today,
        'today_expenses': today_expenses,
        'this_month_expenses': this_month_expenses,
        'last_month_expenses': last_month_expenses,
        'this_year_expenses': this_year_expenses,
        'total_expenses': total_expenses,
        'expenses_by_category': expenses_by_category,
        'expenses_by_method': expenses_by_method,
        'recent_expenses': recent_expenses,
        'monthly_trend': monthly_trend,
        'monthly_amounts': monthly_amounts,
        'recurring_expenses': recurring_expenses,
    }
    
    return render(request, 'rentals/expense_dashboard.html', context)


@login_required
def expense_list_view(request):
    """List all expenses with filtering and search."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    # Get filter parameters
    category_filter = request.GET.get('category', '')
    payment_method_filter = request.GET.get('payment_method', '')
    search_query = request.GET.get('q', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    recurring_only = request.GET.get('recurring', '') == 'on'
    
    # Base query
    expenses = Expense.objects.filter(company=user_company)
    
    # Apply filters
    if category_filter:
        expenses = expenses.filter(expense_category=category_filter)
    
    if payment_method_filter:
        expenses = expenses.filter(payment_method=payment_method_filter)
    
    if recurring_only:
        expenses = expenses.filter(is_recurring=True)
    
    # Date range filter
    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, '%Y-%m-%d').date()
            expenses = expenses.filter(expense_date__gte=date_from_obj)
        except ValueError:
            pass
    
    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, '%Y-%m-%d').date()
            expenses = expenses.filter(expense_date__lte=date_to_obj)
        except ValueError:
            pass
    
    # Search
    if search_query:
        expenses = expenses.filter(
            Q(description__icontains=search_query) |
            Q(vendor_name__icontains=search_query) |
            Q(invoice_number__icontains=search_query) |
            Q(reference_number__icontains=search_query) |
            Q(notes__icontains=search_query)
        )
    
    # Sorting
    sort_by = request.GET.get('sort', '-expense_date')
    valid_sorts = {
        'expense_date': 'expense_date',
        '-expense_date': '-expense_date',
        'amount': 'amount',
        '-amount': '-amount',
        'category': 'expense_category',
        '-category': '-expense_category',
    }
    if sort_by in valid_sorts:
        expenses = expenses.order_by(valid_sorts[sort_by])
    else:
        expenses = expenses.order_by('-expense_date', '-created_at')
    
    # Pagination
    paginator = Paginator(expenses, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Calculate totals
    total_expenses = expenses.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    context = {
        'expenses': page_obj,
        'page_obj': page_obj,
        'category_filter': category_filter,
        'payment_method_filter': payment_method_filter,
        'search_query': search_query,
        'date_from': date_from,
        'date_to': date_to,
        'recurring_only': recurring_only,
        'current_sort': sort_by,
        'total_expenses': total_expenses,
        'category_choices': Expense.EXPENSE_CATEGORY_CHOICES,
        'payment_method_choices': Expense.PAYMENT_METHOD_CHOICES,
    }
    
    return render(request, 'rentals/expense_list.html', context)


@login_required
def add_expense_view(request):
    """Add a new expense."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    if request.method == 'POST':
        from ..models import SerializedAsset, Item
        
        linked_asset_id = request.POST.get('linked_asset')
        linked_item_id = request.POST.get('linked_item')
        
        expense = Expense.objects.create(
            company=user_company,
            expense_category=request.POST.get('expense_category'),
            amount=Decimal(request.POST.get('amount', '0.00')),
            payment_method=request.POST.get('payment_method', 'cash'),
            expense_date=request.POST.get('expense_date') or timezone.now().date(),
            vendor_name=request.POST.get('vendor_name', ''),
            invoice_number=request.POST.get('invoice_number', ''),
            description=request.POST.get('description', ''),
            notes=request.POST.get('notes', ''),
            reference_number=request.POST.get('reference_number', ''),
            is_recurring=request.POST.get('is_recurring') == 'on',
            recurring_frequency=request.POST.get('recurring_frequency') or None,
            next_due_date=request.POST.get('next_due_date') or None,
            linked_asset_id=linked_asset_id if linked_asset_id else None,
            linked_item_id=linked_item_id if linked_item_id else None,
            recorded_by=request.user
        )
        
        messages.success(request, f"Expense of ${expense.amount} recorded successfully!")
        return redirect('expense-detail', expense_id=expense.id)
    
    # GET request - show form
    from datetime import date
    from ..models import SerializedAsset, Item
    
    # Get assets and items for linking dropdowns
    assets = SerializedAsset.objects.filter(company=user_company).order_by('name', 'serial_number')
    items = Item.objects.filter(company=user_company).order_by('name')
    
    context = {
        'category_choices': Expense.EXPENSE_CATEGORY_CHOICES,
        'payment_method_choices': Expense.PAYMENT_METHOD_CHOICES,
        'assets': assets,
        'items': items,
        'today': date.today(),
    }
    return render(request, 'rentals/add_expense.html', context)


@login_required
def edit_expense_view(request, expense_id):
    """Edit an existing expense."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    expense = get_object_or_404(Expense, pk=expense_id, company=user_company)
    
    if request.method == 'POST':
        expense.expense_category = request.POST.get('expense_category')
        expense.amount = Decimal(request.POST.get('amount', '0.00'))
        expense.payment_method = request.POST.get('payment_method', 'cash')
        expense.expense_date = request.POST.get('expense_date') or timezone.now().date()
        expense.vendor_name = request.POST.get('vendor_name', '')
        expense.invoice_number = request.POST.get('invoice_number', '')
        expense.description = request.POST.get('description', '')
        expense.notes = request.POST.get('notes', '')
        expense.reference_number = request.POST.get('reference_number', '')
        expense.is_recurring = request.POST.get('is_recurring') == 'on'
        expense.recurring_frequency = request.POST.get('recurring_frequency') or None
        expense.next_due_date = request.POST.get('next_due_date') or None
        
        linked_asset_id = request.POST.get('linked_asset')
        linked_item_id = request.POST.get('linked_item')
        expense.linked_asset_id = linked_asset_id if linked_asset_id else None
        expense.linked_item_id = linked_item_id if linked_item_id else None
        
        expense.save()
        
        messages.success(request, "Expense updated successfully!")
        return redirect('expense-detail', expense_id=expense.id)
    
    # GET request - show form
    from datetime import date
    from ..models import SerializedAsset, Item
    
    # Get assets and items for linking dropdowns
    assets = SerializedAsset.objects.filter(company=user_company).order_by('name', 'serial_number')
    items = Item.objects.filter(company=user_company).order_by('name')
    
    context = {
        'expense': expense,
        'category_choices': Expense.EXPENSE_CATEGORY_CHOICES,
        'payment_method_choices': Expense.PAYMENT_METHOD_CHOICES,
        'assets': assets,
        'items': items,
        'today': date.today(),
    }
    return render(request, 'rentals/edit_expense.html', context)


@login_required
def expense_detail_view(request, expense_id):
    """View expense details."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    expense = get_object_or_404(Expense, pk=expense_id, company=user_company)
    
    context = {
        'expense': expense,
    }
    return render(request, 'rentals/expense_detail.html', context)


@login_required
def delete_expense_view(request, expense_id):
    """Delete an expense."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    expense = get_object_or_404(Expense, pk=expense_id, company=user_company)
    
    if request.method == 'POST':
        amount = expense.amount
        expense.delete()
        messages.success(request, f"Expense of ${amount} deleted successfully!")
        return redirect('expense-list')
    
    context = {
        'expense': expense,
    }
    return render(request, 'rentals/delete_expense.html', context)

