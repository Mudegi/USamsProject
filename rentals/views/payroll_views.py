# rentals/views/payroll_views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Sum, Q, Count
from django.utils import timezone
from django.core.paginator import Paginator
from django.utils.safestring import mark_safe
import json
from decimal import Decimal
from datetime import datetime, timedelta, date

from ..models import PayrollPayment, PayrollPeriod, Employee, Company
from .views import get_user_company


@login_required
def payroll_dashboard_view(request):
    """Payroll dashboard with analytics and summary stats."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    # Date filters
    today = timezone.now().date()
    this_month_start = today.replace(day=1)
    last_month_start = (this_month_start - timedelta(days=1)).replace(day=1)
    last_month_end = this_month_start - timedelta(days=1)
    this_year_start = today.replace(month=1, day=1)
    
    # Get all payroll payments for this company
    all_payments = PayrollPayment.objects.filter(company=user_company)
    
    # Today's payroll - calculate manually since net_pay is a property
    today_payments = all_payments.filter(payment_date=today)
    today_payroll = sum(p.net_pay for p in today_payments)
    today_count = today_payments.count()
    
    # This month's payroll
    this_month_payments = all_payments.filter(payment_date__gte=this_month_start)
    this_month_payroll = sum(p.net_pay for p in this_month_payments)
    this_month_count = this_month_payments.count()
    
    # Last month's payroll
    last_month_payments = all_payments.filter(
        payment_date__gte=last_month_start,
        payment_date__lte=last_month_end
    )
    last_month_payroll = sum(p.net_pay for p in last_month_payments)
    last_month_count = last_month_payments.count()
    
    # This year's payroll
    this_year_payments = all_payments.filter(payment_date__gte=this_year_start)
    this_year_payroll = sum(p.net_pay for p in this_year_payments)
    this_year_count = this_year_payments.count()
    
    # Total payroll (all time)
    total_payroll = sum(p.net_pay for p in all_payments)
    total_count = all_payments.count()
    
    # Payroll by employee - calculate manually
    employee_totals = {}
    for payment in all_payments:
        emp_id = payment.employee_id
        emp_name = payment.employee.name
        if emp_id not in employee_totals:
            employee_totals[emp_id] = {'employee_name': emp_name, 'employee_id': emp_id, 'total': Decimal('0.00'), 'count': 0}
        employee_totals[emp_id]['total'] += payment.net_pay
        employee_totals[emp_id]['count'] += 1
    
    payroll_by_employee = sorted(employee_totals.values(), key=lambda x: x['total'], reverse=True)[:10]
    
    # Payroll by payment method - calculate manually
    method_totals = {}
    for payment in all_payments:
        method = payment.payment_method
        if method not in method_totals:
            method_totals[method] = {'payment_method': method, 'total': Decimal('0.00'), 'count': 0}
        method_totals[method]['total'] += payment.net_pay
        method_totals[method]['count'] += 1
    
    payroll_by_method = []
    for item in method_totals.values():
        method_name = dict(PayrollPayment.PAYMENT_METHOD_CHOICES).get(item['payment_method'], item['payment_method'])
        payroll_by_method.append({
            'payment_method': method_name,
            'total': item['total'],
            'count': item['count']
        })
    payroll_by_method.sort(key=lambda x: x['total'], reverse=True)
    
    # Payment status breakdown - calculate manually
    status_breakdown = {}
    for payment in all_payments:
        status = payment.payment_status
        if status not in status_breakdown:
            status_breakdown[status] = {'payment_status': status, 'total': Decimal('0.00'), 'count': 0}
        status_breakdown[status]['total'] += payment.net_pay
        status_breakdown[status]['count'] += 1
    status_breakdown = list(status_breakdown.values())
    
    # Recent payments (last 10 transactions)
    recent_payments = all_payments.order_by('-payment_date', '-created_at')[:10]
    
    # Monthly trend (last 6 months)
    monthly_trend = []
    for i in range(6):
        month_date = today - timedelta(days=30 * i)
        month_start = month_date.replace(day=1)
        if i < 5:
            next_month = (month_start + timedelta(days=32)).replace(day=1)
            month_end = next_month - timedelta(days=1)
        else:
            month_end = today
        
        month_payments = all_payments.filter(
            payment_date__gte=month_start,
            payment_date__lte=month_end
        )
        month_payroll = sum(p.net_pay for p in month_payments)
        
        monthly_trend.append({
            'month': month_start.strftime('%b %Y'),
            'month_short': month_start.strftime('%b'),
            'total': float(month_payroll)  # Convert to float for JSON
        })
    
    monthly_trend.reverse()
    
    # Pending payments
    pending_payments = all_payments.filter(payment_status='pending').order_by('payment_date')[:10]
    
    context = {
        'today': today,
        'today_payroll': today_payroll,
        'today_count': today_count,
        'this_month_payroll': this_month_payroll,
        'this_month_count': this_month_count,
        'last_month_payroll': last_month_payroll,
        'last_month_count': last_month_count,
        'this_year_payroll': this_year_payroll,
        'this_year_count': this_year_count,
        'total_payroll': total_payroll,
        'total_count': total_count,
        'payroll_by_employee': payroll_by_employee,
        'payroll_by_method': payroll_by_method,
        'status_breakdown': status_breakdown,
        'recent_payments': recent_payments,
        'monthly_trend': monthly_trend,
        'pending_payments': pending_payments,
    }
    
    return render(request, 'rentals/payroll_dashboard.html', context)


@login_required
def payroll_list_view(request):
    """List all payroll payments with filtering and search."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    # Get filter parameters
    search_query = request.GET.get('search', '')
    employee_id = request.GET.get('employee', '')
    status = request.GET.get('status', '')
    start_date = request.GET.get('start_date', '')
    end_date = request.GET.get('end_date', '')
    
    # Base queryset
    payments = PayrollPayment.objects.filter(company=user_company).select_related('employee', 'payroll_period')
    
    # Apply filters
    if search_query:
        payments = payments.filter(
            Q(employee__name__icontains=search_query) |
            Q(notes__icontains=search_query) |
            Q(check_number__icontains=search_query) |
            Q(transaction_reference__icontains=search_query)
        )
    
    if employee_id:
        payments = payments.filter(employee_id=employee_id)
    
    if status:
        payments = payments.filter(payment_status=status)
    
    if start_date:
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d').date()
            payments = payments.filter(payment_date__gte=start_date_obj)
        except ValueError:
            pass
    
    if end_date:
        try:
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d').date()
            payments = payments.filter(payment_date__lte=end_date_obj)
        except ValueError:
            pass
    
    # Order by date (most recent first)
    payments = payments.order_by('-payment_date', '-created_at')
    
    # Pagination
    paginator = Paginator(payments, 25)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Summary stats - calculate manually since net_pay is a property
    total_amount = sum(p.net_pay for p in payments)
    payment_count = payments.count()
    
    # Get employees for filter dropdown
    employees = Employee.objects.filter(company=user_company, is_active=True).order_by('name')
    
    context = {
        'page_obj': page_obj,
        'payments': page_obj,
        'total_amount': total_amount,
        'payment_count': payment_count,
        'employees': employees,
        'search_query': search_query,
        'selected_employee': employee_id,
        'selected_status': status,
        'start_date': start_date,
        'end_date': end_date,
    }
    
    return render(request, 'rentals/payroll_list.html', context)


@login_required
def add_payroll_payment_view(request):
    """Add a new payroll payment."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    if request.method == 'POST':
        try:
            employee_id = request.POST.get('employee')
            payment_date = request.POST.get('payment_date')
            pay_period_start = request.POST.get('pay_period_start') or None
            pay_period_end = request.POST.get('pay_period_end') or None
            gross_pay = Decimal(request.POST.get('gross_pay', '0'))
            tax_deduction = Decimal(request.POST.get('tax_deduction', '0'))
            other_deductions = Decimal(request.POST.get('other_deductions', '0'))
            deduction_notes = request.POST.get('deduction_notes', '')
            payment_method = request.POST.get('payment_method', 'bank_transfer')
            payment_status = request.POST.get('payment_status', 'pending')
            check_number = request.POST.get('check_number', '')
            transaction_reference = request.POST.get('transaction_reference', '')
            notes = request.POST.get('notes', '')
            payroll_period_id = request.POST.get('payroll_period') or None
            
            # Validate employee
            employee = get_object_or_404(Employee, id=employee_id, company=user_company)
            
            # Parse dates
            payment_date_obj = datetime.strptime(payment_date, '%Y-%m-%d').date()
            pay_period_start_obj = None
            pay_period_end_obj = None
            if pay_period_start:
                pay_period_start_obj = datetime.strptime(pay_period_start, '%Y-%m-%d').date()
            if pay_period_end:
                pay_period_end_obj = datetime.strptime(pay_period_end, '%Y-%m-%d').date()
            
            # Get payroll period if provided
            payroll_period = None
            if payroll_period_id:
                try:
                    payroll_period = PayrollPeriod.objects.get(id=payroll_period_id, company=user_company)
                except PayrollPeriod.DoesNotExist:
                    pass
            
            # Create payment
            payment = PayrollPayment.objects.create(
                company=user_company,
                employee=employee,
                payroll_period=payroll_period,
                payment_date=payment_date_obj,
                pay_period_start=pay_period_start_obj,
                pay_period_end=pay_period_end_obj,
                gross_pay=gross_pay,
                tax_deduction=tax_deduction,
                other_deductions=other_deductions,
                deduction_notes=deduction_notes,
                payment_method=payment_method,
                payment_status=payment_status,
                check_number=check_number,
                transaction_reference=transaction_reference,
                notes=notes,
                created_by=request.user
            )
            
            messages.success(request, f'Payroll payment for {employee.name} created successfully.')
            return redirect('payroll-detail', payment_id=payment.id)
            
        except Exception as e:
            messages.error(request, f'Error creating payroll payment: {str(e)}')
    
    # GET request - show form
    employees = Employee.objects.filter(company=user_company, is_active=True).order_by('name')
    payroll_periods = PayrollPeriod.objects.filter(company=user_company, status__in=['draft', 'processing']).order_by('-start_date')
    
    # Create employee data for JavaScript auto-population
    employees_data = {}
    for emp in employees:
        employees_data[emp.id] = {
            'pay_rate': float(emp.pay_rate),
            'pay_structure': emp.pay_structure,
        }
    
    context = {
        'employees': employees,
        'payroll_periods': payroll_periods,
        'today': timezone.now().date(),
        'employees_data_json': mark_safe(json.dumps(employees_data)),
    }
    
    return render(request, 'rentals/add_payroll_payment.html', context)


@login_required
def edit_payroll_payment_view(request, payment_id):
    """Edit an existing payroll payment."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    payment = get_object_or_404(PayrollPayment, id=payment_id, company=user_company)
    
    if request.method == 'POST':
        try:
            payment_date = request.POST.get('payment_date')
            pay_period_start = request.POST.get('pay_period_start') or None
            pay_period_end = request.POST.get('pay_period_end') or None
            gross_pay = Decimal(request.POST.get('gross_pay', '0'))
            tax_deduction = Decimal(request.POST.get('tax_deduction', '0'))
            other_deductions = Decimal(request.POST.get('other_deductions', '0'))
            deduction_notes = request.POST.get('deduction_notes', '')
            payment_method = request.POST.get('payment_method', 'bank_transfer')
            payment_status = request.POST.get('payment_status', 'pending')
            check_number = request.POST.get('check_number', '')
            transaction_reference = request.POST.get('transaction_reference', '')
            notes = request.POST.get('notes', '')
            payroll_period_id = request.POST.get('payroll_period') or None
            
            # Parse dates
            payment_date_obj = datetime.strptime(payment_date, '%Y-%m-%d').date()
            pay_period_start_obj = None
            pay_period_end_obj = None
            if pay_period_start:
                pay_period_start_obj = datetime.strptime(pay_period_start, '%Y-%m-%d').date()
            if pay_period_end:
                pay_period_end_obj = datetime.strptime(pay_period_end, '%Y-%m-%d').date()
            
            # Get payroll period if provided
            payroll_period = None
            if payroll_period_id:
                try:
                    payroll_period = PayrollPeriod.objects.get(id=payroll_period_id, company=user_company)
                except PayrollPeriod.DoesNotExist:
                    pass
            
            # Update payment
            payment.payment_date = payment_date_obj
            payment.pay_period_start = pay_period_start_obj
            payment.pay_period_end = pay_period_end_obj
            payment.gross_pay = gross_pay
            payment.tax_deduction = tax_deduction
            payment.other_deductions = other_deductions
            payment.deduction_notes = deduction_notes
            payment.payment_method = payment_method
            payment.payment_status = payment_status
            payment.check_number = check_number
            payment.transaction_reference = transaction_reference
            payment.notes = notes
            payment.payroll_period = payroll_period
            payment.save()
            
            messages.success(request, f'Payroll payment for {payment.employee.name} updated successfully.')
            return redirect('payroll-detail', payment_id=payment.id)
            
        except Exception as e:
            messages.error(request, f'Error updating payroll payment: {str(e)}')
    
    # GET request - show form
    employees = Employee.objects.filter(company=user_company, is_active=True).order_by('name')
    payroll_periods = PayrollPeriod.objects.filter(company=user_company).order_by('-start_date')
    
    # Create employee data for JavaScript auto-population
    employees_data = {}
    for emp in employees:
        employees_data[emp.id] = {
            'pay_rate': float(emp.pay_rate),
            'pay_structure': emp.pay_structure,
        }
    
    context = {
        'payment': payment,
        'employees': employees,
        'payroll_periods': payroll_periods,
        'today': timezone.now().date(),
        'employees_data_json': mark_safe(json.dumps(employees_data)),
    }
    
    return render(request, 'rentals/edit_payroll_payment.html', context)


@login_required
def payroll_detail_view(request, payment_id):
    """View details of a single payroll payment."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    payment = get_object_or_404(PayrollPayment, id=payment_id, company=user_company)
    
    context = {
        'payment': payment,
    }
    
    return render(request, 'rentals/payroll_detail.html', context)


@login_required
def delete_payroll_payment_view(request, payment_id):
    """Delete a payroll payment."""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    payment = get_object_or_404(PayrollPayment, id=payment_id, company=user_company)
    
    if request.method == 'POST':
        employee_name = payment.employee.name
        payment.delete()
        messages.success(request, f'Payroll payment for {employee_name} deleted successfully.')
        return redirect('payroll-list')
    
    context = {
        'payment': payment,
    }
    
    return render(request, 'rentals/delete_payroll_payment.html', context)

