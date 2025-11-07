"""
Availability calculation service for public booking system
Calculates real-time availability of items and assets
"""
from django.utils import timezone
from django.db.models import Sum, Q
from datetime import datetime, timedelta
from decimal import Decimal

# Always use absolute import to avoid issues when loaded via importlib
from rentals.models import (
    Item, SerializedAsset, Booking, BookingLineItem,
    RentalOrder, RentalLineItem, Function, FunctionItemAssignment, DispatchLog
)


def calculate_item_availability(item, start_date=None, end_date=None):
    """
    Calculate available quantity of an item for a given date range
    
    Args:
        item: Item instance
        start_date: Start date for availability check (default: today)
        end_date: End date for availability check (default: start_date + 1 day)
    
    Returns:
        dict with:
            - available: available quantity
            - total: total stock
            - reserved: reserved quantity
            - status: 'available', 'low_stock', 'out_of_stock'
    """
    if not start_date:
        start_date = timezone.now().date()
    if not end_date:
        end_date = start_date + timedelta(days=1)
    
    # Start with current stock
    total_stock = item.current_stock
    
    # Calculate reserved quantity from active bookings
    reserved_from_bookings = BookingLineItem.objects.filter(
        item=item,
        booking__status__in=['pending', 'confirmed'],
        booking__scheduled_pickup_date__lte=end_date,
        booking__scheduled_return_date__gte=start_date
    ).aggregate(
        total=Sum('quantity')
    )['total'] or 0
    
    # Calculate reserved quantity from active rental orders
    # A rental is active if: not finalized, not returned (actual_return_date is null)
    # and checkout date is before or during the requested period
    # and return date (if set) is after the start date
    reserved_from_rentals = RentalLineItem.objects.filter(
        item=item,
        order__is_finalized=False,
        order__actual_return_date__isnull=True,
        order__checkout_date__lte=end_date
    ).aggregate(
        total=Sum('quantity')
    )['total'] or 0
    
    # Calculate reserved quantity from active function assignments
    reserved_from_functions = FunctionItemAssignment.objects.filter(
        item=item,
        status__in=['booked', 'dispatched'],
        function__date__gte=start_date,
        function__date__lte=end_date
    ).aggregate(
        total=Sum('quantity')
    )['total'] or 0
    
    # Total reserved
    total_reserved = reserved_from_bookings + reserved_from_rentals + reserved_from_functions
    
    # Available quantity
    available = max(0, total_stock - total_reserved)
    
    # Determine status
    if available == 0:
        status = 'out_of_stock'
    elif available <= item.low_stock_threshold:
        status = 'low_stock'
    else:
        status = 'available'
    
    return {
        'available': available,
        'total': total_stock,
        'reserved': total_reserved,
        'status': status
    }


def calculate_asset_availability(asset, start_date=None, end_date=None):
    """
    Calculate availability of a serialized asset for a given date range
    
    Args:
        asset: SerializedAsset instance
        start_date: Start date for availability check
        end_date: End date for availability check
    
    Returns:
        dict with:
            - available: boolean
            - status: current status
            - reserved_by: what it's reserved by (booking/rental/function)
    """
    if not start_date:
        start_date = timezone.now().date()
    if not end_date:
        end_date = start_date + timedelta(days=1)
    
    # Check asset status
    if asset.status != 'Available':
        return {
            'available': False,
            'status': asset.status,
            'reserved_by': None
        }
    
    # Check if reserved by booking
    booking_reservation = BookingLineItem.objects.filter(
        asset=asset,
        booking__status__in=['pending', 'confirmed'],
        booking__scheduled_pickup_date__lte=end_date,
        booking__scheduled_return_date__gte=start_date
    ).first()
    
    if booking_reservation:
        return {
            'available': False,
            'status': 'reserved',
            'reserved_by': {
                'type': 'booking',
                'id': booking_reservation.booking.id,
                'number': booking_reservation.booking.booking_number
            }
        }
    
    # Check if reserved by rental/dispatch (assets are tracked via DispatchLog)
    # An asset is rented if: not returned (actual_return_date is null)
    # and expected return date overlaps with requested period
    dispatch_reservation = DispatchLog.objects.filter(
        asset=asset,
        actual_return_date__isnull=True,
        expected_return_date__gte=start_date,
        dispatch_date__date__lte=end_date
    ).first()

    if dispatch_reservation:
        return {
            'available': False,
            'status': 'rented',
            'reserved_by': {
                'type': 'rental',
                'id': dispatch_reservation.id,
                'customer': dispatch_reservation.customer.name if dispatch_reservation.customer else None
            }
        }
    
    # Check if reserved by function
    function_reservation = FunctionItemAssignment.objects.filter(
        asset=asset,
        status__in=['booked', 'dispatched'],
        function__date__gte=start_date,
        function__date__lte=end_date
    ).first()
    
    if function_reservation:
        return {
            'available': False,
            'status': 'reserved',
            'reserved_by': {
                'type': 'function',
                'id': function_reservation.function.id,
                'name': function_reservation.function.name
            }
        }
    
    return {
        'available': True,
        'status': 'available',
        'reserved_by': None
    }


def get_available_items_for_date_range(company, start_date, end_date, category=None):
    """
    Get all items available for a date range
    
    Args:
        company: Company instance
        start_date: Start date
        end_date: End date
        category: Optional category filter
    
    Returns:
        List of items with availability info
    """
    items = Item.objects.filter(company=company)
    if category:
        items = items.filter(category__iexact=category)
    
    result = []
    for item in items:
        availability = calculate_item_availability(item, start_date, end_date)
        if availability['available'] > 0:
            result.append({
                'item': item,
                'availability': availability
            })
    
    return result


def get_available_assets_for_date_range(company, start_date, end_date, asset_type=None):
    """
    Get all assets available for a date range
    
    Args:
        company: Company instance
        start_date: Start date
        end_date: End date
        asset_type: Optional asset type filter
    
    Returns:
        List of assets with availability info
    """
    assets = SerializedAsset.objects.filter(company=company, status='Available')
    if asset_type:
        assets = assets.filter(asset_type__iexact=asset_type)
    
    result = []
    for asset in assets:
        availability = calculate_asset_availability(asset, start_date, end_date)
        if availability['available']:
            result.append({
                'asset': asset,
                'availability': availability
            })
    
    return result

