# rentals/views/financial_views.py
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.db.models import Sum, Q
from django.utils import timezone
from decimal import Decimal
from datetime import timedelta, date

from ..models import Income, Expense, Company
from .views import get_user_company


@login_required
def financial_overview_view(request):
    """
    Financial Overview Dashboard combining Income and Expenses
    Shows profit/loss, margins, and financial health
    """
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    # Date filters
    today = timezone.now().date()
    this_month_start = today.replace(day=1)
    last_month_start = (this_month_start - timedelta(days=1)).replace(day=1)
    last_month_end = this_month_start - timedelta(days=1)
    this_year_start = today.replace(month=1, day=1)
    
    # Get date range from query params (optional)
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    
    # Get all income and expenses
    all_income = Income.objects.filter(company=user_company)
    all_expenses = Expense.objects.filter(company=user_company)
    
    # Apply date filters if provided
    if date_from:
        try:
            date_from_obj = date.fromisoformat(date_from)
            all_income = all_income.filter(payment_date__date__gte=date_from_obj)
            all_expenses = all_expenses.filter(expense_date__gte=date_from_obj)
        except ValueError:
            pass
    
    if date_to:
        try:
            date_to_obj = date.fromisoformat(date_to)
            all_income = all_income.filter(payment_date__date__lte=date_to_obj)
            all_expenses = all_expenses.filter(expense_date__lte=date_to_obj)
        except ValueError:
            pass
    
    # Calculate totals
    total_income = all_income.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_expenses = all_expenses.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    net_profit = total_income - total_expenses
    
    # Calculate profit margin
    profit_margin = (net_profit / total_income * 100) if total_income > 0 else Decimal('0.00')
    
    # Today's totals
    today_income = Income.objects.filter(
        company=user_company,
        payment_date__date=today
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    today_expenses = Expense.objects.filter(
        company=user_company,
        expense_date=today
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    today_profit = today_income - today_expenses
    
    # This month's totals
    this_month_income = Income.objects.filter(
        company=user_company,
        payment_date__date__gte=this_month_start
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    this_month_expenses = Expense.objects.filter(
        company=user_company,
        expense_date__gte=this_month_start
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    this_month_profit = this_month_income - this_month_expenses
    
    # Last month's totals
    last_month_income = Income.objects.filter(
        company=user_company,
        payment_date__date__gte=last_month_start,
        payment_date__date__lte=last_month_end
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    last_month_expenses = Expense.objects.filter(
        company=user_company,
        expense_date__gte=last_month_start,
        expense_date__lte=last_month_end
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    last_month_profit = last_month_income - last_month_expenses
    
    # This year's totals
    this_year_income = Income.objects.filter(
        company=user_company,
        payment_date__date__gte=this_year_start
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    this_year_expenses = Expense.objects.filter(
        company=user_company,
        expense_date__gte=this_year_start
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    this_year_profit = this_year_income - this_year_expenses
    
    # Monthly trend (last 6 months) - combined view
    monthly_trend = []
    for i in range(6):
        month_date = today - timedelta(days=30 * i)
        month_start = month_date.replace(day=1)
        if i < 5:
            next_month = (month_start + timedelta(days=32)).replace(day=1)
            month_end = next_month - timedelta(days=1)
        else:
            month_end = today
        
        month_income = Income.objects.filter(
            company=user_company,
            payment_date__date__gte=month_start,
            payment_date__date__lte=month_end
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        
        month_expenses = Expense.objects.filter(
            company=user_company,
            expense_date__gte=month_start,
            expense_date__lte=month_end
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        
        month_profit = month_income - month_expenses
        
        monthly_trend.append({
            'month': month_start.strftime('%b %Y'),
            'income': float(month_income),
            'expenses': float(month_expenses),
            'profit': float(month_profit),
        })
    
    monthly_trend.reverse()
    
    # Expenses by category (top 5)
    top_expense_categories_raw = Expense.objects.filter(
        company=user_company
    ).values('expense_category').annotate(
        total=Sum('amount')
    ).order_by('-total')[:5]
    
    top_expense_categories = []
    for item in top_expense_categories_raw:
        category_name = dict(Expense.EXPENSE_CATEGORY_CHOICES).get(item['expense_category'], item['expense_category'])
        top_expense_categories.append({
            'expense_category': category_name,
            'total': item['total']
        })
    
    # Income by source (top 5)
    top_income_sources_raw = Income.objects.filter(
        company=user_company
    ).values('income_source').annotate(
        total=Sum('amount')
    ).order_by('-total')[:5]
    
    top_income_sources = []
    for item in top_income_sources_raw:
        source_name = dict(Income.INCOME_SOURCE_CHOICES).get(item['income_source'], item['income_source'])
        top_income_sources.append({
            'income_source': source_name,
            'total': item['total']
        })
    
    # Recent transactions (last 10)
    recent_incomes = Income.objects.filter(
        company=user_company
    ).order_by('-payment_date', '-created_at')[:5]
    
    recent_expenses = Expense.objects.filter(
        company=user_company
    ).order_by('-expense_date', '-created_at')[:5]
    
    context = {
        'today': today,
        'date_from': date_from,
        'date_to': date_to,
        
        # Totals
        'total_income': total_income,
        'total_expenses': total_expenses,
        'net_profit': net_profit,
        'profit_margin': profit_margin,
        
        # Today
        'today_income': today_income,
        'today_expenses': today_expenses,
        'today_profit': today_profit,
        
        # This month
        'this_month_income': this_month_income,
        'this_month_expenses': this_month_expenses,
        'this_month_profit': this_month_profit,
        
        # Last month
        'last_month_income': last_month_income,
        'last_month_expenses': last_month_expenses,
        'last_month_profit': last_month_profit,
        
        # This year
        'this_year_income': this_year_income,
        'this_year_expenses': this_year_expenses,
        'this_year_profit': this_year_profit,
        
        # Trends
        'monthly_trend': monthly_trend,
        'top_expense_categories': top_expense_categories,
        'top_income_sources': top_income_sources,
        'recent_incomes': recent_incomes,
        'recent_expenses': recent_expenses,
    }
    
    return render(request, 'rentals/financial_overview.html', context)

