"""
Global search views across all entities
"""
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.db.models import Q
from django.core.paginator import Paginator
from django.contrib import messages
from django.utils import timezone
from ..models import (
    Item, Customer, RentalOrder, Booking, SerializedAsset, Function,
    Expense, Income, PayrollPayment, Employee, Company, SavedFilter
)
from decimal import Decimal
from ..views.views import get_user_company


@login_required
def global_search_view(request):
    """Global search across all entities"""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot search: User not assigned to a company.")
        return redirect('home-dashboard')
    
    query = request.GET.get('q', '').strip()
    entity_type = request.GET.get('type', 'all')  # all, items, customers, orders, etc.
    page = request.GET.get('page', 1)
    
    # Smart keyword detection - if user types entity name, auto-filter to that type
    query_lower = query.lower().strip()
    if entity_type == 'all':
        if query_lower in ['booking', 'bookings']:
            entity_type = 'bookings'
        elif query_lower in ['customer', 'customers']:
            entity_type = 'customers'
        elif query_lower in ['order', 'orders', 'rental', 'rentals']:
            entity_type = 'orders'
        elif query_lower in ['item', 'items', 'inventory']:
            entity_type = 'items'
        elif query_lower in ['asset', 'assets']:
            entity_type = 'assets'
    
    results = {
        'query': query,
        'entity_type': entity_type,
        'items': [],
        'customers': [],
        'orders': [],
        'bookings': [],
        'assets': [],
        'functions': [],
        'expenses': [],
        'income': [],
        'payroll': [],
        'employees': [],
        'total_count': 0,
    }
    
    if query:
        # Search across all entities
        if entity_type == 'all' or entity_type == 'items':
            items = Item.objects.filter(
                company=user_company
            ).filter(
                Q(name__icontains=query) |
                Q(category__icontains=query)
            )[:10]
            results['items'] = list(items.values('id', 'name', 'category', 'current_stock'))
        
        if entity_type == 'all' or entity_type == 'customers':
            customers = Customer.objects.filter(
                company=user_company
            ).filter(
                Q(name__icontains=query) |
                Q(contact_info__icontains=query)
            )[:10]
            results['customers'] = [{
                'id': c.id,
                'name': c.name,
                'contact_info': c.contact_info,
            } for c in customers]
        
        if entity_type == 'all' or entity_type == 'orders':
            order_filters = Q(customer__name__icontains=query)
            if query.isdigit():
                try:
                    order_filters |= Q(id=int(query)) | Q(company_order_number=int(query))
                except ValueError:
                    pass
            
            orders = RentalOrder.objects.filter(
                company=user_company
            ).filter(order_filters).select_related('customer')[:10]
            results['orders'] = [{
                'id': o.id,
                'order_number': o.company_order_number,
                'customer_name': o.customer.name if o.customer else '',
                'checkout_date': o.checkout_date.strftime('%Y-%m-%d'),
            } for o in orders]
        
        if entity_type == 'all' or entity_type == 'bookings':
            # Special case: if query is "booking" or "bookings", show all bookings
            query_lower = query.lower().strip()
            if query_lower in ['booking', 'bookings']:
                bookings = Booking.objects.filter(
                    company=user_company
                ).select_related('customer', 'function').order_by('-created_at')[:10]
            else:
                booking_filters = Q(booking_number__icontains=query) | Q(customer__name__icontains=query) | Q(function__name__icontains=query) | Q(status__icontains=query)
                # Booking number might be numeric or string
                if query.isdigit():
                    try:
                        booking_filters |= Q(id=int(query))
                    except ValueError:
                        pass
                
                bookings = Booking.objects.filter(
                    company=user_company
                ).filter(booking_filters).select_related('customer', 'function')[:10]
            results['bookings'] = [{
                'id': b.id,
                'booking_number': b.booking_number,
                'customer_name': b.customer.name if b.customer else None,
                'function_name': b.function.name if b.function else None,
                'status': b.status,
            } for b in bookings]
        
        if entity_type == 'all' or entity_type == 'assets':
            assets = SerializedAsset.objects.filter(
                company=user_company
            ).filter(
                Q(name__icontains=query) |
                Q(serial_number__icontains=query) |
                Q(asset_type__icontains=query)
            )[:10]
            results['assets'] = [{
                'id': a.id,
                'name': a.name,
                'serial_number': a.serial_number,
                'status': a.status,
                'asset_type': a.asset_type,
            } for a in assets]
        
        if entity_type == 'all' or entity_type == 'functions':
            functions = Function.objects.filter(
                company=user_company
            ).filter(
                Q(name__icontains=query) |
                Q(location__icontains=query) |
                Q(client_name__icontains=query) |
                Q(client_contact__icontains=query)
            )[:10]
            results['functions'] = [{
                'id': f.id,
                'name': f.name,
                'location': f.location or '',
                'date': f.date.strftime('%Y-%m-%d') if f.date else None,
                'status': f.status,
            } for f in functions]
        
        if entity_type == 'all' or entity_type == 'expenses':
            expenses = Expense.objects.filter(
                company=user_company
            ).filter(
                Q(description__icontains=query) |
                Q(vendor_name__icontains=query) |
                Q(category__icontains=query)
            )[:10]
            results['expenses'] = [{
                'id': e.id,
                'description': e.description,
                'amount': float(e.amount),
                'category': e.category,
                'date': e.date.strftime('%Y-%m-%d') if e.date else None,
            } for e in expenses]
        
        if entity_type == 'all' or entity_type == 'income':
            income = Income.objects.filter(
                company=user_company
            ).filter(
                Q(description__icontains=query) |
                Q(customer__name__icontains=query)
            ).select_related('customer')[:10]
            results['income'] = [{
                'id': i.id,
                'description': i.description,
                'amount': float(i.amount),
                'customer_name': i.customer.name if i.customer else None,
                'date': i.payment_date.strftime('%Y-%m-%d') if i.payment_date else None,
            } for i in income]
        
        if entity_type == 'all' or entity_type == 'payroll':
            payroll = PayrollPayment.objects.filter(
                company=user_company
            ).filter(
                Q(employee__name__icontains=query) |
                Q(notes__icontains=query)
            ).select_related('employee')[:10]
            results['payroll'] = [{
                'id': p.id,
                'employee_name': p.employee.name if p.employee else '',
                'net_pay': float(p.net_pay),
                'payment_date': p.payment_date.strftime('%Y-%m-%d') if p.payment_date else None,
            } for p in payroll]
        
        if entity_type == 'all' or entity_type == 'employees':
            employees = Employee.objects.filter(
                company=user_company
            ).filter(
                Q(name__icontains=query) |
                Q(role__icontains=query)
            )[:10]
            results['employees'] = [{
                'id': e.id,
                'name': e.name,
                'role': e.role or '',
            } for e in employees]
        
        # Calculate total count
        results['total_count'] = (
            len(results['items']) + len(results['customers']) + len(results['orders']) +
            len(results['bookings']) + len(results['assets']) + len(results['functions']) +
            len(results['expenses']) + len(results['income']) + len(results['payroll']) +
            len(results['employees'])
        )
    
    # Get saved filters
    saved_filters = SavedFilter.objects.filter(user=request.user, company=user_company)
    
    context = {
        'results': results,
        'saved_filters': saved_filters,
        'entity_types': SavedFilter.FILTER_TYPES,
    }
    
    return render(request, 'rentals/search_results.html', context)


@login_required
def quick_search_view(request):
    """Quick search API for autocomplete/dropdown"""
    try:
        user_company = get_user_company(request)
        if not user_company:
            return JsonResponse({'results': []})
        
        query = request.GET.get('q', '').strip()
        limit = int(request.GET.get('limit', 5))
        
        if not query or len(query) < 2:
            return JsonResponse({'results': []})
        
        # Debug logging
        import logging
        logger = logging.getLogger('rentals')
        logger.info(f"Quick search: query='{query}', company={user_company.id if user_company else None}")
        
        results = []
        
        # Check for keyword matches first (bookings, customers, etc.)
        query_lower = query.lower().strip()
        
        # Bookings keyword check - if user types "booking" or "bookings", show all bookings
        if query_lower in ['booking', 'bookings']:
            try:
                bookings = Booking.objects.filter(
                    company=user_company
                ).select_related('customer', 'function').order_by('-created_at')[:limit]
                logger.info(f"Keyword 'bookings' found {bookings.count()} bookings")
                for booking in bookings:
                    subtitle = ''
                    if booking.customer:
                        subtitle = booking.customer.name
                    elif booking.function:
                        subtitle = booking.function.name
                    
                    results.append({
                        'type': 'booking',
                        'id': booking.id,
                        'title': f"Booking {booking.booking_number}",
                        'subtitle': subtitle,
                        'url': f'/bookings/{booking.id}/',
                        'icon': 'fas fa-calendar-check'
                    })
                # Early return if we found bookings for keyword search
                if results:
                    logger.info(f"Returning {len(results)} booking results for keyword search")
                    return JsonResponse({'results': results})
            except Exception as e:
                logger.error(f"Error searching bookings (keyword): {str(e)}", exc_info=True)
        
        # Quick search across key entities
        try:
            # Items
            items = Item.objects.filter(
                company=user_company,
                name__icontains=query
            )[:limit]
            for item in items:
                results.append({
                    'type': 'item',
                    'id': item.id,
                    'title': item.name,
                    'subtitle': f"Stock: {item.current_stock}",
                    'url': f'/items/{item.id}/',
                    'icon': 'fas fa-box'
                })
        except Exception as e:
            import logging
            logger = logging.getLogger('rentals')
            logger.error(f"Error searching items: {str(e)}", exc_info=True)
        
        try:
            # Customers - search by name or contact_info
            customers = Customer.objects.filter(
                company=user_company
            ).filter(
                Q(name__icontains=query) |
                Q(contact_info__icontains=query)
            )[:limit]
            for customer in customers:
                results.append({
                    'type': 'customer',
                    'id': customer.id,
                    'title': customer.name,
                    'subtitle': customer.contact_info[:50] if customer.contact_info else '',
                    'url': f'/customers/{customer.id}/',
                    'icon': 'fas fa-user'
                })
        except Exception as e:
            import logging
            logger = logging.getLogger('rentals')
            logger.error(f"Error searching customers: {str(e)}", exc_info=True)
        
        try:
            # Orders - Check if query is numeric for ID search
            order_filters = Q(customer__name__icontains=query)
            if query.isdigit():
                order_filters |= Q(id=int(query)) | Q(company_order_number=int(query))
            
            orders = RentalOrder.objects.filter(
                company=user_company
            ).filter(order_filters).select_related('customer')[:limit]
            for order in orders:
                results.append({
                    'type': 'order',
                    'id': order.id,
                    'title': f"Order #{order.company_order_number}",
                    'subtitle': order.customer.name if order.customer else '',
                    'url': f'/rental-orders/{order.id}/',
                    'icon': 'fas fa-shopping-cart'
                })
        except Exception as e:
            import logging
            logger = logging.getLogger('rentals')
            logger.error(f"Error searching orders: {str(e)}", exc_info=True)
        
        # Bookings search - check keyword first
        query_lower = query.lower().strip()
        if query_lower not in ['booking', 'bookings']:
            # Only search bookings if not already done in keyword check above
            try:
                # Debug: Check if bookings exist
                all_bookings_count = Booking.objects.filter(company=user_company).count()
                logger.info(f"Total bookings for company {user_company.id}: {all_bookings_count}")
                
                booking_filters = Q(booking_number__icontains=query) | Q(customer__name__icontains=query) | Q(function__name__icontains=query) | Q(status__icontains=query)
                if query.isdigit():
                    try:
                        booking_filters |= Q(id=int(query))
                    except ValueError:
                        pass
                
                bookings = Booking.objects.filter(
                    company=user_company
                ).filter(booking_filters).select_related('customer', 'function')[:limit]
                logger.info(f"Found {bookings.count()} bookings for filter search: {query}")
                
                for booking in bookings:
                    subtitle = ''
                    if booking.customer:
                        subtitle = booking.customer.name
                    elif booking.function:
                        subtitle = booking.function.name
                    
                    results.append({
                        'type': 'booking',
                        'id': booking.id,
                        'title': f"Booking {booking.booking_number}",
                        'subtitle': subtitle,
                        'url': f'/bookings/{booking.id}/',
                        'icon': 'fas fa-calendar-check'
                    })
            except Exception as e:
                logger.error(f"Error searching bookings: {str(e)}", exc_info=True)
        
        # Log final results
        logger.info(f"Quick search returning {len(results)} total results")
        return JsonResponse({'results': results[:limit * 4]})
    
    except Exception as e:
        import logging
        logger = logging.getLogger('rentals')
        logger.error(f"Error in quick_search_view: {str(e)}", exc_info=True)
        import traceback
        logger.error(traceback.format_exc())
        return JsonResponse({'error': str(e), 'results': []}, status=500)


@login_required
def save_filter_view(request):
    """Save a search filter"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid method'}, status=400)
    
    user_company = get_user_company(request)
    if not user_company:
        return JsonResponse({'error': 'User not assigned to a company'}, status=403)
    
    import json
    try:
        data = json.loads(request.body)
        name = data.get('name')
        filter_type = data.get('filter_type', 'global')
        search_params = data.get('search_params', {})
        is_default = data.get('is_default', False)
        
        if not name:
            return JsonResponse({'error': 'Name is required'}, status=400)
        
        # If setting as default, unset other defaults
        if is_default:
            SavedFilter.objects.filter(
                user=request.user,
                company=user_company,
                filter_type=filter_type
            ).update(is_default=False)
        
        saved_filter, created = SavedFilter.objects.update_or_create(
            user=request.user,
            company=user_company,
            name=name,
            filter_type=filter_type,
            defaults={
                'search_params': search_params,
                'is_default': is_default,
            }
        )
        
        return JsonResponse({
            'success': True,
            'created': created,
            'id': saved_filter.id,
            'message': 'Filter saved successfully'
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)


@login_required
def delete_filter_view(request, filter_id):
    """Delete a saved filter"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid method'}, status=400)
    
    user_company = get_user_company(request)
    if not user_company:
        return JsonResponse({'error': 'User not assigned to a company'}, status=403)
    
    saved_filter = get_object_or_404(
        SavedFilter,
        id=filter_id,
        user=request.user,
        company=user_company
    )
    
    saved_filter.delete()
    
    return JsonResponse({'success': True, 'message': 'Filter deleted successfully'})


@login_required
def apply_filter_view(request, filter_id):
    """Apply a saved filter and redirect to search"""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot apply filter: User not assigned to a company.")
        return redirect('home-dashboard')
    
    saved_filter = get_object_or_404(
        SavedFilter,
        id=filter_id,
        user=request.user,
        company=user_company
    )
    
    # Build search URL from saved params
    params = saved_filter.search_params
    query = params.get('q', '')
    entity_type = params.get('type', 'all')
    
    # Redirect to search with parameters
    return redirect(f'/search/?q={query}&type={entity_type}')

