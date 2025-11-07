"""
Booking Views - Handle booking creation, management, and conversion to rental orders
"""
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Sum, Prefetch
from django.core.paginator import Paginator
from django.utils import timezone
from django.urls import reverse
from decimal import Decimal, InvalidOperation
from datetime import date, timedelta

from ..models import (
    Booking, BookingLineItem, Company, Customer, Function,
    Item, SerializedAsset, RentalOrder
)
from ..forms import BookingForm, BookingLineItemForm
from ..services import convert_booking_to_rental_order
from .views import get_user_company


@login_required
def booking_list_view(request):
    """List all bookings with filtering and search"""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot view bookings: User not assigned to a company.")
        return redirect('home-dashboard')
    
    # Get filter parameters
    status_filter = request.GET.get('status', '')
    booking_type_filter = request.GET.get('type', '')
    search_query = request.GET.get('q', '')
    sort_by = request.GET.get('sort', '-scheduled_pickup_date')
    
    # Base query
    bookings = Booking.objects.filter(company=user_company).select_related(
        'customer', 'function', 'converted_rental_order'
    ).prefetch_related('line_items')
    
    # Apply filters
    if status_filter:
        bookings = bookings.filter(status=status_filter)
    
    if booking_type_filter:
        bookings = bookings.filter(booking_type=booking_type_filter)
    
    # Search
    if search_query:
        bookings = bookings.filter(
            Q(booking_number__icontains=search_query) |
            Q(customer__name__icontains=search_query) |
            Q(function__name__icontains=search_query)
        )
    
    # Sorting
    valid_sorts = {
        'scheduled_pickup_date': 'scheduled_pickup_date',
        '-scheduled_pickup_date': '-scheduled_pickup_date',
        'booking_date': 'booking_date',
        '-booking_date': '-booking_date',
        'status': 'status',
        '-status': '-status',
    }
    if sort_by in valid_sorts:
        bookings = bookings.order_by(valid_sorts[sort_by])
    else:
        bookings = bookings.order_by('-scheduled_pickup_date')
    
    # Pagination
    paginator = Paginator(bookings, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Calculate totals
    total_bookings = bookings.count()
    pending_bookings = bookings.filter(status='pending').count()
    confirmed_bookings = bookings.filter(status='confirmed').count()
    upcoming_bookings = bookings.filter(
        scheduled_pickup_date__gte=date.today(),
        status__in=['pending', 'confirmed']
    ).count()
    
    context = {
        'bookings': page_obj,
        'page_obj': page_obj,
        'status_filter': status_filter,
        'booking_type_filter': booking_type_filter,
        'search_query': search_query,
        'current_sort': sort_by,
        'total_bookings': total_bookings,
        'pending_bookings': pending_bookings,
        'confirmed_bookings': confirmed_bookings,
        'upcoming_bookings': upcoming_bookings,
        'status_choices': Booking.STATUS_CHOICES,
        'booking_type_choices': Booking.BOOKING_TYPE_CHOICES,
    }
    
    # Check if this is an HTMX request (for partial updates)
    if request.headers.get('HX-Request'):
        return render(request, 'rentals/partials/booking_table_rows.html', context)
    
    return render(request, 'rentals/booking_list.html', context)


@login_required
def create_booking_view(request):
    """Create a new booking"""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot create booking: User not assigned to a company.")
        return redirect('home-dashboard')
    
    if request.method == 'POST':
        form = BookingForm(request.POST, company=user_company)
        if form.is_valid():
            booking = form.save(commit=False)
            booking.company = user_company
            booking.created_by = request.user
            booking.currency = user_company.currency  # Store currency at time of creation
            
            # Calculate estimated total from line items in session
            # For now, we'll calculate it after line items are added
            booking.save()
            
            # Calculate total from line items if any exist
            if booking.line_items.exists():
                total = booking.line_items.aggregate(
                    total=Sum('estimated_line_total')
                )['total'] or Decimal('0.00')
                booking.estimated_total_cost = total
                booking.save()
            
            # For both function and customer bookings, reset deposit fields - they'll be set after items are added
            if booking.booking_type in ['function', 'customer']:
                booking.deposit_amount = Decimal('0.00')
                booking.deposit_paid = False
                booking.save()
            
            # Send notification
            try:
                from ..notification_service import notify_booking_created
                notify_booking_created(booking, user=request.user)
            except Exception as e:
                import logging
                logger = logging.getLogger('rentals')
                logger.error(f"Failed to send booking notification: {str(e)}", exc_info=True)
            
            messages.success(request, f"Booking {booking.booking_number} created successfully!")
            return redirect('booking-detail', booking_id=booking.id)
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{field}: {error}")
    else:
        # Check if function_id is provided in URL (from function selection)
        function_id = request.GET.get('function_id')
        selected_function = None
        
        if function_id:
            try:
                selected_function = Function.objects.get(pk=function_id, company=user_company)
            except Function.DoesNotExist:
                messages.warning(request, "Selected function not found.")
        
        # Pre-populate form with function if provided
        initial_data = {}
        if selected_function:
            initial_data = {
                'booking_type': 'function',
                'function': selected_function.id,
            }
        
        form = BookingForm(company=user_company, initial=initial_data)
    
    context = {
        'form': form,
        'selected_function': selected_function if 'selected_function' in locals() else None,
    }
    return render(request, 'rentals/create_booking.html', context)


@login_required
def booking_detail_view(request, booking_id):
    """View booking details and manage line items"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    booking = get_object_or_404(Booking, pk=booking_id, company=user_company)
    
    # Handle setting deposit amount for function and customer bookings
    if request.method == 'POST' and request.POST.get('action') == 'set_deposit':
        if booking.booking_type in ['function', 'customer'] and booking.line_items.exists():
            deposit_amount = request.POST.get('deposit_amount', '0')
            try:
                deposit_amount = Decimal(deposit_amount)
                if deposit_amount < 0:
                    messages.error(request, "Deposit amount cannot be negative.")
                else:
                    # Calculate estimated total
                    estimated_total = booking.line_items.aggregate(
                        total=Sum('estimated_line_total')
                    )['total'] or Decimal('0.00')
                    if deposit_amount > estimated_total:
                        messages.warning(request, f"Deposit amount (${deposit_amount:.2f}) exceeds estimated total (${estimated_total:.2f}). Setting to estimated total.")
                        deposit_amount = estimated_total
                    booking.deposit_amount = deposit_amount
                    booking.save()
                    messages.success(request, f"Deposit amount set to ${deposit_amount:.2f}.")
            except (ValueError, InvalidOperation):
                messages.error(request, "Invalid deposit amount.")
            return redirect('booking-detail', booking_id=booking.id)
    
    line_items = booking.line_items.all()
    
    # Calculate estimated total
    estimated_total = sum(item.estimated_line_total for item in line_items)
    if booking.estimated_total_cost != estimated_total:
        booking.estimated_total_cost = estimated_total
        booking.save(update_fields=['estimated_total_cost'])
    
    context = {
        'booking': booking,
        'line_items': line_items,
        'estimated_total': estimated_total,
        'balance_due': booking.balance_due,
        'can_convert': booking.status in ['pending', 'confirmed'] and line_items.exists(),
        'can_add_items': booking.status in ['pending', 'confirmed'],
    }
    
    return render(request, 'rentals/booking_detail.html', context)


@login_required
def add_booking_line_item_view(request, booking_id):
    """Add a line item to a booking"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    booking = get_object_or_404(Booking, pk=booking_id, company=user_company)
    
    # Handle AJAX search requests for items or assets (check this FIRST, before POST processing)
    if request.method == 'GET' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        search_type = request.GET.get('type')  # 'item' or 'asset'
        query = request.GET.get('q', '').strip()
        
        from django.http import JsonResponse
        results = []
        
        if search_type == 'item' and query:
            items = Item.objects.filter(
                company=user_company,
                name__icontains=query
            ).order_by('name')[:20]
            results = [{
                'id': item.id, 
                'name': item.name,
                'category': item.category,
                'daily_rate': str(item.daily_rental_rate),
                'stock': item.current_stock
            } for item in items]
        elif search_type == 'asset' and query:
            assets = SerializedAsset.objects.filter(
                company=user_company,
                status='Available',
            ).filter(
                Q(name__icontains=query) | Q(serial_number__icontains=query)
            ).order_by('name', 'serial_number')[:20]
            results = [{
                'id': asset.id,
                'name': asset.name,
                'serial_number': asset.serial_number,
                'daily_rate': str(asset.daily_rental_rate)
            } for asset in assets]
        
        return JsonResponse({'results': results})
    
    # Check if booking can be modified
    if booking.status not in ['pending', 'confirmed']:
        messages.error(request, "Cannot add items to a booking that is already converted or cancelled.")
        return redirect('booking-detail', booking_id=booking.id)
    
    if request.method == 'POST':
        form = BookingLineItemForm(request.POST, company=user_company, booking=booking)
        if form.is_valid():
            line_item = form.save(commit=False)
            line_item.booking = booking
            line_item.save()
            
            # Recalculate booking total
            total = booking.line_items.aggregate(
                total=Sum('estimated_line_total')
            )['total'] or Decimal('0.00')
            booking.estimated_total_cost = total
            booking.save()
            
            messages.success(request, f"Added {line_item.get_item_name()} to booking.")
            return redirect('booking-detail', booking_id=booking.id)
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{field}: {error}")
    else:
        form = BookingLineItemForm(company=user_company, booking=booking)
    
    # Calculate rental days for display
    calculated_rental_days = 1
    if booking.scheduled_pickup_date and booking.scheduled_return_date:
        pickup_date = booking.scheduled_pickup_date
        return_date = booking.scheduled_return_date
        calculated_rental_days = (return_date - pickup_date).days + 1  # +1 to include both pickup and return day
        if calculated_rental_days < 1:
            calculated_rental_days = 1
    
    context = {
        'booking': booking,
        'form': form,
        'calculated_rental_days': calculated_rental_days,
    }
    return render(request, 'rentals/add_booking_line_item.html', context)


@login_required
def remove_booking_line_item_view(request, booking_id, line_item_id):
    """Remove a line item from a booking"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    booking = get_object_or_404(Booking, pk=booking_id, company=user_company)
    line_item = get_object_or_404(BookingLineItem, pk=line_item_id, booking=booking)
    
    if booking.status not in ['pending', 'confirmed']:
        messages.error(request, "Cannot remove items from a booking that is already converted or cancelled.")
        return redirect('booking-detail', booking_id=booking.id)
    
    item_name = line_item.get_item_name()
    line_item.delete()
    
    # Recalculate booking total
    total = booking.line_items.aggregate(
        total=Sum('estimated_line_total')
    )['total'] or Decimal('0.00')
    booking.estimated_total_cost = total
    booking.save()
    
    messages.success(request, f"Removed {item_name} from booking.")
    return redirect('booking-detail', booking_id=booking.id)


@login_required
def convert_booking_view(request, booking_id):
    """Convert a booking to a rental order when customer picks up items"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    booking = get_object_or_404(Booking, pk=booking_id, company=user_company)
    
    if request.method == 'POST':
        # Convert booking to rental order
        result = convert_booking_to_rental_order(booking)
        
        if result['success']:
            messages.success(request, result['message'])
            # If we have a rental_order in the result, redirect to generate invoice PDF (inline preview)
            rental_order = result.get('rental_order')
            if rental_order:
                return redirect(f"{reverse('order-invoice', kwargs={'order_id': rental_order.id})}?preview=true")
            return redirect('order-list')
        else:
            messages.error(request, result['message'])
            return redirect('booking-detail', booking_id=booking.id)
    
    # GET request - show confirmation page
    context = {
        'booking': booking,
        'line_items': booking.line_items.all(),
        'estimated_total': booking.estimated_total_cost,
        'deposit_amount': booking.deposit_amount,
        'balance_due': booking.balance_due,
    }
    return render(request, 'rentals/convert_booking.html', context)


@login_required
def cancel_booking_view(request, booking_id):
    """Cancel a booking"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    booking = get_object_or_404(Booking, pk=booking_id, company=user_company)
    
    if booking.status == 'converted':
        messages.error(request, "Cannot cancel a booking that has already been converted to a rental order.")
        return redirect('booking-detail', booking_id=booking.id)
    
    if request.method == 'POST':
        booking.status = 'cancelled'
        booking.save()
        messages.success(request, f"Booking {booking.booking_number} has been cancelled.")
        return redirect('booking-list')
    
    context = {
        'booking': booking,
    }
    return render(request, 'rentals/cancel_booking.html', context)


@login_required
def mark_deposit_paid_view(request, booking_id):
    """Mark deposit as paid for a booking"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    booking = get_object_or_404(Booking, pk=booking_id, company=user_company)
    
    if request.method == 'POST':
        # Get payment details from form if provided
        payment_method = request.POST.get('payment_method', 'cash')
        payment_date_str = request.POST.get('payment_date', '')
        reference_number = request.POST.get('reference_number', '')
        notes = request.POST.get('notes', '')
        
        # Parse payment date
        payment_date = None
        if payment_date_str:
            try:
                from datetime import datetime
                payment_date = timezone.make_aware(datetime.strptime(payment_date_str, '%Y-%m-%d'))
            except ValueError:
                pass
        
        # Record income if deposit amount > 0
        if booking.deposit_amount > 0:
            from ..services import record_booking_deposit_income
            try:
                record_booking_deposit_income(
                    booking=booking,
                    amount=booking.deposit_amount,
                    payment_method=payment_method,
                    payment_date=payment_date,
                    recorded_by=request.user,
                    reference_number=reference_number,
                    notes=notes
                )
            except Exception as e:
                import logging
                logger = logging.getLogger('rentals')
                logger.error(f'Error recording booking deposit income: {str(e)}', exc_info=True)
                messages.warning(request, f"Deposit marked as paid, but income recording failed: {str(e)}")
        
        booking.deposit_paid = True
        booking.deposit_paid_date = payment_date or timezone.now()
        
        # Auto-confirm booking if deposit is paid
        if booking.status == 'pending':
            booking.status = 'confirmed'
        
        booking.save()
        messages.success(request, f"Deposit marked as paid for booking {booking.booking_number}.")
        return redirect('booking-detail', booking_id=booking.id)
    
    return redirect('booking-detail', booking_id=booking.id)

