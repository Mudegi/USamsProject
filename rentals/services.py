# rentals/services.py
from django.utils import timezone
from decimal import Decimal
from datetime import timedelta
# Use absolute import to work when loaded via importlib
try:
    from rentals.models import (
        SerializedAsset, DispatchLog, Alert, RentalOrder, RentalLineItem, Booking,
        Income, RentalInvoice, Function, FunctionItemAssignment, FunctionActivity,
        FunctionExpense, FunctionChecklistItem, FunctionTemplate, FunctionTemplateItem,
        Expense, PayrollPayment
    )
except ImportError:
    # Fallback to relative import if absolute doesn't work
    from .models import (
        SerializedAsset, DispatchLog, Alert, RentalOrder, RentalLineItem, Booking,
        Income, RentalInvoice, Function, FunctionItemAssignment, FunctionActivity,
        FunctionExpense, FunctionChecklistItem, FunctionTemplate, FunctionTemplateItem,
        Expense, PayrollPayment
    )

def process_rental_return(transaction):
    """Processes the return of a rental item."""
    # This function is for the old transaction system
    # Implementation details...
    pass

def calculate_labor_cost(transaction):
    """Calculates the labor cost for a given transaction."""
    total_labor_cost = Decimal('0.00')
    # Implementation details...
    return total_labor_cost

def calculate_and_save_rental_fee(transaction):
    """Calculates the base rental fee for a transaction AND saves it to the database."""
    # Implementation details...
    pass

def dispatch_asset(asset, customer, expected_return_date, condition_out, site=None):
    """
    Handles the logic for dispatching a serialized asset.
    Creates a DispatchLog entry and updates asset status.
    """
    try:
        # Check if asset is available
        if asset.status != 'Available':
            return {
                'success': False,
                'message': f'Asset {asset.serial_number} is not available (Status: {asset.status}).'
            }
        
        # Create dispatch log
        dispatch_log = DispatchLog.objects.create(
            company=asset.company,
            asset=asset,
            customer=customer,
            site=site,
            expected_return_date=expected_return_date,
            condition_out=condition_out
        )
        
        # Update asset status
        asset.status = 'Rented'
        asset.save()
        
        return {
            'success': True,
            'message': f'Asset {asset.serial_number} dispatched successfully.',
            'dispatch_log': dispatch_log
        }
    except Exception as e:
        import logging
        logger = logging.getLogger('rentals')
        logger.error(f'Failed to dispatch asset {asset.serial_number}: {str(e)}', exc_info=True)
        return {
            'success': False,
            'message': f'Error dispatching asset: {str(e)}'
        }

def return_asset(asset, condition_in):
    """Handles the logic for returning a serialized asset."""
    # Implementation details...
    pass

def calculate_internal_labor_cost(transaction):
    """Calculates the internal labor cost for a given transaction."""
    # Implementation details...
    pass


def convert_booking_to_rental_order(booking):
    """
    Convert a booking to a rental order when customer picks up items.
    This creates a RentalOrder and RentalLineItems from the booking.
    
    Args:
        booking: Booking instance to convert
        
    Returns:
        dict: {'success': bool, 'message': str, 'rental_order': RentalOrder or None}
    """
    try:
        # Validate booking can be converted
        if booking.status == 'converted':
            return {
                'success': False,
                'message': 'This booking has already been converted to a rental order.',
                'rental_order': None
            }
        
        if booking.status == 'cancelled':
            return {
                'success': False,
                'message': 'Cannot convert a cancelled booking.',
                'rental_order': None
            }
        
        if not booking.line_items.exists():
            return {
                'success': False,
                'message': 'Cannot convert booking with no items.',
                'rental_order': None
            }
        
        # Determine customer (for customer bookings, use customer; for function bookings, use function's client)
        if booking.booking_type == 'customer':
            customer = booking.customer
        else:
            # For function bookings, we need to create or find a customer for the function's client
            # For now, we'll use the function's client_name to find/create customer
            from .models import Customer
            customer, created = Customer.objects.get_or_create(
                company=booking.company,
                name=booking.function.client_name,
                defaults={'contact_info': booking.function.client_contact}
            )
        
        # Create rental order
        rental_order = RentalOrder.objects.create(
            company=booking.company,
            customer=customer,
            checkout_date=timezone.now(),
            expected_return_date=booking.scheduled_return_date,
            is_finalized=False,
            total_amount_paid=booking.deposit_amount,  # Apply deposit as initial payment
        )
        
        # Create line items from booking line items
        for booking_line_item in booking.line_items.all():
            if booking_line_item.item_type == 'item':
                # Create rental line item for inventory item
                RentalLineItem.objects.create(
                    order=rental_order,
                    item=booking_line_item.item,
                    quantity=booking_line_item.quantity,
                    daily_rate_at_time_of_rental=booking_line_item.daily_rate_at_booking
                )
                # Reduce stock
                booking_line_item.item.current_stock -= booking_line_item.quantity
                booking_line_item.item.save()
                
            elif booking_line_item.item_type == 'asset':
                # For assets, create a DispatchLog
                asset = booking_line_item.asset
                dispatch_result = dispatch_asset(
                    asset=asset,
                    customer=customer,
                    expected_return_date=booking.scheduled_return_date,
                    condition_out='Good'  # Default condition, can be updated later
                )
                if not dispatch_result.get('success'):
                    # Log error but continue with other items
                    import logging
                    logger = logging.getLogger('rentals')
                    logger.warning(f"Failed to dispatch asset {asset.serial_number}: {dispatch_result.get('message')}")
        
        # Update booking status
        booking.status = 'converted'
        booking.converted_rental_order = rental_order
        booking.save()
        
        return {
            'success': True,
            'message': f'Booking {booking.booking_number} successfully converted to Rental Order #{rental_order.company_order_number}.',
            'rental_order': rental_order
        }
        
    except Exception as e:
        import logging
        logger = logging.getLogger('rentals')
        logger.error(
            f'Failed to convert booking {booking.booking_number} to rental order: {str(e)}',
            exc_info=True
        )
        return {
            'success': False,
            'message': f'Error converting booking: {str(e)}',
            'rental_order': None
        }

# --- INCOME TRACKING FUNCTIONS ---

def record_rental_order_income(rental_order, amount, payment_method='cash', payment_date=None, 
                                base_rental=Decimal('0.00'), late_fee=Decimal('0.00'), 
                                damage_fee=Decimal('0.00'), recorded_by=None, reference_number='', notes=''):
    """
    Record income from a rental order payment.
    
    Args:
        rental_order: RentalOrder instance
        amount: Total amount received
        payment_method: Payment method (default 'cash')
        payment_date: Date payment received (defaults to now)
        base_rental: Base rental amount (if not provided, will be calculated)
        late_fee: Late fee amount
        damage_fee: Damage/replacement fee amount
        recorded_by: User who recorded the payment
        reference_number: Check number, transaction ID, etc.
        notes: Additional notes
    """
    if payment_date is None:
        payment_date = timezone.now()
    
    # Calculate base rental if not provided
    if base_rental == Decimal('0.00'):
        base_rental = calculate_rental_order_base_amount(rental_order)
    
    income = Income.objects.create(
        company=rental_order.company,
        income_source='rental_order',
        rental_order=rental_order,
        customer=rental_order.customer,
        amount=amount,
        payment_method=payment_method,
        payment_date=payment_date,
        base_rental_amount=base_rental,
        late_fee_amount=late_fee,
        damage_fee_amount=damage_fee,
        reference_number=reference_number,
        description=f"Payment for Rental Order #{rental_order.company_order_number}",
        notes=notes,
        recorded_by=recorded_by
    )
    
    # Update rental order total_amount_paid
    rental_order.total_amount_paid += amount
    rental_order.save()
    
    # Send payment notification
    try:
        from .notification_service import notify_payment_received
        notify_payment_received(income, amount, payment_method)
    except Exception as e:
        import logging
        logger = logging.getLogger('rentals')
        logger.error(f"Failed to send payment notification: {str(e)}", exc_info=True)
    
    return income

def calculate_rental_order_base_amount(rental_order):
    """Calculate the base rental amount for a rental order from line items."""
    total = Decimal('0.00')
    rental_days = (rental_order.expected_return_date - rental_order.checkout_date.date()).days + 1
    if rental_days <= 0:
        rental_days = 1
    
    for line_item in rental_order.line_items.all():
        line_total = line_item.quantity * line_item.daily_rate_at_time_of_rental * rental_days
        total += line_total
    
    return total

def record_booking_deposit_income(booking, amount, payment_method='cash', payment_date=None, 
                                   recorded_by=None, reference_number='', notes=''):
    """Record income from a booking deposit payment."""
    if payment_date is None:
        payment_date = timezone.now()
    
    income = Income.objects.create(
        company=booking.company,
        income_source='booking_deposit',
        booking=booking,
        customer=booking.customer if booking.booking_type == 'customer' else None,
        amount=amount,
        payment_method=payment_method,
        payment_date=payment_date,
        deposit_amount=amount,
        reference_number=reference_number,
        description=f"Deposit for Booking {booking.booking_number}",
        notes=notes,
        recorded_by=recorded_by
    )
    
    # Update booking deposit
    booking.deposit_amount = amount
    booking.deposit_paid = True
    booking.deposit_paid_date = payment_date
    booking.save()
    
    return income

def record_asset_dispatch_income(dispatch_log, amount, payment_method='cash', payment_date=None,
                                 recorded_by=None, reference_number='', notes=''):
    """Record income from an asset dispatch rental."""
    if payment_date is None:
        payment_date = timezone.now()
    
    # Calculate rental days
    rental_days = (dispatch_log.expected_return_date - dispatch_log.dispatch_date.date()).days + 1
    if rental_days <= 0:
        rental_days = 1
    
    base_rental = dispatch_log.asset.daily_rental_rate * rental_days
    
    income = Income.objects.create(
        company=dispatch_log.company,
        income_source='asset_dispatch',
        dispatch_log=dispatch_log,
        customer=dispatch_log.customer,
        amount=amount,
        payment_method=payment_method,
        payment_date=payment_date,
        base_rental_amount=base_rental,
        reference_number=reference_number,
        description=f"Rental payment for {dispatch_log.asset.name} (Serial: {dispatch_log.asset.serial_number})",
        notes=notes,
        recorded_by=recorded_by
    )
    
    return income

def record_asset_dispatch_fee_income(dispatch_log, amount, fee_type='late_fee', payment_method='cash',
                                     payment_date=None, recorded_by=None, reference_number='', notes=''):
    """
    Record income from asset dispatch fees (late fees or damage fees).
    
    Args:
        dispatch_log: DispatchLog instance
        amount: Fee amount received
        fee_type: 'late_fee' or 'damage_fee'
        payment_method: Payment method
        payment_date: Date payment received
        recorded_by: User who recorded the payment
        reference_number: Check number, transaction ID, etc.
        notes: Additional notes
    """
    if payment_date is None:
        payment_date = timezone.now()
    
    income_source = 'asset_dispatch_fee'
    late_fee = amount if fee_type == 'late_fee' else Decimal('0.00')
    damage_fee = amount if fee_type == 'damage_fee' else Decimal('0.00')
    
    income = Income.objects.create(
        company=dispatch_log.company,
        income_source=income_source,
        dispatch_log=dispatch_log,
        customer=dispatch_log.customer,
        amount=amount,
        payment_method=payment_method,
        payment_date=payment_date,
        late_fee_amount=late_fee,
        damage_fee_amount=damage_fee,
        reference_number=reference_number,
        description=f"{fee_type.replace('_', ' ').title()} for {dispatch_log.asset.name}",
        notes=notes,
        recorded_by=recorded_by
    )
    
    # Update dispatch log
    if fee_type == 'late_fee':
        dispatch_log.late_fee_paid += amount
        if dispatch_log.late_fee_paid >= dispatch_log.late_fee_calculated:
            dispatch_log.is_late_fee_reconciled = True
            dispatch_log.late_fee_paid = dispatch_log.late_fee_calculated
    elif fee_type == 'damage_fee':
        dispatch_log.replacement_fee_charged = amount
        dispatch_log.is_damage_reconciled = True
    
    dispatch_log.save()
    
    return income

def record_invoice_payment_income(invoice, amount, payment_method='cash', payment_date=None,
                                  recorded_by=None, reference_number='', notes=''):
    """Record income from an invoice payment."""
    if payment_date is None:
        payment_date = timezone.now()
    
    income = Income.objects.create(
        company=invoice.company,
        income_source='invoice_payment',
        invoice=invoice,
        customer=invoice.customer,
        amount=amount,
        payment_method=payment_method,
        payment_date=payment_date,
        base_rental_amount=invoice.subtotal,
        reference_number=reference_number,
        description=f"Payment for Invoice #{invoice.invoice_number}",
        notes=notes,
        recorded_by=recorded_by
    )
    
    # Update invoice amount_paid
    invoice.amount_paid += amount
    if invoice.amount_paid >= invoice.total_amount:
        invoice.status = 'paid'
    invoice.save()
    
    return income

def record_manual_income(company, customer, amount, description, payment_method='cash',
                        payment_date=None, recorded_by=None, reference_number='', notes=''):
    """Record a manual income entry (for miscellaneous income)."""
    if payment_date is None:
        payment_date = timezone.now()
    
    income = Income.objects.create(
        company=company,
        income_source='manual',
        customer=customer,
        amount=amount,
        payment_method=payment_method,
        payment_date=payment_date,
        base_rental_amount=amount,
        reference_number=reference_number,
        description=description,
        notes=notes,
        recorded_by=recorded_by
    )
    
    return income

# --- FUNCTION MANAGEMENT FUNCTIONS ---

def log_function_activity(function, activity_type, description, user=None):
    """
    Log an activity for a function.
    
    Args:
        function: Function instance
        activity_type: One of FunctionActivity.ACTIVITY_TYPE_CHOICES keys
        description: Description of the activity
        user: User who performed the activity (optional)
    """
    FunctionActivity.objects.create(
        company=function.company,
        function=function,
        activity_type=activity_type,
        description=description,
        created_by=user
    )

def dispatch_function_items(function, assignment_ids, user=None):
    """
    Dispatch items/assets to a function.
    
    Args:
        function: Function instance
        assignment_ids: List of FunctionItemAssignment IDs to dispatch
        user: User performing the dispatch
    """
    assignments = FunctionItemAssignment.objects.filter(
        id__in=assignment_ids,
        function=function,
        status='booked'
    )
    
    dispatched_items = []
    for assignment in assignments:
        assignment.status = 'dispatched'
        assignment.dispatched_at = timezone.now()
        assignment.dispatched_by = user
        assignment.save()
        
        dispatched_items.append(assignment.get_item_name())
        
        # Log activity
        log_function_activity(
            function,
            'item_dispatched',
            f"{assignment.get_item_name()} (x{assignment.quantity if assignment.item_type == 'item' else 1}) dispatched to function",
            user
        )
    
    return dispatched_items

def record_function_revenue(function, amount, payment_method='cash', payment_date=None, reference_number='', notes='', user=None):
    """
    Record revenue for a function and update income tracking.
    
    Args:
        function: Function instance
        amount: Revenue amount
        payment_method: Payment method (default: 'cash')
        payment_date: Payment date (default: now)
        reference_number: Reference number for payment
        notes: Additional notes
        user: User recording the revenue
    """
    if payment_date is None:
        payment_date = timezone.now().date()
    
    # Update function revenue
    function.total_revenue += Decimal(str(amount))
    function.revenue_paid = True
    if not function.revenue_paid_date:
        function.revenue_paid_date = timezone.now()
    function.save()
    
    # Record in income tracking
    Income.objects.create(
        company=function.company,
        income_source='function_fee',
        payment_method=payment_method,
        amount=Decimal(str(amount)),
        payment_date=payment_date,
        function=function,
        reference_number=reference_number,
        description=f"Revenue for function: {function.name}",
        notes=notes,
        recorded_by=user
    )
    
    # Log activity
    log_function_activity(
        function,
        'revenue_recorded',
        f"Revenue recorded: ${amount} via {payment_method}",
        user
    )
    
    return function

def check_upcoming_function_availability():
    """
    Check for upcoming functions (2 days in advance) and create alerts
    if assigned items/assets are not available.
    
    Returns:
        list: List of Alert objects created
    """
    from datetime import timedelta
    from .models import Function, FunctionItemAssignment, Alert
    
    alerts_created = []
    two_days_from_now = timezone.now().date() + timedelta(days=2)
    
    # Find functions happening in 2 days
    upcoming_functions = Function.objects.filter(
        date=two_days_from_now,
        status__in=['Scheduled', 'In Progress']
    )
    
    for function in upcoming_functions:
        # Get all item assignments for this function
        assignments = FunctionItemAssignment.objects.filter(
            function=function,
            status__in=['booked', 'dispatched']
        ).select_related('item', 'asset')
        
        unavailable_items = []
        
        for assignment in assignments:
            if assignment.item_type == 'item':
                # Check if enough stock is available
                if assignment.item.current_stock < assignment.quantity:
                    unavailable_items.append(
                        f"{assignment.item.name} (Need {assignment.quantity}, have {assignment.item.current_stock})"
                    )
            elif assignment.item_type == 'asset':
                # Check if asset is available
                if assignment.asset.status != 'Available':
                    unavailable_items.append(
                        f"{assignment.asset.name} (Status: {assignment.asset.status})"
                    )
        
        # Create alert if there are unavailable items
        if unavailable_items:
            message = (
                f"Function '{function.name}' on {function.date} may have availability issues:\n"
                + "\n".join(f"- {item}" for item in unavailable_items)
            )
            
            alert = Alert.objects.create(
                company=function.company,
                level='Warning',
                message=message
            )
            alerts_created.append(alert)
    
    return alerts_created

def create_payroll_expense(payroll_payment):
    """
    Automatically create an Expense entry when a payroll payment is marked as paid.
    This ensures salaries are tracked in the expense system.
    
    Args:
        payroll_payment: PayrollPayment instance that was just marked as paid
    
    Returns:
        Expense: The created expense instance
    """
    from django.contrib.auth.models import User
    
    # Create expense entry
    expense = Expense.objects.create(
        company=payroll_payment.company,
        expense_category='salaries',
        amount=payroll_payment.net_pay,  # Use net pay for expense amount
        payment_method=payroll_payment.payment_method,
        expense_date=payroll_payment.payment_date,
        vendor_name=f"Salary - {payroll_payment.employee.name}",
        invoice_number=payroll_payment.check_number or payroll_payment.transaction_reference or '',
        description=f"Salary payment for {payroll_payment.employee.name} - {payroll_payment.get_payment_method_display()}",
        notes=(
            f"Gross Pay: ${payroll_payment.gross_pay}\n"
            f"Tax Deduction: ${payroll_payment.tax_deduction}\n"
            f"Other Deductions: ${payroll_payment.other_deductions}\n"
            f"Net Pay: ${payroll_payment.net_pay}\n"
            f"Period: {payroll_payment.pay_period_start or 'N/A'} to {payroll_payment.pay_period_end or 'N/A'}\n"
            f"{payroll_payment.deduction_notes or ''}"
        ),
        reference_number=payroll_payment.transaction_reference or payroll_payment.check_number or '',
        recorded_by=payroll_payment.created_by
    )
    
    # Link the expense to the payroll payment
    payroll_payment.expense = expense
    payroll_payment.save(update_fields=['expense'])
    
    return expense
