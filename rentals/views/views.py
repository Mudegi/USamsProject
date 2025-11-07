# rentals/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
from django.http import HttpResponse, Http404
from django.db.models import Q, Prefetch, Case, When
from django.core.paginator import Paginator
from django.contrib.auth.decorators import login_required # For function views
from django.contrib.auth.mixins import LoginRequiredMixin # For class-based views (SignUpView uses it implicitly)
from django.urls import reverse_lazy, reverse
from django.views import generic
from django.contrib.auth.forms import UserCreationForm
from django.contrib import messages
from decimal import Decimal
from datetime import datetime, date, timedelta
from django.db.models import Count, Q
from django.utils import timezone
import json
import time
from django.core.serializers.json import DjangoJSONEncoder
from ..models import SubscriptionPlan
from django.contrib.auth import login
import pandas as pd
import io
import csv
from openpyxl import Workbook
from openpyxl.styles import Font
from ..models import Item
from django.contrib.auth.decorators import permission_required, user_passes_test
from django.contrib.auth.models import Group, Permission, User
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from ..models import EmailVerificationToken
from ..forms import (
    UserProfileForm, CustomerForm, ItemForm, SerializedAssetForm, ContactForm
)


# Model Imports (Ensure all needed models are here)
from ..models import (
    Customer, Item, Employee, Assignment, SerializedAsset,
    DispatchLog, Alert, Reconciliation, Site, Consumable,
    ConsumableLog, LegacyTransaction, RentalOrder, RentalLineItem,
    Company, UserProfile, Function, FunctionRole, FunctionAssignment, FunctionIssue,
    SiteAssignment, CompanyRole, Supplier, PurchaseOrder, PurchaseOrderLineItem,
    RentalInvoice, InvoiceLineItem, FunctionItemAssignment, Booking,
)

# Service Function Imports
from ..services import (
    process_rental_return, calculate_labor_cost,
    calculate_internal_labor_cost, dispatch_asset, return_asset,
    calculate_and_save_rental_fee
)

# PDF Generation Imports
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from PIL import Image as PILImage
import os

# --- Authentication Views ---

@login_required
def user_profile_view(request):
    user_company = get_user_company(request)
    
    if request.method == 'POST':
        # Check if this is a logo upload (separate form) or user info update
        if 'logo' in request.FILES:
            # Handle company logo upload
            if user_company:
                logo_file = request.FILES['logo']
                # Validate file type
                if logo_file.content_type.startswith('image/'):
                    user_company.logo = logo_file
                    user_company.save()
        else:
            # Update user information
            user = request.user
            user.first_name = request.POST.get('first_name', '').strip()
            user.last_name = request.POST.get('last_name', '').strip()
            user.email = request.POST.get('email', '').strip()
            
            try:
                user.full_clean()  # Validate the model
                user.save()
            except ValidationError:
                pass
        
        return redirect('user-profile')
    
    # Clear all messages when viewing profile page
    storage = messages.get_messages(request)
    for message in storage:
        pass  # Consume all messages
    
    context = {
        'user_company': user_company,
    }
    return render(request, 'rentals/user_profile.html', context)

class SignUpView(generic.CreateView):
    form_class = UserCreationForm
    success_url = reverse_lazy('select-plan') # Still go to plan selection after login
    template_name = 'registration/signup.html'

    # --- NEW METHOD TO AUTO-LOGIN ---
    def form_valid(self, form):
        # This method runs when the form is successfully validated
        response = super().form_valid(form) # Creates the user
        user = self.object  # The new User instance
        
        # Send verification email
        try:
            send_verification_email(user)
            messages.success(
                self.request, 
                'Account created successfully. Please check your email to verify your account.'
            )
        except Exception as e:
            messages.error(
                self.request,
                'Account created, but we could not send the verification email. Please try resending it later.'
            )
        
        # Log the new user in
        login(self.request, user)
        return response

# --- Helper Function to Get Company (Optional but cleans up code) ---
# In rentals/views.py

def is_company_admin_or_superuser(user):
    """Checks if user is superuser or is a company admin (first user of company or in Company Admin group)."""
    if user.is_superuser:
        return True
    
    # Check if user is in Company Admin group
    if user.groups.filter(name='Company Admin').exists():
        return True
    
    # Check if user is the first/owner of their company (by creation date)
    try:
        if hasattr(user, 'profile') and user.profile.company:
            company = user.profile.company
            # Get the first user (by date_joined) for this company
            first_user = User.objects.filter(profile__company=company).order_by('date_joined').first()
            if first_user and first_user.id == user.id:
                return True
    except:
        pass
    
    return False


@login_required
@user_passes_test(is_company_admin_or_superuser) # Protect the view
def manage_company_users_view(request):
    """Lists users belonging to the admin's company."""
    user_company = get_user_company(request)
    if not user_company: 
        messages.error(request, "You must belong to a company to manage users.")
        return redirect('home-dashboard')

    # Get User objects whose profile is linked to the admin's company
    company_users = User.objects.filter(profile__company=user_company).prefetch_related('groups')

    context = {
        'company_users': company_users
    }
    return render(request, 'rentals/manage_company_users.html', context)

@login_required
@user_passes_test(is_company_admin_or_superuser)
def add_company_user_view(request):
    """Allow company admins to add new users to their company."""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "You must belong to a company to add users.")
        return redirect('home-dashboard')
    
    # Check subscription limits (but allow the form to be shown)
    can_add = user_company.can_add_users(1)
    if not can_add:
        # Show warning but don't block - allow company admins to see the form
        # They might be on trial or have special circumstances
        messages.warning(request, "Warning: You may have reached the maximum number of users for your subscription plan. If you have an active subscription or trial, you can still proceed.")
    
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        first_name = request.POST.get('first_name', '')
        last_name = request.POST.get('last_name', '')
        password1 = request.POST.get('password1')
        password2 = request.POST.get('password2')
        
        # Validate required fields
        if not username or not email or not password1 or not password2:
            messages.error(request, "All fields are required.")
        elif password1 != password2:
            messages.error(request, "Passwords do not match.")
        elif User.objects.filter(username=username).exists():
            messages.error(request, "Username already exists. Please choose a different username.")
        elif User.objects.filter(email=email).exists():
            messages.error(request, "Email already exists. Please use a different email.")
        else:
            try:
                # Create the new user
                new_user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password1,
                    first_name=first_name,
                    last_name=last_name
                )
                
                # Create user profile and link to company
                profile, created = UserProfile.objects.get_or_create(user=new_user)
                profile.company = user_company
                profile.email_verified = False  # New user needs to verify email
                profile.save()
                
                # Send verification email
                try:
                    send_verification_email(new_user, request)
                    messages.success(request, f"User '{username}' has been added to your company. A verification email has been sent.")
                except Exception as e:
                    messages.warning(request, f"User '{username}' has been added, but we could not send the verification email.")
                
                return redirect('manage-company-users')
            except Exception as e:
                messages.error(request, f"Error creating user: {str(e)}")
    
    # Pass can_add status to template for conditional display
    context = {
        'can_add_users': can_add,
        'user_company': user_company
    }
    return render(request, 'rentals/add_company_user.html', context)

def is_superuser(user):
    """Checks if a user has superuser status."""
    return user.is_authenticated and user.is_superuser

def get_user_company(request):
    """Helper to safely get the user's company."""
    # Ensure user is authenticated before accessing profile
    if not request.user.is_authenticated:
        return None 
    try:
        # Access profile directly and return company if it exists
        return request.user.profile.company 
    except UserProfile.DoesNotExist:
        # If profile somehow doesn't exist, create it and return None for now
        UserProfile.objects.create(user=request.user)
        return None
    except AttributeError: 
         # Handle cases where request.user might not have 'profile' yet
         # This might happen right after signup before signals fully run? Less likely now.
         return None

def generate_invoice_number(company, invoice_type='rental_order'):
    """Generate a unique invoice number for a company"""
    prefix = 'RO-INV-' if invoice_type == 'rental_order' else 'DISP-INV-'
    
    # Get the last invoice number for this company and type
    last_invoice = RentalInvoice.objects.filter(
        company=company,
        invoice_type=invoice_type,
        invoice_number__startswith=prefix
    ).order_by('-invoice_number').first()
    
    if last_invoice:
        # Extract the number part and increment
        try:
            last_num = int(last_invoice.invoice_number.replace(prefix, ''))
            next_num = last_num + 1
        except ValueError:
            next_num = 1
    else:
        next_num = 1
    
    # Format with leading zeros (e.g., RO-INV-00001)
    invoice_number = f"{prefix}{next_num:05d}"
    
    # Ensure it's unique (handle race conditions)
    while RentalInvoice.objects.filter(invoice_number=invoice_number).exists():
        next_num += 1
        invoice_number = f"{prefix}{next_num:05d}"
    
    return invoice_number

# --- Core Dashboard ---

@login_required
def home_dashboard_view(request):
    user_company = get_user_company(request) # Use the helper

    # --- Check if company exists HERE ---
    if not user_company:
        messages.info(request, "Please create your company profile to continue.")
        return redirect('create-company') # Redirect ONLY if no company

    # --- If company exists, proceed to load dashboard data ---
    active_alerts_count = Alert.objects.filter(company=user_company, is_resolved=False).count()
    assets_rented_count = SerializedAsset.objects.filter(company=user_company, status='Rented').count()
    assets_in_maintenance_count = SerializedAsset.objects.filter(company=user_company, status='Maintenance').count()
    customers_on_watchlist = Customer.objects.filter(company=user_company, is_on_watch_list=True)

    context = {
        'active_alerts_count': active_alerts_count,
        'assets_rented_count': assets_rented_count,
        'assets_in_maintenance_count': assets_in_maintenance_count,
        'customers_on_watchlist': customers_on_watchlist,
    }
    return render(request, 'rentals/home_dashboard.html', context)

@login_required
def rental_order_list_view(request):
    """Displays a list of RentalOrders with search, sort, pagination."""
    user_company = get_user_company(request)
    search_query = request.GET.get('q', '') # Define early
    sort_by = request.GET.get('sort', '-checkout_date') # Default sort newest first
    orders = RentalOrder.objects.none() # Default empty
    order_list = RentalOrder.objects.none() # Default empty
    page_number = request.GET.get('page') # Define early

    if user_company:
        base_query = RentalOrder.objects.filter(company=user_company)

        # --- Sorting Logic ---
        valid_sort_fields = ['id', 'customer__name', 'checkout_date', 'expected_return_date', 'is_finalized']
        # Handle company_order_number sorting separately since it's a property
        if sort_by in ['company_order_number', '-company_order_number']:
            sort_by = 'id' if sort_by == 'company_order_number' else '-id'
        # Basic security check on sort_by parameter
        sort_field_name = sort_by.strip('-') # Get field name without '-' prefix
        if sort_field_name not in valid_sort_fields:
            sort_by = '-checkout_date' # Fallback to default if invalid
        # --- End Sorting Logic ---

        if search_query:
            # Add search logic (e.g., search by customer name or order ID)
            try:
                # Check if search query is a number for ID search
                order_id_query = int(search_query)
                order_list = base_query.filter(
                    Q(customer__name__icontains=search_query) |
                    Q(id=order_id_query) # Search by exact ID
                ).order_by(sort_by) # Apply sort
            except ValueError:
                 # If search query is not a number, search only by customer name
                 order_list = base_query.filter(
                    Q(customer__name__icontains=search_query)
                ).order_by(sort_by) # Apply sort
        else:
            order_list = base_query.order_by(sort_by) # Apply sort

        # --- Pagination Logic ---
        paginator = Paginator(order_list, 10) # 10 orders per page
        orders = paginator.get_page(page_number)
        # --- End Pagination Logic ---

    # Context defined here, always available
    context = {
        'orders': orders,
        'search_query': search_query,
        'current_sort': sort_by,
    }
    if 'HX-Request' in request.headers:
        return render(request, 'rentals/partials/rental_order_table_rows.html', context)
    return render(request, 'rentals/rental_order_list.html', context)

@login_required
def create_rental_order_view(request):
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot create order: User not assigned to a company.")
        return redirect('home-dashboard')

    if request.method == 'POST':
        customer_id = request.POST.get('customer')
        expected_return_date_str = request.POST.get('expected_return_date')
        
        # Ensure customer belongs to the user's company
        customer = get_object_or_404(Customer, pk=customer_id, company=user_company) 
        expected_return_date_obj = datetime.strptime(expected_return_date_str, '%Y-%m-%d').date()

        # Store order info in session instead of creating order
        request.session['pending_order'] = {
            'customer_id': customer.id,
            'expected_return_date': expected_return_date_str
        }
        
        # Create a temporary order ID for the URL
        temp_order_id = f"temp_{int(time.time())}"
        request.session['temp_order_id'] = temp_order_id
        
        return redirect('add-items-to-order', order_id=temp_order_id)

    context = {'customers': Customer.objects.filter(company=user_company)} # Show only company's customers
    return render(request, 'rentals/create_rental_order.html', context)

@login_required
def add_items_to_order_view(request, order_id):
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot create order: User not assigned to a company.")
        return redirect('home-dashboard')

    # Check if this is a temporary order from session
    is_temp_order = str(order_id).startswith('temp_')
    pending_order = request.session.get('pending_order')
    temp_order_id = request.session.get('temp_order_id')

    if is_temp_order:
        if not pending_order or temp_order_id != order_id:
            messages.error(request, "Invalid order session. Please start over.")
            return redirect('create-rental-order')
        
        # Get customer for display
        customer = get_object_or_404(Customer, pk=pending_order['customer_id'], company=user_company)
        expected_return_date = pending_order['expected_return_date']
        
        # Create a dummy order object for the template
        order = type('DummyOrder', (), {
            'id': temp_order_id,
            'customer': customer,
            'expected_return_date': expected_return_date
        })
        
        # Get line items from session
        line_items = request.session.get('pending_line_items', [])
    else:
        # Real order from database
        order = get_object_or_404(RentalOrder, pk=order_id, company=user_company)
        line_items = order.line_items.all()
    
    if request.method == 'POST':
        item_id = request.POST.get('item')
        quantity_str = request.POST.get('quantity')
        
        if item_id and quantity_str:
            # Ensure the item belongs to the user's company
            item = get_object_or_404(Item, pk=item_id, company=user_company)
            quantity = int(quantity_str)

            if item.current_stock >= quantity:
                if is_temp_order:
                    # Store line item in session
                    line_items = request.session.get('pending_line_items', [])
                    line_items.append({
                        'item_id': item.id,
                        'item_name': item.name,
                        'quantity': quantity,
                        'daily_rate': float(item.daily_rental_rate)
                    })
                    request.session['pending_line_items'] = line_items
                else:
                    # Create line item in database
                    RentalLineItem.objects.create(
                        order=order,
                        item=item,
                        quantity=quantity,
                        daily_rate_at_time_of_rental=item.daily_rental_rate
                    )
                    item.current_stock -= quantity
                    item.save()
                
                messages.success(request, f"Added {quantity} x {item.name}.")
            else:
                messages.error(request, f"Not enough stock for {item.name}.")
            return redirect('add-items-to-order', order_id=order_id)

    # Convert session line items to a format similar to the template's expectations
    if is_temp_order:
        class DummyLineItem:
            def __init__(self, data):
                self.quantity = data['quantity']
                self.item_id = data['item_id']  # Add item_id directly to the line item
                self.item = type('DummyItem', (), {
                    'name': data['item_name'],
                    'id': data['item_id']
                })()
                self.daily_rate_at_time_of_rental = data['daily_rate']

        line_items = [DummyLineItem(item) for item in request.session.get('pending_line_items', [])]
    else:
        line_items = order.line_items.all()

    context = {
        'order': order,
        'line_items': line_items,
        'items': Item.objects.filter(company=user_company), # Show only company's items
    }
    return render(request, 'rentals/add_items_to_order.html', context)

@login_required
def finalize_order_view(request, order_id):
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Cannot finalize order: User not assigned to a company.")
        return redirect('home-dashboard')

    # Check if this is a temporary order from session
    is_temp_order = str(order_id).startswith('temp_')
    pending_order = request.session.get('pending_order')
    temp_order_id = request.session.get('temp_order_id')
    pending_line_items = request.session.get('pending_line_items', [])

    if is_temp_order:
        if not pending_order or temp_order_id != order_id:
            messages.error(request, "Invalid order session. Please start over.")
            return redirect('create-rental-order')
        
        if not pending_line_items:
            messages.error(request, "Cannot finalize order: No items have been added.")
            return redirect('add-items-to-order', order_id=order_id)

        # Create the actual order
        customer = get_object_or_404(Customer, pk=pending_order['customer_id'], company=user_company)
        expected_return_date_obj = datetime.strptime(pending_order['expected_return_date'], '%Y-%m-%d').date()
        
        order = RentalOrder.objects.create(
            company=user_company,
            customer=customer,
            expected_return_date=expected_return_date_obj,
            is_finalized=True,
            currency=user_company.currency,  # Store currency at time of creation
        )

        # Create line items and update stock
        for line_item in pending_line_items:
            item = get_object_or_404(Item, pk=line_item['item_id'], company=user_company)
            if item.current_stock >= line_item['quantity']:
                RentalLineItem.objects.create(
                    order=order,
                    item=item,
                    quantity=line_item['quantity'],
                    daily_rate_at_time_of_rental=line_item['daily_rate']
                )
                item.current_stock -= line_item['quantity']
                item.save()

        # Clear session data
        request.session.pop('pending_order', None)
        request.session.pop('temp_order_id', None)
        request.session.pop('pending_line_items', None)

    else:
        # Real order from database
        order = get_object_or_404(RentalOrder, pk=order_id, company=user_company)
        if not order.is_finalized:
            if not order.line_items.exists():
                messages.error(request, "Cannot finalize order: No items have been added.")
                return redirect('add-items-to-order', order_id=order_id)
            order.is_finalized = True
            order.save()

    messages.success(request, f"Order #{order.id} has been finalized.")
    return redirect('order-list')

@login_required
def edit_order_item_quantity_view(request, order_id, item_id):
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "User not assigned to a company.")
        return redirect('home-dashboard')

    # Check if this is a temporary order from session
    is_temp_order = str(order_id).startswith('temp_')
    temp_order_id = request.session.get('temp_order_id')

    if request.method == 'POST':
        new_quantity = int(request.POST.get('quantity', 0))
        if new_quantity < 1:
            messages.error(request, "Quantity must be at least 1.")
            return redirect('add-items-to-order', order_id=order_id)

        if is_temp_order and temp_order_id == order_id:
            # Update quantity in session
            line_items = request.session.get('pending_line_items', [])
            for item in line_items:
                if item['item_id'] == item_id:
                    item['quantity'] = new_quantity
                    break
            request.session['pending_line_items'] = line_items
            messages.success(request, "Quantity updated successfully.")
        else:
            # Update quantity in database
            order = get_object_or_404(RentalOrder, pk=order_id, company=user_company)
            if not order.is_finalized:
                line_item = get_object_or_404(RentalLineItem, order=order, item_id=item_id)
                
                # Calculate quantity difference
                quantity_diff = new_quantity - line_item.quantity
                item = line_item.item
                
                if quantity_diff > 0 and item.current_stock >= quantity_diff:
                    # Increasing quantity
                    item.current_stock -= quantity_diff
                    item.save()
                    line_item.quantity = new_quantity
                    line_item.save()
                    messages.success(request, "Quantity updated successfully.")
                elif quantity_diff < 0:
                    # Decreasing quantity
                    item.current_stock -= quantity_diff  # Note: subtracting a negative = adding
                    item.save()
                    line_item.quantity = new_quantity
                    line_item.save()
                    messages.success(request, "Quantity updated successfully.")
                else:
                    messages.error(request, "Not enough stock available.")
            else:
                messages.error(request, "Cannot modify a finalized order.")

    return redirect('add-items-to-order', order_id=order_id)

@login_required
def remove_order_item_view(request, order_id, item_id):
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "User not assigned to a company.")
        return redirect('home-dashboard')

    # Check if this is a temporary order from session
    is_temp_order = str(order_id).startswith('temp_')
    temp_order_id = request.session.get('temp_order_id')

    if is_temp_order and temp_order_id == order_id:
        # Remove item from session
        line_items = request.session.get('pending_line_items', [])
        line_items = [item for item in line_items if item['item_id'] != item_id]
        request.session['pending_line_items'] = line_items
        messages.success(request, "Item removed successfully.")
    else:
        # Remove item from database
        order = get_object_or_404(RentalOrder, pk=order_id, company=user_company)
        if not order.is_finalized:
            line_item = get_object_or_404(RentalLineItem, order=order, item_id=item_id)
            # Return stock
            item = line_item.item
            item.current_stock += line_item.quantity
            item.save()
            # Delete line item
            line_item.delete()
            messages.success(request, "Item removed successfully.")
        else:
            messages.error(request, "Cannot modify a finalized order.")

    return redirect('add-items-to-order', order_id=order_id)

@login_required
def cancel_order_view(request, order_id):
    # Check if this is a temporary order from session
    is_temp_order = str(order_id).startswith('temp_')
    temp_order_id = request.session.get('temp_order_id')

    if is_temp_order and temp_order_id == order_id:
        # Clear all session data related to the order
        request.session.pop('pending_order', None)
        request.session.pop('temp_order_id', None)
        request.session.pop('pending_line_items', None)
        messages.info(request, "Order has been cancelled.")
    else:
        # For real orders, check if it can be cancelled
        user_company = get_user_company(request)
        order = get_object_or_404(RentalOrder, pk=order_id, company=user_company)
        if not order.is_finalized:
            # Delete the order and its line items if it's not finalized
            # Line items will be deleted automatically due to CASCADE
            order.delete()
            messages.info(request, f"Order #{order_id} has been cancelled.")
        else:
            messages.error(request, "Cannot cancel a finalized order.")
    
    return redirect('order-list')

@login_required
def return_order_items_view(request, order_id):
    user_company = get_user_company(request)
    order = get_object_or_404(RentalOrder, pk=order_id, company=user_company)
    line_items = order.line_items.all() # These implicitly belong to the company via the order

    if request.method == 'POST':
        # ... (keep the existing logic for calculating fees, updating stock, watchlist, alerts)
        # Crucially, ensure any Alerts created are linked to the company
        # Example modification for Alert creation:
        # Alert.objects.create(company=user_company, level='Warning', message=...)
        
        # --- Start of existing return logic (abbreviated) ---
        actual_return_date_str = request.POST.get('actual_return_date')
        actual_return_date = date.fromisoformat(actual_return_date_str)
        order.actual_return_date = actual_return_date 
        total_replacement_fee = Decimal('0.00')
        total_late_fee = Decimal('0.00')
        reasons_for_watchlist = []
        needs_reconciliation = False
        days_late = 0
        if actual_return_date > order.expected_return_date:
            days_late = (actual_return_date - order.expected_return_date).days
        for line in line_items:
            returned_key = f'returned_{line.id}'
            damaged_key = f'damaged_{line.id}'
            qty_returned_total = int(request.POST.get(returned_key, 0))
            qty_damaged = int(request.POST.get(damaged_key, 0))
            qty_returned_good = qty_returned_total - qty_damaged
            qty_missing = line.quantity - qty_returned_total
            if qty_returned_good > 0:
                line.item.current_stock += qty_returned_good
                line.item.save()
            missing_fee = Decimal(qty_missing) * line.item.unit_replacement_cost
            damage_fee = Decimal(qty_damaged) * line.item.unit_replacement_cost 
            late_fee = Decimal('0.00')
            if days_late > 0:
                late_fee = Decimal(days_late) * Decimal(line.quantity) * line.daily_rate_at_time_of_rental
            total_replacement_fee += missing_fee + damage_fee
            total_late_fee += late_fee
            if qty_missing > 0: reasons_for_watchlist.append(f"{qty_missing} x {line.item.name} missing (Order #{order.id})")
            if qty_damaged > 0: reasons_for_watchlist.append(f"{qty_damaged} x {line.item.name} damaged (Order #{order.id})")
        if days_late > 0: reasons_for_watchlist.append(f"Order #{order.id} returned {days_late} days late.")
        order.total_late_fee_calculated = total_late_fee
        order.total_replacement_fee_calculated = total_replacement_fee
        order.is_finalized = True 
        if total_late_fee > 0 or total_replacement_fee > 0:
            needs_reconciliation = True
            order.is_fully_reconciled = False
            alert_reasons_str = ", ".join(reasons_for_watchlist)
            if total_late_fee > 0:
                Alert.objects.create(company=user_company, level='Warning', message=f"Late fee of {total_late_fee:.2f} pending for Order #{order.id} (Customer: {order.customer.name}). Reason(s): {alert_reasons_str}")
            if total_replacement_fee > 0:
                 Alert.objects.create(company=user_company, level='Critical', message=f"Damage/Loss fee of {total_replacement_fee:.2f} pending for Order #{order.id} (Customer: {order.customer.name}). Reason(s): {alert_reasons_str}")
        else:
             order.is_fully_reconciled = True
        order.save()
        if needs_reconciliation:
            customer = order.customer
            # Check if customer belongs to user's company before modifying
            if customer.company == user_company:
                customer.is_on_watch_list = True
                existing_reason = customer.watch_list_reason or ""
                customer.watch_list_reason = f"{existing_reason}, {alert_reasons_str}" if existing_reason else alert_reasons_str
                customer.save()
        return redirect('order-list')
        # --- End of existing return logic ---

    context = {'order': order, 'line_items': line_items}
    return render(request, 'rentals/return_order_items.html', context)

@login_required
def generate_order_invoice_pdf(request, order_id):
    user_company = get_user_company(request)
    order = get_object_or_404(RentalOrder, pk=order_id, company=user_company)
    
    # Check if invoice already exists for this order, if not create it
    invoice = order.invoices.first()
    if not invoice:
        # Calculate totals
        rental_days = (order.expected_return_date - order.checkout_date.date()).days + 1
        if rental_days <= 0:
            rental_days = 1
        
        total_amount = Decimal('0.00')
        # Sum inventory rental line items
        for line_item in order.line_items.all():
            line_total = line_item.quantity * line_item.daily_rate_at_time_of_rental * rental_days
            total_amount += line_total
        
        # Also include asset-based items from related booking (if any)
        related_booking = Booking.objects.filter(converted_rental_order=order).first()
        if related_booking:
            for bli in related_booking.line_items.filter(item_type='asset').select_related('asset'):
                asset_days = bli.estimated_rental_days or rental_days
                if asset_days <= 0:
                    asset_days = 1
                line_total = Decimal(bli.quantity or 1) * bli.daily_rate_at_booking * asset_days
                total_amount += line_total
        
        # Create invoice
        invoice = RentalInvoice.objects.create(
            company=user_company,
            invoice_number=generate_invoice_number(user_company, 'rental_order'),
            invoice_type='rental_order',
            rental_order=order,
            customer=order.customer,
            invoice_date=order.checkout_date.date(),
            due_date=order.expected_return_date,
            subtotal=total_amount,
            total_amount=total_amount,
            status='sent',
            terms="1. All items must be returned in the same condition as received.\n2. Late returns will incur additional daily charges.\n3. Damaged or lost items will be charged at replacement cost.",
            created_by=request.user
        )
        
        # Create line items
        for line_item in order.line_items.all():
            line_total = line_item.quantity * line_item.daily_rate_at_time_of_rental * rental_days
            InvoiceLineItem.objects.create(
                invoice=invoice,
                rental_line_item=line_item,
                description=line_item.item.name,
                quantity=line_item.quantity,
                unit_rate=line_item.daily_rate_at_time_of_rental,
                days=rental_days,
                line_total=line_total
            )

        # Create invoice line items for asset bookings so they appear on invoice
        if related_booking:
            for bli in related_booking.line_items.filter(item_type='asset').select_related('asset'):
                asset_days = bli.estimated_rental_days or rental_days
                if asset_days <= 0:
                    asset_days = 1
                qty = bli.quantity or 1
                unit_rate = bli.daily_rate_at_booking
                line_total = Decimal(qty) * unit_rate * asset_days
                InvoiceLineItem.objects.create(
                    invoice=invoice,
                    description=bli.asset.name if bli.asset else 'Asset',
                    serial_number=(bli.asset.serial_number if bli.asset and hasattr(bli.asset, 'serial_number') else ''),
                    quantity=qty,
                    unit_rate=unit_rate,
                    days=asset_days,
                    line_total=line_total
                )

        # If this order originated from a booking with a paid deposit, apply it to invoice amount_paid
        try:
            if related_booking and related_booking.deposit_paid and related_booking.deposit_amount > 0:
                invoice.amount_paid = related_booking.deposit_amount
                invoice.save(update_fields=['amount_paid'])
        except Exception:
            pass
    
    # Create the HttpResponse object with PDF headers
    response = HttpResponse(content_type='application/pdf')
    
    # Check if this is a preview request
    is_preview = request.GET.get('preview', 'false').lower() == 'true'
    if is_preview:
        response['Content-Disposition'] = f'inline; filename="invoice_{invoice.invoice_number}_{order.customer.name}.pdf"'
    else:
        response['Content-Disposition'] = f'attachment; filename="invoice_{invoice.invoice_number}_{order.customer.name}.pdf"'
    
    # Create the PDF object using ReportLab
    doc = SimpleDocTemplate(
        response,
        pagesize=letter,
        rightMargin=72,
        leftMargin=72,
        topMargin=72,
        bottomMargin=72
    )
    
    # Styles
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name='RightAlign',
        parent=styles['Normal'],
        alignment=2  # right alignment
    ))
    styles.add(ParagraphStyle(
        name='CenterAlign',
        parent=styles['Normal'],
        alignment=1  # center alignment
    ))
    styles.add(ParagraphStyle(
        name='CustomTitle',
        parent=styles['Title'],
        fontSize=24,
        spaceAfter=30,
        alignment=1  # Center alignment
    ))
    
    elements = []
    
    # Add company logo and name at the top (centered, logo above name)
    # Safely check if logo exists and can be loaded
    logo_loaded = False
    if hasattr(user_company, 'logo') and user_company.logo:
        try:
            # Check if logo file exists on disk
            if user_company.logo.path and os.path.exists(user_company.logo.path):
                # Try to load the logo image
                logo_img = Image(user_company.logo.path, width=150, height=75, kind='proportional')
                logo_table = Table([[logo_img]], colWidths=[doc.width])
                logo_table.setStyle(TableStyle([
                    ('ALIGN', (0, 0), (0, 0), 'CENTER'),
                    ('VALIGN', (0, 0), (0, 0), 'MIDDLE'),
                ]))
                elements.append(logo_table)
                elements.append(Spacer(1, 10))
                logo_loaded = True
        except (OSError, IOError, Exception) as e:
            # If logo fails to load for any reason, just continue without it
            logo_loaded = False
            pass
    
    # Add centered company name (below logo if logo was loaded, or standalone if not)
    if user_company.name:
        elements.append(Paragraph(f"<b>{user_company.name}</b>", styles['CustomTitle']))
    else:
        elements.append(Paragraph("<b>Company Name</b>", styles['CustomTitle']))
    
    # Create company info and invoice details sections
    company_info = []
    if user_company.address:
        company_info.append(Paragraph(user_company.address, styles['Normal']))
    if user_company.email:
        company_info.append(Paragraph(f"Email: {user_company.email}", styles['Normal']))
    if user_company.phone:
        company_info.append(Paragraph(f"Phone: {user_company.phone}", styles['Normal']))
    
    # Ensure company_info has at least one item
    if not company_info:
        company_info.append(Paragraph("", styles['Normal']))
    
    # Add company info to elements
    for info in company_info:
        elements.append(info)
    
    elements.append(Spacer(1, 20))
    
    # Add invoice details
    elements.append(Paragraph("<b>INVOICE</b>", styles['Heading1']))
    elements.append(Paragraph(f"Invoice #: {invoice.invoice_number}", styles['Normal']))
    
    # Create a table for dates to put them on the same row
    date_data = [[
        Paragraph(f"Date: {order.checkout_date.strftime('%Y-%m-%d')}", styles['Normal']),
        Paragraph(f"Expected Return Date: {order.expected_return_date.strftime('%Y-%m-%d')}", styles['Normal'])
    ]]
    date_table = Table(date_data, colWidths=[doc.width/2, doc.width/2])
    date_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    elements.append(date_table)
    
    elements.append(Spacer(1, 20))
    
    # Bill To section
    elements.append(Paragraph("<b>BILL TO</b>", styles['Heading2']))
    elements.append(Paragraph(order.customer.name, styles['Normal']))
    elements.append(Paragraph(order.customer.contact_info, styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Create items table with improved styling
    table_style = TableStyle([
        # Header
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#333333')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        # Lines
        ('GRID', (0, 0), (-1, -2), 0.25, colors.grey),
        ('LINEBELOW', (0, -2), (-1, -2), 0.25, colors.grey),
        ('LINEABOVE', (0, -1), (-1, -1), 1, colors.black),
        # Align all numbers to right
        ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
        # Align item names to left
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        # Totals row
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('TOPPADDING', (0, -1), (-1, -1), 12),
    ])
    
    # Table headers
    table_data = [['Item Description', 'Qty', 'Rate', 'Days', 'Amount']]
    
    # Add items from invoice line items
    for invoice_line_item in invoice.line_items.all():
        table_data.append([
            invoice_line_item.description,
            f"{invoice_line_item.quantity:,}",
            f"{invoice_line_item.unit_rate:,.2f}",
            f"{invoice_line_item.days:,}",
            f"{invoice_line_item.line_total:,.2f}"
        ])
    
    # Add totals with deposit and balance due
    deposit_paid = invoice.amount_paid or Decimal('0.00')
    balance_due = max(Decimal('0.00'), invoice.total_amount - deposit_paid)
    table_data.extend([
        ['', '', '', 'Subtotal:', f"{invoice.subtotal:,.2f}"],
        ['', '', '', 'Deposit:', f"-{deposit_paid:,.2f}"],
        ['', '', '', 'Balance Due:', f"{balance_due:,.2f}"]
    ])
    
    # Create table with specific column widths
    col_widths = [doc.width * 0.4, doc.width * 0.1, doc.width * 0.15, doc.width * 0.15, doc.width * 0.2]
    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(table_style)
    elements.append(table)

    elements.append(Spacer(1, 12))
    # Payment due info
    if invoice.due_date:
        elements.append(Paragraph(f"Payment Due By: {invoice.due_date.strftime('%Y-%m-%d')}", styles['Normal']))
    
    # Add terms and conditions with improved styling
    elements.append(Spacer(1, 30))
    elements.append(Paragraph("<b>Terms and Conditions</b>", styles['Heading3']))
    terms_style = ParagraphStyle(
        'TermsStyle',
        parent=styles['Normal'],
        fontSize=8,
        textColor=colors.grey
    )
    elements.append(Paragraph("1. All items must be returned in the same condition as received.", terms_style))
    elements.append(Paragraph("2. Late returns will incur additional daily charges.", terms_style))
    elements.append(Paragraph("3. Damaged or lost items will be charged at replacement cost.", terms_style))
    
    # Add footer
    elements.append(Spacer(1, 30))
    elements.append(Paragraph(
        "Thank you for your business!",
        styles['CenterAlign']
    ))
    
    # Build the PDF document
    doc.build(elements)
    return response

@login_required
def generate_dispatch_invoice_pdf(request):
    """Generate invoice PDF for asset dispatches (single or multiple)"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    # Get dispatch log IDs from query params (comma-separated)
    dispatch_ids = request.GET.get('dispatch_ids', '').split(',')
    dispatch_ids = [int(id.strip()) for id in dispatch_ids if id.strip().isdigit()]
    
    if not dispatch_ids:
        messages.error(request, "No dispatch records found.")
        return redirect('asset-list')
    
    # Get dispatch logs that belong to the company and are for customers
    dispatch_logs = DispatchLog.objects.filter(
        id__in=dispatch_ids,
        company=user_company,
        customer__isnull=False
    ).select_related('asset', 'customer')
    
    if not dispatch_logs.exists():
        messages.error(request, "No valid dispatch records found.")
        return redirect('asset-list')
    
    # All dispatches should be for the same customer
    unique_customers = set(dispatch_logs.values_list('customer', flat=True))
    if len(unique_customers) > 1:
        messages.error(request, "All dispatches must be for the same customer.")
        return redirect('asset-list')
    
    customer = dispatch_logs.first().customer
    first_dispatch = dispatch_logs.first()
    
    # Check if invoice already exists for these dispatch logs
    invoice = RentalInvoice.objects.filter(
        company=user_company,
        invoice_type='asset_dispatch',
        dispatch_logs__id__in=dispatch_ids
    ).distinct().first()
    
    if not invoice:
        # Calculate totals
        dispatch_date = first_dispatch.dispatch_date.date()
        expected_return = first_dispatch.expected_return_date
        rental_days = (expected_return - dispatch_date).days + 1
        if rental_days <= 0:
            rental_days = 1
        
        total_amount = Decimal('0.00')
        for dispatch in dispatch_logs:
            daily_rate = dispatch.asset.daily_rental_rate or Decimal('0.00')
            line_total = daily_rate * rental_days
            total_amount += line_total
        
        # Create invoice
        invoice = RentalInvoice.objects.create(
            company=user_company,
            invoice_number=generate_invoice_number(user_company, 'asset_dispatch'),
            invoice_type='asset_dispatch',
            customer=customer,
            invoice_date=dispatch_date,
            due_date=expected_return,
            subtotal=total_amount,
            total_amount=total_amount,
            status='sent',
            terms="1. All assets must be returned in the same condition as received.\n2. Late returns will incur additional daily charges.\n3. Damaged or lost assets will be charged at replacement cost.",
            created_by=request.user
        )
        
        # Link dispatch logs and create line items
        invoice.dispatch_logs.set(dispatch_logs)
        for dispatch in dispatch_logs:
            daily_rate = dispatch.asset.daily_rental_rate or Decimal('0.00')
            line_total = daily_rate * rental_days
            InvoiceLineItem.objects.create(
                invoice=invoice,
                dispatch_log=dispatch,
                description=dispatch.asset.name,
                serial_number=dispatch.asset.serial_number,
                quantity=1,
                unit_rate=daily_rate,
                days=rental_days,
                line_total=line_total
            )
    
    # Create the HttpResponse object with PDF headers
    response = HttpResponse(content_type='application/pdf')
    
    # Check if this is a preview request
    is_preview = request.GET.get('preview', 'false').lower() == 'true'
    if is_preview:
        response['Content-Disposition'] = f'inline; filename="invoice_{invoice.invoice_number}_{customer.name}.pdf"'
    else:
        response['Content-Disposition'] = f'attachment; filename="invoice_{invoice.invoice_number}_{customer.name}.pdf"'
    
    # Create the PDF object using ReportLab
    doc = SimpleDocTemplate(
        response,
        pagesize=letter,
        rightMargin=72,
        leftMargin=72,
        topMargin=72,
        bottomMargin=72
    )
    
    # Styles
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name='RightAlign',
        parent=styles['Normal'],
        alignment=2  # right alignment
    ))
    styles.add(ParagraphStyle(
        name='CenterAlign',
        parent=styles['Normal'],
        alignment=1  # center alignment
    ))
    styles.add(ParagraphStyle(
        name='CustomTitle',
        parent=styles['Title'],
        fontSize=24,
        spaceAfter=30,
        alignment=1  # Center alignment
    ))
    
    elements = []
    
    # Add company logo and name at the top (centered, logo above name)
    # Safely check if logo exists and can be loaded
    logo_loaded = False
    if hasattr(user_company, 'logo') and user_company.logo:
        try:
            # Check if logo file exists on disk
            if user_company.logo.path and os.path.exists(user_company.logo.path):
                # Try to load the logo image
                logo_img = Image(user_company.logo.path, width=150, height=75, kind='proportional')
                logo_table = Table([[logo_img]], colWidths=[doc.width])
                logo_table.setStyle(TableStyle([
                    ('ALIGN', (0, 0), (0, 0), 'CENTER'),
                    ('VALIGN', (0, 0), (0, 0), 'MIDDLE'),
                ]))
                elements.append(logo_table)
                elements.append(Spacer(1, 10))
                logo_loaded = True
        except (OSError, IOError, Exception) as e:
            # If logo fails to load for any reason, just continue without it
            logo_loaded = False
            pass
    
    # Add centered company name (below logo if logo was loaded, or standalone if not)
    if user_company.name:
        elements.append(Paragraph(f"<b>{user_company.name}</b>", styles['CustomTitle']))
    else:
        elements.append(Paragraph("<b>Company Name</b>", styles['CustomTitle']))
    
    # Create company info section
    company_info = []
    if user_company.address:
        company_info.append(Paragraph(user_company.address, styles['Normal']))
    if user_company.email:
        company_info.append(Paragraph(f"Email: {user_company.email}", styles['Normal']))
    if user_company.phone:
        company_info.append(Paragraph(f"Phone: {user_company.phone}", styles['Normal']))
    
    if not company_info:
        company_info.append(Paragraph("", styles['Normal']))
    
    for info in company_info:
        elements.append(info)
    
    elements.append(Spacer(1, 20))
    
    # Add invoice details
    elements.append(Paragraph("<b>INVOICE</b>", styles['Heading1']))
    elements.append(Paragraph(f"Invoice #: {invoice.invoice_number}", styles['Normal']))
    
    # Create a table for dates
    date_data = [[
        Paragraph(f"Dispatch Date: {first_dispatch.dispatch_date.strftime('%Y-%m-%d')}", styles['Normal']),
        Paragraph(f"Expected Return Date: {first_dispatch.expected_return_date.strftime('%Y-%m-%d')}", styles['Normal'])
    ]]
    date_table = Table(date_data, colWidths=[doc.width/2, doc.width/2])
    date_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    elements.append(date_table)
    
    elements.append(Spacer(1, 20))
    
    # Bill To section
    elements.append(Paragraph("<b>BILL TO</b>", styles['Heading2']))
    elements.append(Paragraph(customer.name, styles['Normal']))
    elements.append(Paragraph(customer.contact_info, styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Create items table
    table_style = TableStyle([
        # Header
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#333333')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        # Lines
        ('GRID', (0, 0), (-1, -2), 0.25, colors.grey),
        ('LINEBELOW', (0, -2), (-1, -2), 0.25, colors.grey),
        ('LINEABOVE', (0, -1), (-1, -1), 1, colors.black),
        # Align all numbers to right
        ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
        # Align item names to left
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        # Totals row
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('TOPPADDING', (0, -1), (-1, -1), 12),
    ])
    
    # Table headers
    table_data = [['Asset Description', 'Serial Number', 'Daily Rate', 'Days', 'Amount']]
    
    # Add dispatch items from invoice line items
    for invoice_line_item in invoice.line_items.all():
        table_data.append([
            invoice_line_item.description,
            invoice_line_item.serial_number,
            f"{invoice_line_item.unit_rate:,.2f}",
            f"{invoice_line_item.days:,}",
            f"{invoice_line_item.line_total:,.2f}"
        ])
    
    # Add subtotal and total
    table_data.extend([
        ['', '', '', 'Total:', f"{invoice.total_amount:,.2f}"]
    ])
    
    # Create table with specific column widths
    col_widths = [doc.width * 0.25, doc.width * 0.2, doc.width * 0.15, doc.width * 0.15, doc.width * 0.25]
    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(table_style)
    elements.append(table)
    
    # Add terms and conditions
    elements.append(Spacer(1, 30))
    elements.append(Paragraph("<b>Terms and Conditions</b>", styles['Heading3']))
    terms_style = ParagraphStyle(
        'TermsStyle',
        parent=styles['Normal'],
        fontSize=8,
        textColor=colors.grey
    )
    elements.append(Paragraph("1. All assets must be returned in the same condition as received.", terms_style))
    elements.append(Paragraph("2. Late returns will incur additional daily charges.", terms_style))
    elements.append(Paragraph("3. Damaged or lost assets will be charged at replacement cost.", terms_style))
    
    # Add footer
    elements.append(Spacer(1, 30))
    elements.append(Paragraph(
        "Thank you for your business!",
        styles['CenterAlign']
    ))
    
    # Build the PDF document
    doc.build(elements)
    return response

# --- Item (Inventory) Views ---

@login_required
def export_items_view(request):
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')

    # Get all items for the company
    items = Item.objects.filter(company=user_company).order_by('name')
    
    # Prepare the data for export
    data = []
    headers = ['Item Name', 'Category', 'Unit of Measure', 'Unit Cost', 'Current Stock', 
               'Daily Rental Rate', 'Unit Replacement Cost', 'Low Stock Threshold']
    
    for item in items:
        data.append([
            item.name,
            item.category,
            item.unit_of_measure,
            float(item.unit_cost),
            item.current_stock,
            float(item.daily_rental_rate),
            float(item.unit_replacement_cost),
            item.low_stock_threshold
        ])

    export_format = request.GET.get('format', 'csv')
    
    if export_format == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="items_export.csv"'
        
        writer = csv.writer(response)
        writer.writerow(headers)
        writer.writerows(data)
        
        return response
    
    elif export_format == 'excel':
        response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = 'attachment; filename="items_export.xlsx"'
        
        wb = Workbook()
        ws = wb.active
        ws.title = "Items"
        
        # Write headers
        for col, header in enumerate(headers, 1):
            ws.cell(row=1, column=col, value=header)
        
        # Write data
        for row, item_data in enumerate(data, 2):
            for col, value in enumerate(item_data, 1):
                ws.cell(row=row, column=col, value=value)
        
        # Style the header row
        header_font = Font(bold=True)
        for cell in ws[1]:
            cell.font = header_font
        
        # Auto-adjust column widths
        for column in ws.columns:
            max_length = 0
            column = list(column)
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = (max_length + 2)
            ws.column_dimensions[column[0].column_letter].width = adjusted_width
        
        wb.save(response)
        return response
    
    return redirect('item-list')

@login_required
def item_list_view(request):
    user_company = get_user_company(request)
    if not user_company:
        item_list = Item.objects.none()
    else:
        base_query = Item.objects.filter(company=user_company)
        search_query = request.GET.get('q', '')
        sort_by = request.GET.get('sort', 'name')
        if search_query:
            item_list = base_query.filter(Q(name__icontains=search_query) | Q(category__icontains=search_query)).order_by(sort_by)
        else:
            item_list = base_query.order_by(sort_by)

    paginator = Paginator(item_list, 10)
    page_number = request.GET.get('page')
    items = paginator.get_page(page_number)
    
    # Get function bookings for items (for today and future dates)
    today = timezone.now().date()
    if items:
        item_ids = [item.id for item in items]
        bookings = FunctionItemAssignment.objects.filter(
            item_id__in=item_ids,
            function__date__gte=today,
            status__in=['booked', 'dispatched']
        ).select_related('function', 'item').order_by('function__date')
        
        # Format bookings for template
        function_bookings = []
        for booking in bookings:
            function_bookings.append({
                'item_id': booking.item_id,
                'function_name': booking.function.name,
                'function_date': booking.function.date,
                'quantity': booking.quantity,
            })
    else:
        function_bookings = []
    
    context = {
        'items': items,
        'search_query': search_query,
        'current_sort': sort_by,
        'function_bookings': function_bookings,
        'today': today,
    }
    if 'HX-Request' in request.headers:
        return render(request, 'rentals/partials/item_table_rows.html', context)
    return render(request, 'rentals/item_list.html', context)

@login_required
def add_item_view(request):
    user_company = get_user_company(request)
    if not user_company: 
        return redirect('home-dashboard')
    
    if request.method == 'POST':
        form = ItemForm(request.POST, request.FILES, company=user_company)
        if form.is_valid():
            item = form.save(commit=False)
            item.company = user_company
            item.save()
            messages.success(request, "Item added successfully!")
            return redirect('item-list')
        else:
            # Form validation errors will be displayed in template
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{field}: {error}")
    else:
        form = ItemForm(company=user_company)
    
    return render(request, 'rentals/add_item.html', {'form': form})

@login_required
def edit_item_view(request, item_id):
    user_company = get_user_company(request)
    item = get_object_or_404(Item, pk=item_id, company=user_company) # Filter fetch
    if request.method == 'POST':
        item.name = request.POST.get('name')
        item.category = request.POST.get('category')
        item.unit_replacement_cost = Decimal(request.POST.get('unit_replacement_cost'))
        item.daily_rental_rate = Decimal(request.POST.get('daily_rental_rate'))
        item.current_stock = int(request.POST.get('current_stock'))
        item.low_stock_threshold = int(request.POST.get('low_stock_threshold'))
        # Handle image upload
        if 'image' in request.FILES:
            item.image = request.FILES['image']
        item.save()
        return redirect('item-list')
    context = {'item': item}
    return render(request, 'rentals/edit_item.html', context)
@login_required
@permission_required('rentals.delete_item', raise_exception=True) # Check for specific permission
def delete_item_view(request, item_id):
    # ... view logic remains the same ...
    user_company = get_user_company(request)
    item = get_object_or_404(Item, pk=item_id, company=user_company)
    if request.method == 'POST':
        item.delete()
        return redirect('item-list')
    context = {'item': item}
    return render(request, 'rentals/delete_item.html', context)
@login_required
def add_item_stock_view(request, item_id):
    """Stock in items via a purchase order/bill (like QuickBooks)"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    item = get_object_or_404(Item, pk=item_id, company=user_company)
    
    if request.method == 'POST':
        # Get or create supplier
        supplier_name = request.POST.get('supplier_name', '').strip()
        if not supplier_name:
            messages.error(request, "Supplier name is required.")
            return redirect('add-item-stock', item_id=item_id)
        
        supplier, created = Supplier.objects.get_or_create(
            company=user_company,
            name=supplier_name,
            defaults={
                'contact_person': request.POST.get('contact_person', ''),
                'email': request.POST.get('supplier_email', ''),
                'phone': request.POST.get('supplier_phone', ''),
                'address': request.POST.get('supplier_address', ''),
            }
        )
        
        # Create purchase order/bill
        quantity = int(request.POST.get('quantity_added', 0))
        unit_cost = Decimal(request.POST.get('unit_cost', item.unit_cost))
        bill_number = request.POST.get('bill_number', '').strip()
        bill_date = request.POST.get('bill_date')
        due_date = request.POST.get('due_date') or None
        notes = request.POST.get('notes', '')
        
        if quantity <= 0:
            messages.error(request, "Quantity must be greater than 0.")
            return redirect('add-item-stock', item_id=item_id)
        
        # Create purchase order
        purchase_order = PurchaseOrder.objects.create(
            company=user_company,
            supplier=supplier,
            bill_number=bill_number,
            bill_date=bill_date if bill_date else timezone.now().date(),
            due_date=due_date if due_date else None,
            notes=notes,
            created_by=request.user
        )
        
        # Create line item
        PurchaseOrderLineItem.objects.create(
            purchase_order=purchase_order,
            item_type='item',
            item=item,
            quantity=quantity,
            unit_cost=unit_cost
        )
        
        # Update item stock and unit cost
        item.current_stock += quantity
        item.unit_cost = unit_cost  # Update cost to latest purchase price
        item.save()
        
        messages.success(request, f"Stock added successfully via Bill #{purchase_order.bill_number or purchase_order.id}. {quantity} units added to {item.name}.")
        return redirect('item-list')
    
    # GET request - show form
    suppliers = Supplier.objects.filter(company=user_company).order_by('name')
    from datetime import date
    context = {
        'item': item,
        'suppliers': suppliers,
        'today': date.today(),
    }
    return render(request, 'rentals/add_item_stock.html', context)

# --- Serialized Asset Views ---

@login_required 
def serialized_asset_list_view(request):
    user_company = get_user_company(request)
    if not user_company:
        asset_list = SerializedAsset.objects.none() 
    else:
        asset_list = SerializedAsset.objects.filter(company=user_company)
        search_query = request.GET.get('q', '') 
        status_filter = request.GET.get('status', '') 
        sort_by = request.GET.get('sort', 'name') 
        valid_sort_fields = ['id', 'name', 'serial_number', 'status', 'asset_type']
        if sort_by.strip('-') not in valid_sort_fields: sort_by = 'name'
        if status_filter in ['Available', 'Rented', 'Maintenance', 'Lost']:
            asset_list = asset_list.filter(status=status_filter)
        if search_query:
            asset_list = asset_list.filter(Q(name__icontains=search_query) | Q(serial_number__icontains=search_query))
        asset_list = asset_list.order_by(sort_by)
    paginator = Paginator(asset_list, 10) 
    page_number = request.GET.get('page')
    assets = paginator.get_page(page_number)
    
    # Get function bookings for assets (for today and future dates)
    today = timezone.now().date()
    asset_ids = [asset.id for asset in assets]
    bookings = FunctionItemAssignment.objects.filter(
        asset_id__in=asset_ids,
        function__date__gte=today,
        status__in=['booked', 'dispatched']
    ).select_related('function', 'asset').order_by('function__date')
    
    # Determine active dispatches (assets currently out)
    active_dispatch_ids = set(
        DispatchLog.objects.filter(
            asset_id__in=asset_ids,
            actual_return_date__isnull=True
        ).values_list('asset_id', flat=True)
    )

    # Format bookings for template
    function_bookings = []
    for booking in bookings:
        function_bookings.append({
            'asset_id': booking.asset_id,
            'function_name': booking.function.name,
            'function_date': booking.function.date,
        })
    
    context = {
        'assets': assets,
        'search_query': search_query,
        'status_filter': status_filter,
        'current_sort': sort_by,
        'function_bookings': function_bookings,
        'today': today,
        'active_dispatch_ids': list(active_dispatch_ids),
    }
    if 'HX-Request' in request.headers:
        return render(request, 'rentals/partials/asset_table_rows.html', context)
    return render(request, 'rentals/serialized_asset_list.html', context)

@login_required 
def add_asset_view(request):
    """Add a new serialized asset, optionally via a purchase order/bill"""
    user_company = get_user_company(request)
    if not user_company: 
        return redirect('home-dashboard')
    
    if request.method == 'POST':
        form = SerializedAssetForm(request.POST, request.FILES, company=user_company)
        if form.is_valid():
            asset = form.save(commit=False)
            asset.company = user_company
            asset.save()
            
            # Optionally create purchase order/bill if supplier info is provided
            supplier_name = request.POST.get('supplier_name', '').strip()
            use_bill = request.POST.get('use_bill', 'off') == 'on'
            
            if use_bill and supplier_name:
                supplier, created = Supplier.objects.get_or_create(
                    company=user_company,
                    name=supplier_name,
                    defaults={
                        'contact_person': request.POST.get('contact_person', ''),
                        'email': request.POST.get('supplier_email', ''),
                        'phone': request.POST.get('supplier_phone', ''),
                        'address': request.POST.get('supplier_address', ''),
                    }
                )
                
                unit_cost = Decimal(request.POST.get('unit_cost', '0.00'))
                bill_number = request.POST.get('bill_number', '').strip()
                bill_date = request.POST.get('bill_date')
                due_date = request.POST.get('due_date') or None
                notes = request.POST.get('notes', '')
                
                # Update asset cost price from bill
                if unit_cost > 0:
                    asset.cost_price = unit_cost
                    asset.save()
                
                # Create purchase order
                purchase_order = PurchaseOrder.objects.create(
                    company=user_company,
                    supplier=supplier,
                    bill_number=bill_number,
                    bill_date=bill_date if bill_date else timezone.now().date(),
                    due_date=due_date if due_date else None,
                    notes=notes,
                    created_by=request.user
                )
                
                # Create line item (quantity is always 1 for assets)
                PurchaseOrderLineItem.objects.create(
                    purchase_order=purchase_order,
                    item_type='asset',
                    asset=asset,
                    quantity=1,
                    unit_cost=unit_cost
                )
                
                messages.success(request, f"Asset added successfully via Bill #{purchase_order.bill_number or purchase_order.id}!")
            else:
                messages.success(request, "Asset added successfully!")
            
            return redirect('asset-list')
        else:
            # Form validation errors will be displayed in template
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{field}: {error}")
    else:
        form = SerializedAssetForm(company=user_company)
    
    # GET request - show form
    suppliers = Supplier.objects.filter(company=user_company).order_by('name')
    from datetime import date
    context = {
        'form': form,
        'suppliers': suppliers,
        'today': date.today(),
    }
    return render(request, 'rentals/add_asset.html', context)

@login_required
def edit_asset_view(request, asset_id):
    user_company = get_user_company(request)
    if not user_company: return redirect('home-dashboard')
    
    asset = get_object_or_404(SerializedAsset, pk=asset_id, company=user_company)
    
    if request.method == 'POST':
        asset.name = request.POST.get('name')
        asset.asset_type = request.POST.get('asset_type')
        asset.serial_number = request.POST.get('serial_number')
        asset.cost_price = Decimal(request.POST.get('cost_price', '0.00'))
        asset.daily_rental_rate = Decimal(request.POST.get('daily_rental_rate', '0.00'))
        asset.replacement_cost = Decimal(request.POST.get('replacement_cost', '0.00'))
        if request.POST.get('condition_notes'):
            asset.condition_notes = request.POST.get('condition_notes')
        # Handle image upload
        if 'image' in request.FILES:
            asset.image = request.FILES['image']
        asset.save()
        messages.success(request, f"Asset '{asset.name}' updated successfully!")
        return redirect('asset-detail', asset_id=asset.id)
    
    context = {'asset': asset}
    return render(request, 'rentals/edit_asset.html', context)

@login_required
def serialized_asset_detail_view(request, asset_id):
    user_company = get_user_company(request)
    asset = get_object_or_404(SerializedAsset, pk=asset_id, company=user_company) # Filter fetch
    # Filter logs by company too for safety, although linked via asset
    dispatch_logs = DispatchLog.objects.filter(asset=asset, company=user_company).order_by('-dispatch_date') 
    context = {'asset': asset, 'dispatch_logs': dispatch_logs}
    return render(request, 'rentals/serialized_asset_detail.html', context)

@login_required
def dispatch_asset_view(request, asset_id):
    user_company = get_user_company(request)
    asset = get_object_or_404(SerializedAsset, pk=asset_id, company=user_company) # Filter fetch

    if request.method == 'POST':
        customer, site = None, None # Reset for clarity
        dispatch_type = request.POST.get('dispatch_type')
        expected_return = request.POST.get('expected_return_date')
        condition_out = request.POST.get('condition_out')

        if dispatch_type == 'customer':
            customer_id = request.POST.get('customer')
            customer = get_object_or_404(Customer, pk=customer_id, company=user_company) # Ensure customer belongs to company
        elif dispatch_type == 'site':
            site_id = request.POST.get('site')
            site = get_object_or_404(Site, pk=site_id, company=user_company) # Ensure site belongs to company

        # Check if this is an AJAX request
        is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        
        # We need to update the service function or handle log creation here
        if asset.status == 'Available':
             dispatch_log = DispatchLog.objects.create(
                 company=user_company, # Assign company
                 asset=asset,
                 customer=customer, 
                 site=site,         
                 expected_return_date=expected_return,
                 condition_out=condition_out
             )
             asset.status = 'Rented'
             asset.save()
             
             # If AJAX request, return JSON response
             if is_ajax:
                 from django.http import JsonResponse
                 response_data = {
                     'success': True,
                     'message': f"Asset {asset.serial_number} dispatched successfully."
                 }
                 
                 # If dispatched to customer, include invoice URL
                 if dispatch_type == 'customer' and customer:
                     invoice_url = reverse('generate-dispatch-invoice') + f'?dispatch_ids={dispatch_log.id}'
                     response_data['invoice_url'] = invoice_url
                 
                 return JsonResponse(response_data)
             
             messages.success(request, f"Asset {asset.serial_number} dispatched.")
             
             # If dispatched to customer, redirect to generate invoice
             if dispatch_type == 'customer' and customer:
                 return redirect(f"{reverse('generate-dispatch-invoice')}?dispatch_ids={dispatch_log.id}")
        else:
             error_msg = "Asset is not available for dispatch."
             
             # If AJAX request, return JSON error
             if is_ajax:
                 from django.http import JsonResponse
                 return JsonResponse({'success': False, 'error': error_msg}, status=400)
             
             messages.error(request, error_msg)
        
        # If not AJAX, redirect
        if not is_ajax:
            return redirect('asset-list')

    # For search - return JSON if it's an AJAX search request
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        search_type = request.GET.get('type')  # 'customer' or 'site'
        query = request.GET.get('q', '').strip()
        
        results = []
        if search_type == 'customer' and query:
            customers = Customer.objects.filter(
                company=user_company,
                name__icontains=query
            ).order_by('name')[:10]
            results = [{'id': c.id, 'name': c.name} for c in customers]
        elif search_type == 'site' and query:
            sites = Site.objects.filter(
                company=user_company,
                name__icontains=query
            ).order_by('name')[:10]
            results = [{'id': s.id, 'name': s.name, 'location': s.location} for s in sites]
        
        from django.http import JsonResponse
        return JsonResponse({'results': results})
    
    context = {
        'asset': asset,
        'customers': Customer.objects.filter(company=user_company).order_by('name'), # Filter dropdowns
        'sites': Site.objects.filter(company=user_company).order_by('name'),         # Filter dropdowns
    }
    return render(request, 'rentals/dispatch_asset.html', context) # Assumes template exists

@login_required
def return_asset_view(request, asset_id):
    user_company = get_user_company(request)
    asset = get_object_or_404(SerializedAsset, pk=asset_id, company=user_company) # Filter fetch

    # Get the active dispatch log
    log_entry = DispatchLog.objects.filter(
        asset=asset, 
        actual_return_date__isnull=True,
        company=user_company
    ).last()

    if request.method == 'POST':
        condition_in = request.POST.get('condition_in')
        return_date_str = request.POST.get('return_date')
        
        if not log_entry:
            messages.error(request, "Could not find active dispatch log for this asset in your company.")
            return redirect('asset-list')
        
        # Parse return date
        from datetime import datetime
        try:
            return_date = datetime.strptime(return_date_str, '%Y-%m-%d').date() if return_date_str else timezone.now().date()
        except:
            return_date = timezone.now().date()
        
        # Check if return is late and calculate late fee (only for customer dispatches)
        is_late = False
        days_late = 0
        late_fee = Decimal('0.00')
        
        if log_entry.customer:
            if return_date > log_entry.expected_return_date:
                is_late = True
                days_late = (return_date - log_entry.expected_return_date).days
                
                # Calculate late fee (days late * daily rental rate)
                if asset.daily_rental_rate > 0:
                    late_fee = Decimal(days_late) * asset.daily_rental_rate
                
                # Add customer to watchlist if late
                customer = log_entry.customer
                if not customer.is_on_watch_list:
                    customer.is_on_watch_list = True
                    customer.watch_list_reason = f"Late return: {days_late} day(s) late on asset '{asset.name}' (Serial: {asset.serial_number}). Expected: {log_entry.expected_return_date}, Returned: {return_date}"
                    customer.save()
                    messages.warning(request, f"Customer '{customer.name}' has been added to watchlist due to late return ({days_late} day(s) late).")
                elif days_late > 0:
                    # Update watchlist reason if already on watchlist
                    existing_reason = customer.watch_list_reason or ""
                    new_reason = f"Late return: {days_late} day(s) late on asset '{asset.name}'. "
                    customer.watch_list_reason = new_reason + existing_reason[:200]  # Keep some of existing reason
                    customer.save()
        
        # Check for damage/replacement fee
        replacement_fee = Decimal('0.00')
        if 'damage' in condition_in.lower() or 'broken' in condition_in.lower() or 'lost' in condition_in.lower():
            if asset.replacement_cost > 0:
                replacement_fee = asset.replacement_cost
        
        # Update log entry with fees
        log_entry.actual_return_date = return_date
        log_entry.condition_in = condition_in
        log_entry.late_fee_calculated = late_fee
        log_entry.replacement_fee_charged = replacement_fee
        log_entry.save()
        
        # Handle asset status based on condition
        condition_lower = condition_in.lower()
        if 'lost' in condition_lower or 'missing' in condition_lower:
            asset.status = 'Lost'
            Alert.objects.create(
                company=user_company, 
                level='Critical', 
                message=f"Asset '{asset.name}' (Serial: {asset.serial_number}) has been reported as LOST. Replacement fee charged: ${replacement_fee}."
            )
        elif 'damage' in condition_lower or 'broken' in condition_lower:
            asset.status = 'Maintenance'
            Alert.objects.create(
                company=user_company, 
                level='Warning', 
                message=f"Asset '{asset.name}' requires maintenance. Replacement fee charged: ${replacement_fee}."
            )
        else:
            asset.status = 'Available'
        asset.save()
        
        # Success message
        if log_entry.customer:
            if is_late:
                messages.success(request, f"Asset {asset.serial_number} returned from customer '{log_entry.customer.name}'. Return was {days_late} day(s) late - customer added to watchlist.")
            else:
                messages.success(request, f"Asset {asset.serial_number} returned from customer '{log_entry.customer.name}'.")
        else:
            messages.success(request, f"Asset {asset.serial_number} returned from site '{log_entry.site.name}'.")
        
        return redirect('asset-list')

    # GET request - show form
    context = {
        'asset': asset,
        'log_entry': log_entry,
    }
    
    if log_entry:
        from datetime import date
        today = date.today()
        context['is_late'] = today > log_entry.expected_return_date
        if context['is_late']:
            context['days_late'] = (today - log_entry.expected_return_date).days
        context['dispatch_type'] = 'customer' if log_entry.customer else 'site'
        context['destination'] = log_entry.customer.name if log_entry.customer else log_entry.site.name
    
    return render(request, 'rentals/return_asset.html', context) # Assumes template exists

@login_required
def mark_asset_available_view(request, asset_id):
    user_company = get_user_company(request)
    asset = get_object_or_404(SerializedAsset, pk=asset_id, company=user_company) # Filter fetch
    if asset.status == 'Maintenance':
        asset.status = 'Available'
        asset.save()
        Alert.objects.filter(
            company=user_company, # Filter alerts
            is_resolved=False, 
            message__icontains=asset.serial_number
        ).update(is_resolved=True)
        messages.success(request, f"Asset {asset.name} marked as available.")
    return redirect('asset-list')

@login_required
def bulk_dispatch_view(request):
    user_company = get_user_company(request)
    if not user_company: return redirect('home-dashboard')

    if request.method == 'POST':
        dispatch_type = request.POST.get('dispatch_type')
        asset_ids = request.POST.getlist('asset_ids')
        expected_return = request.POST.get('expected_return_date')
        condition_out = request.POST.get('condition_out')
        customer, site = None, None
        
        if dispatch_type == 'customer':
            customer = get_object_or_404(Customer, pk=request.POST.get('customer'), company=user_company)
        elif dispatch_type == 'site':
            site = get_object_or_404(Site, pk=request.POST.get('site'), company=user_company)
        
        assets_dispatched_count = 0
        dispatch_log_ids = []  # Track dispatch IDs for invoice generation
        
        for asset_id in asset_ids:
            try:
                # Ensure asset belongs to company and is available
                asset = SerializedAsset.objects.get(pk=asset_id, company=user_company, status='Available') 
                dispatch_log = DispatchLog.objects.create(
                    company=user_company, asset=asset, customer=customer, site=site,
                    expected_return_date=expected_return, condition_out=condition_out
                )
                asset.status = 'Rented'
                asset.save()
                assets_dispatched_count += 1
                
                # If dispatching to customer, track the dispatch log ID for invoice
                if dispatch_type == 'customer' and customer:
                    dispatch_log_ids.append(dispatch_log.id)
                    
            except SerializedAsset.DoesNotExist:
                messages.warning(request, f"Asset ID {asset_id} not found, not available, or doesn't belong to your company.")
        
        if assets_dispatched_count > 0:
            messages.success(request, f"Successfully dispatched {assets_dispatched_count} assets.")
            
            # If dispatched to customer, redirect to generate invoice with all dispatch IDs
            if dispatch_type == 'customer' and customer and dispatch_log_ids:
                dispatch_ids_param = ','.join(map(str, dispatch_log_ids))
                return redirect(f"{reverse('generate-dispatch-invoice')}?dispatch_ids={dispatch_ids_param}")
        
        return redirect('asset-list')

    context = {
        'available_assets': SerializedAsset.objects.filter(company=user_company, status='Available'),
        'customers': Customer.objects.filter(company=user_company),
        'sites': Site.objects.filter(company=user_company)
    }
    return render(request, 'rentals/bulk_dispatch.html', context)

@login_required
def bulk_site_return_view(request):
    user_company = get_user_company(request)
    if not user_company: return redirect('home-dashboard')

    if request.method == 'POST':
        lost_asset_ids = request.POST.getlist('lost_asset_ids')
        site_id = request.POST.get('site_id')
        site = get_object_or_404(Site, pk=site_id, company=user_company)
        
        # Process lost items
        for asset_id in lost_asset_ids:
            try:
                asset = SerializedAsset.objects.get(pk=asset_id, company=user_company)
                asset.status = 'Lost'
                asset.save()
                Alert.objects.create(company=user_company, level='Critical', message=f"Asset '{asset.name}' reported LOST from site: {site.name}.")
            except SerializedAsset.DoesNotExist: pass # Ignore if asset not found for company

        # Process returned items
        for key, condition in request.POST.items():
            if key.startswith('condition_in_') and condition.strip():
                asset_id = key.split('_')[-1]
                if asset_id not in lost_asset_ids:
                    try:
                        asset = SerializedAsset.objects.get(pk=asset_id, company=user_company)
                        # Reuse return_asset logic (simplified here, ideally call service function)
                        log_entry = DispatchLog.objects.filter(asset=asset, actual_return_date__isnull=True).last()
                        if log_entry and log_entry.company == user_company:
                            log_entry.actual_return_date = timezone.now().date()
                            log_entry.condition_in = condition
                            log_entry.save()
                            if 'damage' in condition.lower() or 'broken' in condition.lower():
                                asset.status = 'Maintenance'
                                Alert.objects.create(company=user_company, level='Warning', message=f"Asset '{asset.name}' requires maintenance.")
                            else:
                                asset.status = 'Available'
                            asset.save()
                    except SerializedAsset.DoesNotExist: pass # Ignore if asset not found for company
        
        messages.success(request, f"Processed returns for site {site.name}.")
        return redirect('asset-list')

    # GET request logic
    site_id = request.GET.get('site', None)
    assets_to_return, selected_site = None, None
    if site_id:
        selected_site = get_object_or_404(Site, pk=site_id, company=user_company)
        assets_to_return = SerializedAsset.objects.filter(
            company=user_company, status='Rented', 
            dispatchlog__site=selected_site,
            dispatchlog__actual_return_date__isnull=True
        ).distinct()
    context = {
        'sites': Site.objects.filter(company=user_company),
        'selected_site': selected_site,
        'assets_to_return': assets_to_return,
    }
    return render(request, 'rentals/bulk_site_return.html', context)

# --- Consumable Views ---
@login_required
def consumable_list_view(request):
    """Fetches and displays a list of consumable items with search, sort, pagination."""
    user_company = get_user_company(request)
    search_query = request.GET.get('q', '') # Define early
    sort_by = request.GET.get('sort', 'name') # Define early
    consumables = Consumable.objects.none() # Default empty
    consumable_list = Consumable.objects.none() # Default empty
    page_number = request.GET.get('page') # Define early

    if user_company:
        base_query = Consumable.objects.filter(company=user_company)

        # --- Sorting Logic ---
        valid_sort_fields = ['name', 'category', 'current_stock']
        if sort_by.strip('-') not in valid_sort_fields:
            sort_by = 'name' # Fallback
        # --- End Sorting Logic ---

        if search_query:
            consumable_list = base_query.filter(
                Q(name__icontains=search_query) |
                Q(category__icontains=search_query)
            ).order_by(sort_by) # Apply sort
        else:
            consumable_list = base_query.order_by(sort_by) # Apply sort

        # --- Pagination Logic ---
        paginator = Paginator(consumable_list, 10) # 10 items per page
        consumables = paginator.get_page(page_number)
        # --- End Pagination Logic ---

    context = {
        'consumables': consumables,
        'search_query': search_query,
        'current_sort': sort_by,
    }
    if 'HX-Request' in request.headers:
        return render(request, 'rentals/partials/consumable_table_rows.html', context)
    return render(request, 'rentals/consumable_list.html', context)

def issue_consumable_view(request):
    user_company = get_user_company(request)
    if not user_company: return redirect('home-dashboard')

    if request.method == 'POST':
        site_id = request.POST.get('site')
        site = get_object_or_404(Site, pk=site_id, company=user_company)
        items_issued = 0
        for key, quantity_issued in request.POST.items():
            if key.startswith('quantity_') and quantity_issued:
                consumable_id = key.split('_')[-1]
                quantity = int(quantity_issued)
                if quantity > 0:
                    try:
                        consumable = Consumable.objects.get(pk=consumable_id, company=user_company)
                        if consumable.current_stock >= quantity:
                            ConsumableLog.objects.create(
                                company=user_company, # Assign company
                                consumable=consumable, site=site, quantity_issued=quantity
                            )
                            consumable.current_stock -= quantity
                            consumable.save()
                            items_issued += 1
                        else:
                            messages.warning(request, f"Not enough stock for {consumable.name}.")
                    except Consumable.DoesNotExist: pass # Ignore invalid item ID
        if items_issued > 0: messages.success(request, f"Issued consumables to site {site.name}.")
        return redirect('consumable-list')

    context = {
        'consumables': Consumable.objects.filter(company=user_company),
        'sites': Site.objects.filter(company=user_company)
    }
    return render(request, 'rentals/issue_consumable.html', context)

@login_required
def add_stock_view(request, consumable_id):
    """Stock in consumables via a purchase order/bill (like QuickBooks)"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    consumable = get_object_or_404(Consumable, pk=consumable_id, company=user_company)
    
    if request.method == 'POST':
        # Get or create supplier
        supplier_name = request.POST.get('supplier_name', '').strip()
        if not supplier_name:
            messages.error(request, "Supplier name is required.")
            return redirect('add-stock', consumable_id=consumable_id)
        
        supplier, created = Supplier.objects.get_or_create(
            company=user_company,
            name=supplier_name,
            defaults={
                'contact_person': request.POST.get('contact_person', ''),
                'email': request.POST.get('supplier_email', ''),
                'phone': request.POST.get('supplier_phone', ''),
                'address': request.POST.get('supplier_address', ''),
            }
        )
        
        # Create purchase order/bill
        quantity = int(request.POST.get('quantity_added', 0))
        unit_cost = Decimal(request.POST.get('unit_cost', '0.00'))
        bill_number = request.POST.get('bill_number', '').strip()
        bill_date = request.POST.get('bill_date')
        due_date = request.POST.get('due_date') or None
        notes = request.POST.get('notes', '')
        
        if quantity <= 0:
            messages.error(request, "Quantity must be greater than 0.")
            return redirect('add-stock', consumable_id=consumable_id)
        
        # Create purchase order
        purchase_order = PurchaseOrder.objects.create(
            company=user_company,
            supplier=supplier,
            bill_number=bill_number,
            bill_date=bill_date if bill_date else timezone.now().date(),
            due_date=due_date if due_date else None,
            notes=notes,
            created_by=request.user
        )
        
        # Create line item
        PurchaseOrderLineItem.objects.create(
            purchase_order=purchase_order,
            item_type='consumable',
            consumable=consumable,
            quantity=quantity,
            unit_cost=unit_cost
        )
        
        # Update consumable stock
        consumable.current_stock += quantity
        consumable.save()
        
        messages.success(request, f"Stock added successfully via Bill #{purchase_order.bill_number or purchase_order.id}. {quantity} {consumable.get_unit_of_measure_display} added to {consumable.name}.")
        return redirect('consumable-list')
    
    # GET request - show form
    suppliers = Supplier.objects.filter(company=user_company).order_by('name')
    from datetime import date
    context = {
        'consumable': consumable,
        'suppliers': suppliers,
        'today': date.today(),
    }
    return render(request, 'rentals/add_stock.html', context)

# --- Customer Views ---

@login_required
def customer_list_view(request):
    """Fetches and displays a list of customers with search, sort, pagination."""
    user_company = get_user_company(request)
    search_query = request.GET.get('q', '') # Define early
    sort_by = request.GET.get('sort', 'name') # Define early
    customers = Customer.objects.none() # Default empty
    customer_list = Customer.objects.none() # Default empty
    page_number = request.GET.get('page') # Define early

    if user_company:
        base_query = Customer.objects.filter(company=user_company)

        # --- Sorting Logic ---
        valid_sort_fields = ['name', 'contact_info', 'is_on_watch_list']
        if sort_by.strip('-') not in valid_sort_fields:
            sort_by = 'name' # Fallback
        # --- End Sorting Logic ---

        if search_query:
            customer_list = base_query.filter(
                Q(name__icontains=search_query) | 
                Q(contact_info__icontains=search_query)
            ).order_by(sort_by) # Apply sort
        else:
            customer_list = base_query.order_by(sort_by) # Apply sort

        # --- Pagination Logic ---
        paginator = Paginator(customer_list, 10) # 10 customers per page
        customers = paginator.get_page(page_number)
        # --- End Pagination Logic ---

    context = {
        'customers': customers,
        'search_query': search_query,
        'current_sort': sort_by,
    }
    if 'HX-Request' in request.headers:
        return render(request, 'rentals/partials/customer_table_rows.html', context)
    return render(request, 'rentals/customer_list.html', context)

@login_required
def export_customers_view(request):
    """Export customers to Excel"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')

    # Get all customers for the company (respect search if provided)
    search_query = request.GET.get('q', '')
    customers_query = Customer.objects.filter(company=user_company)
    
    if search_query:
        customers_query = customers_query.filter(
            Q(name__icontains=search_query) | 
            Q(contact_info__icontains=search_query)
        )
    
    customers = customers_query.order_by('name')
    
    # Prepare the data for export
    data = []
    headers = ['Name', 'Contact Info', 'Watchlist Status', 'Watchlist Reason']
    
    for customer in customers:
        data.append([
            customer.name,
            customer.contact_info,
            'Yes' if customer.is_on_watch_list else 'No',
            customer.watch_list_reason if customer.watch_list_reason else ''
        ])

    # Export as Excel
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="customers_export.xlsx"'
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Customers"
    
    # Write headers
    for col, header in enumerate(headers, 1):
        ws.cell(row=1, column=col, value=header)
    
    # Write data
    for row, customer_data in enumerate(data, 2):
        for col, value in enumerate(customer_data, 1):
            ws.cell(row=row, column=col, value=value)
    
    # Style the header row
    header_font = Font(bold=True)
    for cell in ws[1]:
        cell.font = header_font
    
    # Auto-adjust column widths
    for column in ws.columns:
        max_length = 0
        column = list(column)
        for cell in column:
            try:
                if cell.value:
                    max_length = max(max_length, len(str(cell.value)))
            except:
                pass
        adjusted_width = min(max_length + 2, 50)
        ws.column_dimensions[column[0].column_letter].width = adjusted_width
    
    wb.save(response)
    return response

@login_required
def add_customer_view(request):
    user_company = get_user_company(request)
    if not user_company: 
        return redirect('home-dashboard')
    
    if request.method == 'POST':
        form = CustomerForm(request.POST, company=user_company)
        if form.is_valid():
            customer = form.save(commit=False)
            customer.company = user_company
            customer.save()
            messages.success(request, "Customer added successfully.")
            return redirect('customer-list')
        else:
            # Form validation errors will be displayed in template
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{field}: {error}")
    else:
        form = CustomerForm(company=user_company)
    
    return render(request, 'rentals/add_customer.html', {'form': form})

@login_required
def edit_customer_view(request, customer_id):
    user_company = get_user_company(request)
    customer = get_object_or_404(Customer, pk=customer_id, company=user_company)
    if request.method == 'POST':
        customer.name = request.POST.get('name')
        customer.contact_info = request.POST.get('contact_info')
        customer.save()
        messages.success(request, "Customer updated successfully.")
        return redirect('customer-list')
    context = {'customer': customer}
    return render(request, 'rentals/edit_customer.html', context)

@login_required
def delete_customer_view(request, customer_id):
    user_company = get_user_company(request)
    customer = get_object_or_404(Customer, pk=customer_id, company=user_company)
    if request.method == 'POST':
        customer_name = customer.name # Get name before deleting
        customer.delete()
        messages.success(request, f"Customer '{customer_name}' deleted successfully.")
        return redirect('customer-list')
    context = {'customer': customer}
    return render(request, 'rentals/delete_customer.html', context)

@login_required
def customer_detail_view(request, customer_id):
    user_company = get_user_company(request)
    customer = get_object_or_404(Customer, pk=customer_id, company=user_company)
    unreconciled_orders = RentalOrder.objects.filter(
        customer=customer, 
        company=user_company, # Ensure order also belongs to company
        is_fully_reconciled=False,
        is_finalized=True
    )
    
    # Get unreconciled dispatch logs for this customer (serialized assets with outstanding fees)
    # Get all dispatches that have been returned and have outstanding fees
    unreconciled_dispatches = DispatchLog.objects.filter(
        customer=customer,
        company=user_company,
        actual_return_date__isnull=False  # Only returned assets
    ).filter(
        # Has late fee that hasn't been fully reconciled
        (Q(late_fee_calculated__gt=0) & Q(is_late_fee_reconciled=False)) |
        # OR has replacement fee that hasn't been reconciled
        (Q(replacement_fee_charged__gt=0) & Q(is_damage_reconciled=False))
    ).order_by('-actual_return_date')
    
    # Get recent reconciliations for this customer
    recent_reconciliations = Reconciliation.objects.filter(
        customer=customer,
        company=user_company
    ).order_by('-date_reconciled')[:10]
    
    # Get active alerts for this customer
    customer_alerts = Alert.objects.filter(
        company=user_company,
        message__icontains=customer.name
    ).filter(is_resolved=False)[:5]
    
    # Get order history
    all_orders = RentalOrder.objects.filter(
        customer=customer,
        company=user_company,
        is_finalized=True
    ).order_by('-checkout_date')[:10]
    
    # Get all assets for replacement selection
    all_assets = SerializedAsset.objects.filter(
        company=user_company
    ).order_by('name', 'serial_number')
    
    # Get recent dispatch history for this customer (last 10, for reference)
    all_dispatches = DispatchLog.objects.filter(
        customer=customer,
        company=user_company
    ).order_by('-dispatch_date')[:10]
    
    context = {
        'customer': customer,
        'all_assets': all_assets,
        'all_dispatches': all_dispatches,  # Recent dispatch history
        'unreconciled_orders': unreconciled_orders,
        'unreconciled_dispatches': unreconciled_dispatches,
        'recent_reconciliations': recent_reconciliations,
        'customer_alerts': customer_alerts,
        'all_orders': all_orders,
    }
    return render(request, 'rentals/customer_detail.html', context)

# --- Employee Views ---

@login_required
def employee_list_view(request):
    from datetime import datetime
    
    # Initialize variables
    search_query = request.GET.get('q', '')
    sort_by = request.GET.get('sort', 'name')
    
    user_company = get_user_company(request)
    if not user_company:
        employee_list = Employee.objects.none()
        sites = Site.objects.none()
    else:
        base_query = Employee.objects.filter(company=user_company)
        if search_query:
            employee_list = base_query.filter(
                Q(name__icontains=search_query) | 
                Q(role__icontains=search_query)
            ).order_by(sort_by)
        else:
            employee_list = base_query.order_by(sort_by)
        
        # Get today's date for availability check
        today = datetime.now().date()
        
        # Add availability info to each employee
        for employee in employee_list:
            employee.is_available = employee.is_available_on_date(today)
            employee.current_assignments = employee.get_assignments_for_date(today)
        
        # Get all active sites for the company
        sites = Site.objects.filter(company=user_company)

    paginator = Paginator(employee_list, 10)
    page_number = request.GET.get('page')
    employees = paginator.get_page(page_number)
    context = {
        'employees': employees,
        'sites': sites,
        'search_query': search_query,
        'current_sort': sort_by,
        'today': datetime.now().date()
    }
    if 'HX-Request' in request.headers:
        return render(request, 'rentals/partials/employee_table_rows.html', context)
    return render(request, 'rentals/employee_list.html', context)

@login_required
def assign_employee_site_view(request):
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    if request.method == 'POST':
        employee_id = request.POST.get('employee_id')
        site_id = request.POST.get('site_id')
        is_primary = request.POST.get('is_primary') == 'true'
        notes = request.POST.get('notes', '')
        
        employee = get_object_or_404(Employee, pk=employee_id, company=user_company)
        site = get_object_or_404(Site, pk=site_id, company=user_company)
        
        # If this is a primary assignment, remove primary status from other assignments
        if is_primary:
            SiteAssignment.objects.filter(
                employee=employee,
                is_primary=True
            ).update(is_primary=False)
        
        # Create the new assignment
        SiteAssignment.objects.create(
            company=user_company,
            employee=employee,
            site=site,
            is_primary=is_primary,
            notes=notes
        )
        
        messages.success(request, f'{employee.name} assigned to {site.name}')
        return redirect('employee-list')
    
    return redirect('employee-list')

def add_employee_view(request):
    user_company = get_user_company(request)
    if not user_company: return redirect('home-dashboard')
    if request.method == 'POST':
        employee = Employee.objects.create(
            company=user_company, # Assign company
            name=request.POST.get('name'),
            role=request.POST.get('role'),
            billing_rate_to_client=Decimal(request.POST.get('billing_rate_to_client')),
            pay_structure=request.POST.get('pay_structure'),
            pay_rate=Decimal(request.POST.get('pay_rate'))
        )
        messages.success(request, "Employee added successfully.")
        return redirect('employee-list')
    available_roles = FunctionRole.objects.filter(company=user_company, is_active=True)
    return render(request, 'rentals/add_edit_employee.html', {'available_roles': available_roles}) # Use combined template

@login_required
def edit_employee_view(request, employee_id):
    user_company = get_user_company(request)
    employee = get_object_or_404(Employee, pk=employee_id, company=user_company)
    if request.method == 'POST':
        employee.name = request.POST.get('name')
        employee.role = request.POST.get('role')
        employee.billing_rate_to_client = Decimal(request.POST.get('billing_rate_to_client'))
        employee.pay_structure = request.POST.get('pay_structure')
        employee.pay_rate = Decimal(request.POST.get('pay_rate'))
        employee.save()
        messages.success(request, "Employee updated successfully.")
        return redirect('employee-list')
    available_roles = FunctionRole.objects.filter(company=user_company, is_active=True)
    context = {
        'employee': employee,
        'available_roles': available_roles
    }
    return render(request, 'rentals/add_edit_employee.html', context) # Use combined template

@login_required
def delete_employee_view(request, employee_id):
    user_company = get_user_company(request)
    employee = get_object_or_404(Employee, pk=employee_id, company=user_company)
    if request.method == 'POST':
        employee_name = employee.name
        employee.delete()
        messages.success(request, f"Employee '{employee_name}' deleted successfully.")
        return redirect('employee-list')
    context = {'employee': employee}
    return render(request, 'rentals/delete_employee.html', context)

# --- Alert & Reconciliation Views ---

@login_required
def alerts_list_view(request):
    user_company = get_user_company(request)
    if not user_company:
        alerts = Alert.objects.none()
    else:
        level_order = Case(When(level='Critical', then=0), When(level='Warning', then=1), When(level='Info', then=2), default=3)
        alerts = Alert.objects.filter(company=user_company, is_resolved=False).order_by(level_order, '-created_at')
    context = {'alerts': alerts}
    return render(request, 'rentals/alerts_list.html', context)

@login_required
def resolve_alert_view(request, alert_id):
    user_company = get_user_company(request)
    alert = get_object_or_404(Alert, pk=alert_id, company=user_company) # Filter fetch
    alert.is_resolved = True
    alert.save()
    messages.info(request, "Alert marked as resolved.")
    return redirect('alerts-list')

@login_required
def reconciliation_list_view(request):
    """Fetches and displays a list of reconciliation records with pagination and sorting."""
    user_company = get_user_company(request)
    # Define defaults early
    sort_by = request.GET.get('sort', '-date_reconciled') # Default sort newest first
    reconciliations = Reconciliation.objects.none() # Default empty
    reconciliation_list = Reconciliation.objects.none() # Default empty
    page_number = request.GET.get('page') # Define early

    if user_company:
        base_query = Reconciliation.objects.filter(company=user_company)

        # --- Sorting Logic ---
        valid_sort_fields = ['date_reconciled', 'customer__name', 'order__id', 'issue_type', 'reconciliation_type', 'amount_paid']
        sort_field_name = sort_by.strip('-')
        if sort_field_name not in valid_sort_fields:
            sort_by = '-date_reconciled' # Fallback
        # --- End Sorting Logic ---

        # Apply sorting (No search added here, but could be added similarly)
        reconciliation_list = base_query.order_by(sort_by)

        # --- Pagination Logic ---
        paginator = Paginator(reconciliation_list, 15) # Show 15 per page
        reconciliations = paginator.get_page(page_number)
        # --- End Pagination Logic ---

    # Context defined here, always available
    context = {
        'reconciliations': reconciliations,
        'current_sort': sort_by,
        # 'search_query': search_query, # Add if search is implemented
    }
    # Note: No HTMX live search added here, just standard pagination/sort
    return render(request, 'rentals/reconciliation_list.html', context)

@login_required
def reconcile_issue_view(request):
    user_company = get_user_company(request)
    if not user_company: return redirect('home-dashboard')
    
    if request.method == 'POST':
        customer_id = request.POST.get('customer_id')
        order_id = request.POST.get('order_id')
        customer = get_object_or_404(Customer, pk=customer_id, company=user_company)
        order = get_object_or_404(RentalOrder, pk=order_id, company=user_company, customer=customer)
        
        # ... (rest of the reconciliation logic from previous step, ensuring objects belong to company) ...
        # Ensure Reconciliation is saved with company=user_company
        # Ensure Alert resolution checks company
        
        # --- Start of existing logic ---
        issue_type = request.POST.get('issue_type')
        recon_type = request.POST.get('reconciliation_type')
        amount = Decimal(request.POST.get('amount_paid', '0.00'))
        notes = request.POST.get('notes')
        item_replaced_id = request.POST.get('item_replaced')
        quantity_replaced_str = request.POST.get('quantity_replaced', '0')
        quantity_replaced = int(quantity_replaced_str) if quantity_replaced_str.isdigit() else 0
        item_instance = None 

        if recon_type == 'Replacement' and item_replaced_id and quantity_replaced > 0:
            try:
                item_instance = Item.objects.get(pk=item_replaced_id, company=user_company) # Check company
                item_instance.current_stock += quantity_replaced
                item_instance.save()
            except Item.DoesNotExist: item_instance = None
        
        Reconciliation.objects.create(
            company=user_company, # Assign company
            customer=customer, order=order, issue_type=issue_type,
            reconciliation_type=recon_type, amount_paid=amount,
            quantity_replaced=quantity_replaced, item_replaced=item_instance, notes=notes
        )

        if recon_type == 'Payment':
            order.total_amount_paid += amount
            
            # Record income for rental order payment
            from ..services import record_rental_order_income
            try:
                # Determine breakdown (estimate if not provided)
                payment_method = request.POST.get('payment_method', 'cash')
                reference_number = request.POST.get('reference_number', '')
                notes_payment = request.POST.get('notes', '')
                
                # Estimate breakdown: if it's a fee payment, classify accordingly
                if issue_type == 'Late Fee':
                    record_rental_order_income(
                        rental_order=order,
                        amount=amount,
                        payment_method=payment_method,
                        base_rental=Decimal('0.00'),
                        late_fee=amount,
                        damage_fee=Decimal('0.00'),
                        recorded_by=request.user,
                        reference_number=reference_number,
                        notes=f"Late fee payment. {notes_payment}"
                    )
                elif issue_type == 'Damage Fee':
                    record_rental_order_income(
                        rental_order=order,
                        amount=amount,
                        payment_method=payment_method,
                        base_rental=Decimal('0.00'),
                        late_fee=Decimal('0.00'),
                        damage_fee=amount,
                        recorded_by=request.user,
                        reference_number=reference_number,
                        notes=f"Damage/replacement fee payment. {notes_payment}"
                    )
                else:
                    # Regular payment - calculate base rental
                    record_rental_order_income(
                        rental_order=order,
                        amount=amount,
                        payment_method=payment_method,
                        recorded_by=request.user,
                        reference_number=reference_number,
                        notes=notes_payment
                    )
            except Exception as e:
                import logging
                logger = logging.getLogger('rentals')
                logger.error(f'Error recording rental order income: {str(e)}', exc_info=True)
                # Don't fail the reconciliation if income recording fails
        
        if order.get_total_outstanding() <= 0: order.is_fully_reconciled = True
        else: order.is_fully_reconciled = False 
        order.save()

        has_other_outstanding_orders = (
            RentalOrder.objects.filter(
                customer=customer, company=user_company,
                is_fully_reconciled=False, is_finalized=True
            ).exists() or
            DispatchLog.objects.filter(
                customer=customer,
                company=user_company,
                actual_return_date__isnull=False
            ).filter(
                Q(late_fee_calculated__gt=0, is_late_fee_reconciled=False) |
                Q(replacement_fee_charged__gt=0, is_damage_reconciled=False)
            ).exists()
        ) 

        if has_other_outstanding_orders:
            customer.is_on_watch_list = True
            customer.watch_list_reason = "Outstanding issues remain across one or more orders." 
            customer.save()
        else:
            customer.is_on_watch_list = False
            customer.watch_list_reason = "All issues reconciled."
            customer.save()
        # --- End of existing logic ---

        messages.success(request, "Reconciliation logged successfully.")
        return redirect('customer-detail', customer_id=customer.id)
    
    return redirect('customer-list')

@login_required
def reconcile_dispatch_view(request):
    """Reconcile fees for a serialized asset dispatch (late fees or damage fees)"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    if request.method == 'POST':
        dispatch_log_id = request.POST.get('dispatch_log_id')
        customer_id = request.POST.get('customer_id')
        
        dispatch_log = get_object_or_404(DispatchLog, pk=dispatch_log_id, company=user_company)
        customer = get_object_or_404(Customer, pk=customer_id, company=user_company)
        
        reconcile_type = request.POST.get('reconcile_type')  # 'late_fee' or 'damage_fee'
        amount_paid = Decimal(request.POST.get('amount_paid', '0.00'))
        notes = request.POST.get('notes', '')
        
        if reconcile_type == 'late_fee':
            # Record income for late fee payment
            from ..services import record_asset_dispatch_fee_income
            payment_method = request.POST.get('payment_method', 'cash')
            reference_number = request.POST.get('reference_number', '')
            
            try:
                record_asset_dispatch_fee_income(
                    dispatch_log=dispatch_log,
                    amount=amount_paid,
                    fee_type='late_fee',
                    payment_method=payment_method,
                    recorded_by=request.user,
                    reference_number=reference_number,
                    notes=notes
                )
            except Exception as e:
                import logging
                logger = logging.getLogger('rentals')
                logger.error(f'Error recording dispatch late fee income: {str(e)}', exc_info=True)
                # Still update dispatch log even if income recording fails
                dispatch_log.late_fee_paid += amount_paid
                if dispatch_log.late_fee_paid >= dispatch_log.late_fee_calculated:
                    dispatch_log.is_late_fee_reconciled = True
                    dispatch_log.late_fee_paid = dispatch_log.late_fee_calculated
                dispatch_log.save()
            
            # Create reconciliation record
            Reconciliation.objects.create(
                company=user_company,
                customer=customer,
                order=None,  # No order for serialized asset dispatches
                dispatch_log=dispatch_log,
                issue_type='Late Fee',
                reconciliation_type='Payment',
                amount_paid=amount_paid,
                notes=f"Late fee for asset '{dispatch_log.asset.name}' (Serial: {dispatch_log.asset.serial_number}). {notes}"
            )
            
            messages.success(request, f"Late fee payment of ${amount_paid} recorded for {dispatch_log.asset.name}.")
            
        elif reconcile_type == 'damage_fee':
            reconciliation_type = request.POST.get('reconciliation_type', 'Payment')  # 'Payment' or 'Replacement'
            asset_replaced_id = request.POST.get('asset_replaced_id')
            
            if reconciliation_type == 'Payment':
                # Customer pays replacement cost
                if amount_paid >= dispatch_log.replacement_fee_charged:
                    # Record income for damage fee payment
                    from ..services import record_asset_dispatch_fee_income
                    payment_method = request.POST.get('payment_method', 'cash')
                    reference_number = request.POST.get('reference_number', '')
                    
                    try:
                        record_asset_dispatch_fee_income(
                            dispatch_log=dispatch_log,
                            amount=amount_paid,
                            fee_type='damage_fee',
                            payment_method=payment_method,
                            recorded_by=request.user,
                            reference_number=reference_number,
                            notes=notes
                        )
                    except Exception as e:
                        import logging
                        logger = logging.getLogger('rentals')
                        logger.error(f'Error recording dispatch damage fee income: {str(e)}', exc_info=True)
                        # Still update dispatch log even if income recording fails
                        dispatch_log.is_damage_reconciled = True
                        dispatch_log.save()
                    
                    # Create reconciliation record
                    Reconciliation.objects.create(
                        company=user_company,
                        customer=customer,
                        order=None,
                        dispatch_log=dispatch_log,
                        issue_type='Damage Fee',
                        reconciliation_type='Payment',
                        amount_paid=amount_paid,
                        notes=f"Damage/replacement fee paid for asset '{dispatch_log.asset.name}' (Serial: {dispatch_log.asset.serial_number}). {notes}"
                    )
                    
                    messages.success(request, f"Damage fee of ${amount_paid} paid and reconciled for {dispatch_log.asset.name}.")
                else:
                    messages.error(request, f"Payment amount (${amount_paid}) is less than the damage fee (${dispatch_log.replacement_fee_charged}).")
                    return redirect('customer-detail', customer_id=customer_id)
            
            elif reconciliation_type == 'Replacement':
                # Customer replaces the asset
                if asset_replaced_id:
                    try:
                        replacement_asset = get_object_or_404(SerializedAsset, pk=asset_replaced_id, company=user_company)
                        dispatch_log.is_damage_reconciled = True
                        dispatch_log.save()
                        
                        # Create reconciliation record
                        Reconciliation.objects.create(
                            company=user_company,
                            customer=customer,
                            order=None,
                            dispatch_log=dispatch_log,
                            issue_type='Damage Fee',
                            reconciliation_type='Replacement',
                            amount_paid=Decimal('0.00'),
                            asset_replaced=replacement_asset,
                            notes=f"Asset replaced by customer for '{dispatch_log.asset.name}' (Serial: {dispatch_log.asset.serial_number}). Replacement: {replacement_asset.name} (Serial: {replacement_asset.serial_number}). {notes}"
                        )
                        
                        messages.success(request, f"Asset replacement recorded. Customer replaced '{dispatch_log.asset.name}' with '{replacement_asset.name}'.")
                    except Exception as e:
                        messages.error(request, f"Error recording asset replacement: {str(e)}")
                        return redirect('customer-detail', customer_id=customer_id)
                else:
                    messages.error(request, "Please select a replacement asset.")
                    return redirect('customer-detail', customer_id=customer_id)
        
        # Check if customer has other outstanding fees
        has_other_outstanding = (
            RentalOrder.objects.filter(
                customer=customer, 
                company=user_company,
                is_fully_reconciled=False, 
                is_finalized=True
            ).exists() or
            DispatchLog.objects.filter(
                customer=customer,
                company=user_company,
                actual_return_date__isnull=False
            ).filter(
                Q(late_fee_calculated__gt=0, is_late_fee_reconciled=False) |
                Q(replacement_fee_charged__gt=0, is_damage_reconciled=False)
            ).exists()
        )
        
        if not has_other_outstanding:
            customer.is_on_watch_list = False
            customer.watch_list_reason = "All issues reconciled."
            customer.save()
        
        return redirect('customer-detail', customer_id=customer_id)
    
    return redirect('customer-list')

# --- Site Views ---

@login_required
def site_list_view(request):
    user_company = get_user_company(request)
    if not user_company:
        site_list = Site.objects.none()
    else:
        base_query = Site.objects.filter(company=user_company).prefetch_related(
            Prefetch(
                'assigned_employees',
                queryset=Employee.objects.select_related('company')
            ),
            'siteassignment_set'
        )
        search_query = request.GET.get('q', '')
        sort_by = request.GET.get('sort', 'name')
        
        if search_query:
            site_list = base_query.filter(
                Q(name__icontains=search_query) |
                Q(location__icontains=search_query) |
                Q(contact_person__icontains=search_query) |
                Q(assigned_employees__name__icontains=search_query)
            ).distinct().order_by(sort_by)
        else:
            site_list = base_query.order_by(sort_by)

    paginator = Paginator(site_list, 12)  # Show 12 sites per page
    page_number = request.GET.get('page')
    sites = paginator.get_page(page_number)
    
    context = {
        'sites': sites,
        'search_query': search_query,
        'current_sort': sort_by
    }
    
    if 'HX-Request' in request.headers:
        return render(request, 'rentals/partials/site_table_rows.html', context)
    return render(request, 'rentals/site_list.html', context)

@login_required
def add_site_view(request):
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')

    # Get available employees for assignment
    available_employees = Employee.objects.filter(
        company=user_company,
        is_active=True
    ).select_related().order_by('name')

    if request.method == 'POST':
        site = Site.objects.create(
            company=user_company,
            name=request.POST.get('name'),
            location=request.POST.get('location'),
            contact_person=request.POST.get('contact_person'),
            contact_info=request.POST.get('contact_info'),
            notes=request.POST.get('notes')
        )

        # Handle employee assignments
        assigned_employees = request.POST.getlist('assigned_employees')
        primary_employees = request.POST.getlist('primary_employees')

        for employee_id in assigned_employees:
            try:
                employee = Employee.objects.get(pk=employee_id, company=user_company)
                is_primary = employee_id in primary_employees

                # If this is a primary assignment, remove primary status from other assignments
                if is_primary:
                    SiteAssignment.objects.filter(
                        employee=employee,
                        is_primary=True
                    ).update(is_primary=False)

                # Create the new assignment
                SiteAssignment.objects.create(
                    company=user_company,
                    site=site,
                    employee=employee,
                    is_primary=is_primary
                )
            except Employee.DoesNotExist:
                messages.warning(request, f"Employee with ID {employee_id} not found.")
                continue

        messages.success(request, f"Site '{site.name}' created successfully!")
        return redirect('site-list')
    
    context = {
        'available_employees': available_employees,
        'site': None  # Explicitly set site to None for add view
    }
    return render(request, 'rentals/add_edit_site.html', context)

@login_required
def edit_site_view(request, site_id):
    user_company = get_user_company(request)
    site = get_object_or_404(Site, pk=site_id, company=user_company)

    # Get available employees for assignment
    available_employees = Employee.objects.filter(
        company=user_company,
        is_active=True
    ).select_related().prefetch_related('siteassignment_set').order_by('name')

    if request.method == 'POST':
        site.name = request.POST.get('name')
        site.location = request.POST.get('location')
        site.contact_person = request.POST.get('contact_person')
        site.contact_info = request.POST.get('contact_info')
        site.notes = request.POST.get('notes')
        site.save()

        # Handle employee assignments
        assigned_employees = request.POST.getlist('assigned_employees')
        primary_employees = request.POST.getlist('primary_employees')

        # Remove existing assignments not in the new list
        site.siteassignment_set.exclude(employee_id__in=assigned_employees).delete()

        # Update or create assignments
        for employee_id in assigned_employees:
            try:
                employee = Employee.objects.get(pk=employee_id, company=user_company)
                is_primary = employee_id in primary_employees

                # If this is a primary assignment, remove primary status from other assignments
                if is_primary:
                    SiteAssignment.objects.filter(
                        employee=employee,
                        is_primary=True
                    ).update(is_primary=False)

                # Update or create the assignment
                SiteAssignment.objects.update_or_create(
                    company=user_company,
                    site=site,
                    employee=employee,
                    defaults={'is_primary': is_primary}
                )
            except Employee.DoesNotExist:
                messages.warning(request, f"Employee with ID {employee_id} not found.")
        
        messages.success(request, f"Site '{site.name}' updated successfully!")
        return redirect('site-list')
    
    context = {
        'site': site,
        'available_employees': available_employees
    }
    return render(request, 'rentals/add_edit_site.html', context)

@login_required
def delete_site_view(request, site_id):
    user_company = get_user_company(request)
    site = get_object_or_404(Site, pk=site_id, company=user_company)

    if request.method == 'POST':
        site_name = site.name
        site.delete()
        messages.success(request, f"Site '{site_name}' deleted successfully!")
        return redirect('site-list')

    context = {'site': site}
    return render(request, 'rentals/delete_site.html', context)

# --- Function Management Views ---

@login_required
def function_list_view(request):
    # Initialize search query
    search_query = request.GET.get('q', '')
    
    user_company = get_user_company(request)
    if not user_company:
        functions = Function.objects.none()
    else:
        base_query = Function.objects.filter(company=user_company)
        
        if search_query:
            functions = base_query.filter(
                Q(name__icontains=search_query) |
                Q(client_name__icontains=search_query) |
                Q(location__icontains=search_query)
            ).order_by('-date', '-time')
        else:
            functions = base_query.order_by('-date', '-time')

    # Check if this is accessed from booking creation
    for_booking = request.GET.get('for_booking', '0') == '1'
    
    context = {
        'functions': functions,
        'search_query': search_query,
        'for_booking': for_booking,
    }
    
    if 'HX-Request' in request.headers:
        return render(request, 'rentals/partials/function_grid.html', context)
    return render(request, 'rentals/function_list.html', context)

@login_required
def function_detail_view(request, function_id):
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    
    # Get available employees and roles for assignments
    available_employees = Employee.objects.filter(company=user_company, is_active=True)
    available_roles = FunctionRole.objects.filter(company=user_company, is_active=True)
    
    # Get assigned items and assets (all statuses for display)
    from ..models import (
        FunctionItemAssignment, FunctionExpense, FunctionChecklistItem,
        FunctionActivity, FunctionSignature
    )
    item_assignments = FunctionItemAssignment.objects.filter(
        function=function,
        company=user_company
    ).select_related('item', 'asset', 'dispatched_by').order_by('item_type', 'id')
    
    # Check if there are any items/assets that can be returned (only booked/dispatched)
    has_returnable_items = item_assignments.filter(
        status__in=['booked', 'dispatched']
    ).exists()
    
    # Check if there are items that can be dispatched (only booked)
    has_dispatchable_items = item_assignments.filter(status='booked').exists()
    
    # Get expenses
    expenses = FunctionExpense.objects.filter(
        function=function,
        company=user_company
    ).order_by('-expense_date', '-created_at')
    
    # Get checklist items
    checklist_items = FunctionChecklistItem.objects.filter(
        function=function,
        company=user_company
    ).order_by('id')
    checklist_completion_percentage = (
        (checklist_items.filter(is_completed=True).count() / checklist_items.count() * 100)
        if checklist_items.exists() else 0
    )
    
    # Get activities (timeline)
    activities = FunctionActivity.objects.filter(
        function=function,
        company=user_company
    ).select_related('created_by').order_by('-created_at')[:20]  # Last 20 activities
    
    # Get signatures
    signatures = FunctionSignature.objects.filter(
        function=function,
        company=user_company
    ).order_by('-signed_at')
    
    context = {
        'function': function,
        'available_employees': available_employees,
        'available_roles': available_roles,
        'item_assignments': item_assignments,
        'has_returnable_items': has_returnable_items,
        'has_dispatchable_items': has_dispatchable_items,
        'expenses': expenses,
        'checklist_items': checklist_items,
        'checklist_completion_percentage': checklist_completion_percentage,
        'activities': activities,
        'signatures': signatures,
    }
    return render(request, 'rentals/function_detail.html', context)

@login_required
def function_create_view(request):
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')

    # Get available employees and roles for assignments
    available_employees = Employee.objects.filter(
        company=user_company, 
        is_active=True
    ).select_related('company')
    
    # Get active roles and create a mapping
    available_roles = FunctionRole.objects.filter(company=user_company, is_active=True)
    
    # Ensure each employee's role exists in FunctionRole
    for employee in available_employees:
        if employee.role:  # If employee has a role assigned
            # Try to find or create the role
            role, created = FunctionRole.objects.get_or_create(
                company=user_company,
                name=employee.role,
                defaults={
                    'description': f'Role for {employee.role}',
                    'is_active': True
                }
            )
            if created:
                available_roles = FunctionRole.objects.filter(company=user_company, is_active=True)

    if request.method == 'POST':
        # Create the function
        function = Function.objects.create(
            company=user_company,
            name=request.POST.get('name'),
            date=request.POST.get('date'),
            time=request.POST.get('time'),
            location=request.POST.get('location'),
            client_name=request.POST.get('client_name'),
            client_contact=request.POST.get('client_contact'),
            notes=request.POST.get('notes')
        )

        # Handle employee assignments
        selected_employees = request.POST.getlist('selected_employees')
        for employee_id in selected_employees:
            role_id = request.POST.get(f'roles_{employee_id}')
            if role_id:
                employee = get_object_or_404(Employee, pk=employee_id, company=user_company)
                role = get_object_or_404(FunctionRole, pk=role_id, company=user_company)
                
                # Check if employee is available
                if not employee.is_available_on_date(function.date):
                    existing_assignments = employee.get_assignments_for_date(function.date)
                    conflict_details = ", ".join([f"{a.function.name} ({a.role.name})" for a in existing_assignments])
                    messages.warning(request, f"{employee.name} is already assigned to: {conflict_details}")
                    continue
                
                # Create the assignment
                FunctionAssignment.objects.create(
                    company=user_company,
                    function=function,
                    employee=employee,
                    role=role,
                    start_time=function.time  # Default to function start time
                )

        messages.success(request, 'Function created successfully!')
        
        # If accessed from booking creation, redirect to booking creation with function_id
        for_booking = request.GET.get('for_booking', '0') == '1' or request.POST.get('for_booking') == '1'
        if for_booking:
            return redirect(f"{reverse('create-booking')}?function_id={function.id}")
        
        return redirect('function-detail', function_id=function.id)
    
    context = {
        'available_employees': available_employees,
        'available_roles': available_roles
    }
    return render(request, 'rentals/function_form.html', context)

@login_required
def function_edit_view(request, function_id):
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)

    if request.method == 'POST':
        function.name = request.POST.get('name')
        function.date = request.POST.get('date')
        function.time = request.POST.get('time')
        function.location = request.POST.get('location')
        function.client_name = request.POST.get('client_name')
        function.client_contact = request.POST.get('client_contact')
        function.notes = request.POST.get('notes')
        function.status = request.POST.get('status')
        function.save()
        
        messages.success(request, 'Function updated successfully!')
        return redirect('function-detail', function_id=function.id)
    
    context = {'function': function}
    return render(request, 'rentals/function_form.html', context)

@login_required
def function_add_assignment_view(request, function_id):
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    
    if request.method == 'POST':
        employee = get_object_or_404(Employee, pk=request.POST.get('employee'), company=user_company)
        role = get_object_or_404(FunctionRole, pk=request.POST.get('role'), company=user_company)
        
        FunctionAssignment.objects.create(
            company=user_company,
            function=function,
            employee=employee,
            role=role,
            start_time=request.POST.get('start_time')
        )
        messages.success(request, f'{employee.name} assigned as {role.name}')
    
    return redirect('function-detail', function_id=function.id)

@login_required
def function_report_issue_view(request, function_id):
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    
    if request.method == 'POST':
        FunctionIssue.objects.create(
            company=user_company,
            function=function,
            reported_by=request.user.employee,  # Assuming user has an employee profile
            title=request.POST.get('title'),
            description=request.POST.get('description'),
            severity=request.POST.get('severity')
        )
        messages.success(request, 'Issue reported successfully')
    
    return redirect('function-detail', function_id=function.id)

@login_required
def function_add_item_view(request, function_id):
    """Add an item or asset to a function"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    
    if request.method == 'POST':
        item_type = request.POST.get('item_type')
        item_id = request.POST.get('item_id')
        asset_id = request.POST.get('asset_id')
        quantity = int(request.POST.get('quantity', 1))
        notes = request.POST.get('notes', '')
        
        if item_type == 'item' and item_id:
            item = get_object_or_404(Item, pk=item_id, company=user_company)
            # Check if already assigned
            existing = FunctionItemAssignment.objects.filter(
                function=function,
                item=item,
                status__in=['booked', 'dispatched']
            ).exists()
            if existing:
                messages.warning(request, f"{item.name} is already assigned to this function.")
            else:
                FunctionItemAssignment.objects.create(
                    company=user_company,
                    function=function,
                    item_type='item',
                    item=item,
                    quantity=quantity,
                    notes=notes,
                    status='booked'
                )
                messages.success(request, f"{quantity}x {item.name} added to function.")
        
        elif item_type == 'asset' and asset_id:
            asset = get_object_or_404(SerializedAsset, pk=asset_id, company=user_company)
            # Check if already assigned
            existing = FunctionItemAssignment.objects.filter(
                function=function,
                asset=asset,
                status__in=['booked', 'dispatched']
            ).exists()
            if existing:
                messages.warning(request, f"{asset.name} is already assigned to this function.")
            else:
                FunctionItemAssignment.objects.create(
                    company=user_company,
                    function=function,
                    item_type='asset',
                    asset=asset,
                    quantity=1,
                    notes=notes,
                    status='booked'
                )
                messages.success(request, f"{asset.name} added to function.")
        
        return redirect('function-detail', function_id=function.id)
    
    # GET request - show form
    items = Item.objects.filter(company=user_company).order_by('name')
    assets = SerializedAsset.objects.filter(company=user_company, status='Available').order_by('name')
    
    context = {
        'function': function,
        'items': items,
        'assets': assets,
    }
    return render(request, 'rentals/function_add_item.html', context)

@login_required
def function_remove_item_view(request, function_id, assignment_id):
    """Remove an item or asset assignment from a function"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    assignment = get_object_or_404(
        FunctionItemAssignment,
        pk=assignment_id,
        function=function,
        company=user_company
    )
    
    if request.method == 'POST':
        item_name = assignment.get_item_name()
        assignment.status = 'cancelled'
        assignment.save()
        messages.success(request, f"{item_name} removed from function.")
        return redirect('function-detail', function_id=function.id)
    
    context = {
        'function': function,
        'assignment': assignment,
    }
    return render(request, 'rentals/function_remove_item.html', context)

@login_required
def function_return_item_view(request, function_id, assignment_id):
    """Mark an item or asset as returned from a function"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    assignment = get_object_or_404(
        FunctionItemAssignment,
        pk=assignment_id,
        function=function,
        company=user_company,
        status__in=['booked', 'dispatched']  # Only can return if not already returned
    )
    
    if request.method == 'POST':
        item_name = assignment.get_item_name()
        
        # Update assignment status
        assignment.status = 'returned'
        assignment.save()
        
        # Restore stock for inventory items
        if assignment.item_type == 'item' and assignment.item:
            assignment.item.current_stock += assignment.quantity
            assignment.item.save()
            messages.success(request, f"{assignment.quantity}x {assignment.item.name} returned. Stock restored.")
        
        # Mark asset as available if it was dispatched
        elif assignment.item_type == 'asset' and assignment.asset:
            if assignment.asset.status != 'Available':
                assignment.asset.status = 'Available'
                assignment.asset.save()
            messages.success(request, f"{assignment.asset.name} returned and marked as available.")
        
        return redirect('function-detail', function_id=function.id)
    
    context = {
        'function': function,
        'assignment': assignment,
    }
    return render(request, 'rentals/function_return_item.html', context)

@login_required
def function_bulk_return_view(request, function_id):
    """Bulk return all items/assets from a function"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    
    if request.method == 'POST':
        # Get all assignments that can be returned
        assignments = FunctionItemAssignment.objects.filter(
            function=function,
            company=user_company,
            status__in=['booked', 'dispatched']
        )
        
        items_returned = 0
        assets_returned = 0
        
        for assignment in assignments:
            assignment.status = 'returned'
            assignment.save()
            
            # Restore stock for inventory items
            if assignment.item_type == 'item' and assignment.item:
                assignment.item.current_stock += assignment.quantity
                assignment.item.save()
                items_returned += 1
            
            # Mark asset as available
            elif assignment.item_type == 'asset' and assignment.asset:
                if assignment.asset.status != 'Available':
                    assignment.asset.status = 'Available'
                    assignment.asset.save()
                assets_returned += 1
        
        if items_returned > 0 or assets_returned > 0:
            messages.success(
                request,
                f"Successfully returned {items_returned} item(s) and {assets_returned} asset(s) from function."
            )
        else:
            messages.info(request, "No items/assets to return.")
        
        return redirect('function-detail', function_id=function.id)
    
    # GET request - show confirmation
    assignments = FunctionItemAssignment.objects.filter(
        function=function,
        company=user_company,
        status__in=['booked', 'dispatched']
    ).select_related('item', 'asset')
    
    context = {
        'function': function,
        'assignments': assignments,
    }
    return render(request, 'rentals/function_bulk_return.html', context)

# --- Report Views ---

@login_required
def site_report_view(request):
    user_company = get_user_company(request)
    if not user_company:
        sites = Site.objects.none()
        selected_site, dispatch_logs, consumable_logs = None, None, None
    else:
        sites = Site.objects.filter(company=user_company)
        selected_site, dispatch_logs, consumable_logs = None, None, None
        start_date_str = request.GET.get('start_date')
        end_date_str = request.GET.get('end_date')
        site_id = request.GET.get('site')

        if site_id and start_date_str and end_date_str:
            selected_site = get_object_or_404(Site, pk=site_id, company=user_company) # Filter site fetch
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            dispatch_logs = DispatchLog.objects.filter(
                company=user_company, site=selected_site, # Filter logs
                dispatch_date__date__gte=start_date, 
                dispatch_date__date__lte=end_date
            )
            consumable_logs = ConsumableLog.objects.filter(
                company=user_company, site=selected_site, # Filter logs
                date_issued__date__gte=start_date, 
                date_issued__date__lte=end_date
            )

    context = {
        'sites': sites, 'selected_site': selected_site,
        'dispatch_logs': dispatch_logs, 'consumable_logs': consumable_logs,
        'start_date_str': start_date_str, 'end_date_str': end_date_str,
    }
    return render(request, 'rentals/site_report.html', context)

# --- Legacy / API Views ---
# These need similar login_required and company filtering if you keep them active

# @login_required 
# def transaction_detail_view(request, transaction_id): ... check company ...
# @login_required 
# def process_return_view(request, transaction_id): ... check company ...

# --- For API Views, use rest_framework's permission classes instead of decorator ---
# from rest_framework.permissions import IsAuthenticated
# Add permission_classes = [IsAuthenticated] to @api_view decorator or ViewSet

# Example for one API view (apply similarly to others)
# @api_view(['GET'])
# @permission_classes([IsAuthenticated]) # Use DRF permissions for APIs
# def get_transaction_cost_view(request, transaction_id):
#     user_company = get_user_company(request)
#     transaction = get_object_or_404(LegacyTransaction, pk=transaction_id, company=user_company)
#     # ... rest of logic ...
#     return Response(cost_summary, status=status.HTTP_200_OK)

@login_required
def add_consumable_view(request):
    """Handles adding a new consumable type."""
    user_company = get_user_company(request)
    if not user_company: return redirect('home-dashboard')

    if request.method == 'POST':
        Consumable.objects.create(
            company=user_company, # Assign company
            name=request.POST.get('name'),
            category=request.POST.get('category'),
            unit_of_measure=request.POST.get('unit_of_measure', 'piece'),
            current_stock=int(request.POST.get('current_stock', 0))
        )
        messages.success(request, "Consumable type added successfully.")
        return redirect('consumable-list')
        
    return render(request, 'rentals/add_edit_consumable.html')

@login_required
def edit_consumable_view(request, consumable_id):
    """Handles editing an existing consumable type."""
    user_company = get_user_company(request)
    consumable = get_object_or_404(Consumable, pk=consumable_id, company=user_company)

    if request.method == 'POST':
        consumable.name = request.POST.get('name')
        consumable.category = request.POST.get('category')
        consumable.unit_of_measure = request.POST.get('unit_of_measure', 'piece')
        # Note: We don't usually edit current_stock here, use 'Add Stock' feature
        consumable.save()
        messages.success(request, "Consumable type updated successfully.")
        return redirect('consumable-list')
        
    context = {'consumable': consumable}
    return render(request, 'rentals/add_edit_consumable.html', context)

@login_required
def delete_consumable_view(request, consumable_id):
    """Handles deleting a consumable type."""
    user_company = get_user_company(request)
    consumable = get_object_or_404(Consumable, pk=consumable_id, company=user_company)

    if request.method == 'POST':
        consumable_name = consumable.name
        consumable.delete()
        messages.success(request, f"Consumable type '{consumable_name}' deleted.")
        return redirect('consumable-list')
        
    context = {'consumable': consumable}
    return render(request, 'rentals/delete_consumable.html', context)

@login_required
def reporting_dashboard_view(request):
    """
    Fetches aggregated data and displays the main reporting dashboard with charts.
    """
    user_company = get_user_company(request)
    if not user_company:
        return render(request, 'rentals/reporting_dashboard.html', {'no_company': True})

    # --- Chart 1: Asset Status (Bar Chart) ---
    asset_status_data = SerializedAsset.objects.filter(company=user_company)\
        .values('status')\
        .annotate(count=Count('status'))\
        .order_by('status')

    asset_labels = [item['status'] for item in asset_status_data]
    asset_counts = [item['count'] for item in asset_status_data]

    # Prepare data for Chart.js
    asset_data_json = json.dumps({
        'labels': asset_labels,
        'data': asset_counts,
    }, cls=DjangoJSONEncoder)

    # --- Chart 2: Rentals per Customer (Pie Chart) ---
    # Get top 10 customers, group others as "Other"
    customer_rental_data = RentalOrder.objects.filter(company=user_company)\
        .values('customer__name')\
        .annotate(count=Count('id'))\
        .order_by('-count')
    
    customer_labels = [item['customer__name'] for item in customer_rental_data[:10]]
    customer_counts = [item['count'] for item in customer_rental_data[:10]]
    
    # Group the rest
    if len(customer_rental_data) > 10:
        customer_labels.append('Other')
        customer_counts.append(sum(item['count'] for item in customer_rental_data[10:]))

    customer_data_json = json.dumps({
        'labels': customer_labels,
        'data': customer_counts,
    }, cls=DjangoJSONEncoder)

    context = {
        'asset_data_json': asset_data_json,
        'customer_data_json': customer_data_json,
        'total_assets': SerializedAsset.objects.filter(company=user_company).count(),
        'total_orders': RentalOrder.objects.filter(company=user_company).count(),
    }
    return render(request, 'rentals/reporting_dashboard.html', context)
@login_required
def send_verification_email(user, request=None):
    """Helper function to send verification email"""
    token = EmailVerificationToken.objects.create(user=user)
    
    verification_url = f"{settings.SITE_URL}/verify-email/{token.token}/"
    
    context = {
        'user': user,
        'verification_url': verification_url,
        'site_name': settings.SITE_NAME
    }
    
    html_message = render_to_string('registration/email/verify_email.html', context)
    plain_message = strip_tags(html_message)
    
    send_mail(
        f'Verify your {settings.SITE_NAME} account',
        plain_message,
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        html_message=html_message,
        fail_silently=False,
    )

def verify_email(request, token):
    """Handle email verification"""
    try:
        verification_token = EmailVerificationToken.objects.get(token=token)
        if verification_token.is_valid():
            user = verification_token.user
            profile = user.profile
            profile.email_verified = True
            profile.save()
            
            # Delete the used token
            verification_token.delete()
            
            return render(request, 'registration/email_verification_success.html')
        else:
            error_message = "This verification link has expired."
            verification_token.delete()  # Clean up expired token
    except EmailVerificationToken.DoesNotExist:
        error_message = "Invalid verification link."
    
    return render(request, 'registration/email_verification_failed.html', {
        'error_message': error_message
    })

@login_required
def resend_verification(request):
    """Resend verification email"""
    if request.method == 'POST':
        user = request.user
        # Delete any existing tokens
        EmailVerificationToken.objects.filter(user=user).delete()
        # Send new verification email
        send_verification_email(user, request)
        messages.success(request, "Verification email has been resent. Please check your inbox.")
    return redirect('home-dashboard')

def create_company_view(request):
    user_company = get_user_company(request) 
    if user_company: 
        messages.info(request, f"You are already associated with company: {user_company.name}.")
        return redirect('home-dashboard')

    if request.method == 'POST':
        company_name = request.POST.get('name')
        email = request.POST.get('email')
        phone = request.POST.get('phone')
        address = request.POST.get('address')
        currency = request.POST.get('currency')

        if company_name: 
            try:
                # Create the company
                new_company = Company.objects.create(
                    name=company_name,
                    email=email,
                    phone=phone,
                    address=address,
                    currency=currency
                )

                # Link profile to company
                profile = request.user.profile 
                profile.company = new_company
                profile.save()

                # --- NEW: Create Company Admin group if it doesn't exist and assign to creator ---
                admin_group, created = Group.objects.get_or_create(name='Company Admin')
                request.user.groups.add(admin_group) # Add user to the group
                # --- END NEW ---

                messages.success(request, f"Company '{company_name}' created successfully!")
                return redirect('home-dashboard') 
            except Exception as e: 
                messages.error(request, f"Could not create company: {e}")
        else:
            messages.error(request, "Company name cannot be empty.")

    context = {
        'currency_choices': Company.CURRENCY_CHOICES
    }
    return render(request, 'rentals/create_company.html', context)

@login_required
def select_plan_view(request):
    # Redirect if user already has a company
    profile = request.user.profile
    if profile.company:
        return redirect('home-dashboard')

    if request.method == 'POST':
        plan_id = request.POST.get('plan_id')
        try:
            selected_plan = SubscriptionPlan.objects.get(pk=plan_id)
            # Temporarily store the chosen plan ID (e.g., in session or profile)
            # For simplicity now, let's just proceed assuming a plan was chosen.
            # In a real app, you'd save this choice.
            return redirect('create-company') 
        except SubscriptionPlan.DoesNotExist:
            messages.error(request, "Invalid plan selected.")

    context = {
        'plans': SubscriptionPlan.objects.all()
    }
    return render(request, 'rentals/select_plan.html', context)

@login_required
def import_customers_view(request):
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "You must belong to a company to import customers.")
        return redirect('home-dashboard')

    if request.method == 'POST':
        file = request.FILES.get('customer_file')
        if not file:
            messages.error(request, "No file was uploaded.")
            return redirect('import-customers')

        try:
            # Read the file based on its extension
            if file.name.endswith('.csv'):
                # Read CSV data directly from the uploaded file's memory
                csv_data = io.StringIO(file.read().decode('utf-8'))
                df = pd.read_csv(csv_data)
            elif file.name.endswith(('.xls', '.xlsx')):
                # Read Excel data directly from the uploaded file's memory
                df = pd.read_excel(file)
            else:
                messages.error(request, "Unsupported file format. Please upload CSV or Excel.")
                return redirect('import-customers')

            # Assume columns are named 'Name' and 'Contact Info' (case-insensitive)
            df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_') # Clean column names

            required_columns = ['name', 'contact_info']
            if not all(col in df.columns for col in required_columns):
                messages.error(request, "File must contain columns named 'Name' and 'Contact Info'.")
                return redirect('import-customers')

            imported_count = 0
            skipped_count = 0
            for index, row in df.iterrows():
                name = row.get('name')
                contact = row.get('contact_info')

                # Basic validation: Skip rows with missing name or contact
                if pd.isna(name) or pd.isna(contact) or not name or not contact:
                    skipped_count += 1
                    continue 

                # Create customer (use get_or_create to avoid duplicates based on name within the company)
                customer, created = Customer.objects.get_or_create(
                    company=user_company,
                    name=str(name).strip(), # Convert to string and strip whitespace
                    defaults={'contact_info': str(contact).strip()} # Only set contact if creating
                )
                if created:
                    imported_count += 1
                else:
                    # Optionally update contact info if customer already existed?
                    # customer.contact_info = str(contact).strip()
                    # customer.save()
                    skipped_count +=1 # Count as skipped if already exists

            messages.success(request, f"Successfully imported {imported_count} new customers. Skipped {skipped_count} rows (missing data or duplicates).")
            return redirect('customer-list')

        except Exception as e:
            messages.error(request, f"An error occurred during import: {e}")
            return redirect('import-customers')

    # If GET request, just show the upload form
    return render(request, 'rentals/import_customers.html')


@login_required
def import_items_view(request):
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Company required.")
        return redirect('home-dashboard')

    if request.method == 'POST':
        file = request.FILES.get('item_file')
        if not file:
            messages.error(request, "No file uploaded.")
            return redirect('import-items')

        try:
            # Read file using pandas
            if file.name.endswith('.csv'):
                df = pd.read_csv(io.StringIO(file.read().decode('utf-8')))
            elif file.name.endswith(('.xls', '.xlsx')):
                df = pd.read_excel(file)
            else:
                messages.error(request, "Unsupported format. Use CSV or Excel.")
                return redirect('import-items')

            # Clean column names (lowercase, underscore spaces)
            df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')

            required = ['name', 'category', 'current_stock', 'daily_rental_rate', 'unit_replacement_cost', 'unit_of_measure', 'unit_cost']
            optional = ['low_stock_threshold']

            # Check if all required columns exist
            missing_cols = [col for col in required if col not in df.columns]
            if missing_cols:
                messages.error(request, f"Missing required columns: {', '.join(missing_cols)}")
                return redirect('import-items')

            imported_count = 0
            updated_count = 0
            skipped_count = 0

            for index, row in df.iterrows():
                name = row.get('name')
                # Basic check for required data presence
                if pd.isna(name) or not str(name).strip() or pd.isna(row.get('category')) or pd.isna(row.get('current_stock')) or pd.isna(row.get('daily_rental_rate')) or pd.isna(row.get('unit_replacement_cost')):
                     skipped_count += 1
                     continue

                try:
                    # Prepare data, converting types and handling optionals with defaults
                    item_data = {
                        'company': user_company,
                        'name': str(name).strip(),
                        'category': str(row.get('category')).strip(),
                        'current_stock': int(row.get('current_stock')),
                        'daily_rental_rate': Decimal(row.get('daily_rental_rate')),
                        'unit_replacement_cost': Decimal(row.get('unit_replacement_cost')),
                        'low_stock_threshold': int(row.get('low_stock_threshold', 5)), 
                    }

                    # Use update_or_create: finds item by company & name, updates if found, creates if not
                    obj, created = Item.objects.update_or_create(
                        company=user_company,
                        name=item_data['name'],
                        defaults=item_data # Fields to set/update
                    )
                    if created: imported_count += 1
                    else: updated_count += 1
                except (ValueError, TypeError, Exception) as conversion_error:
                    # Catch errors during data conversion (e.g., text in number field)
                    print(f"Skipping row {index+2} due to error: {conversion_error}") # Log for debugging
                    skipped_count += 1
                    continue # Skip to next row

            messages.success(request, f"Import complete: {imported_count} new items added, {updated_count} items updated. {skipped_count} rows skipped.")
            return redirect('item-list')

        except Exception as e:
            messages.error(request, f"An error occurred during import: {e}")
            return redirect('import-items')

    # If GET request, just show the upload form
    return render(request, 'rentals/import_items.html')

@login_required
def import_assets_view(request):
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Company required.")
        return redirect('home-dashboard')

    if request.method == 'POST':
        file = request.FILES.get('asset_file')
        if not file:
            messages.error(request, "No file uploaded.")
            return redirect('import-assets')

        try:
            # Read file using pandas
            if file.name.endswith('.csv'):
                # Added separator detection for flexibility
                try:
                    df = pd.read_csv(io.StringIO(file.read().decode('utf-8')))
                except pd.errors.ParserError:
                     df = pd.read_csv(io.StringIO(file.read().decode('utf-8')), sep=';') # Try semicolon
            elif file.name.endswith(('.xls', '.xlsx')):
                df = pd.read_excel(file)
            else:
                messages.error(request, "Unsupported format. Use CSV or Excel.")
                return redirect('import-assets')

            # Clean column names
            df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')

            required = ['name', 'asset_type', 'serial_number']
            optional = ['replacement_cost'] # Status defaults to 'Available'

            # Check required columns
            missing_cols = [col for col in required if col not in df.columns]
            if missing_cols:
                messages.error(request, f"Missing required columns: {', '.join(missing_cols)}")
                return redirect('import-assets')

            imported_count = 0
            updated_count = 0
            skipped_count = 0

            for index, row in df.iterrows():
                name = row.get('name')
                serial = row.get('serial_number')
                asset_type = row.get('asset_type')

                # Skip row if required fields are missing/empty
                if pd.isna(name) or not str(name).strip() or pd.isna(serial) or not str(serial).strip() or pd.isna(asset_type) or not str(asset_type).strip():
                    skipped_count += 1
                    continue

                try:
                    # Prepare data, convert types, handle optionals
                    asset_data = {
                        'company': user_company,
                        'name': str(name).strip(),
                        'asset_type': str(asset_type).strip(),
                        'serial_number': str(serial).strip(),
                        'replacement_cost': Decimal(row.get('replacement_cost', 0.00)),
                        'status': 'Available', # Default status
                    }

                    # Use update_or_create based on serial_number (unique within company)
                    obj, created = SerializedAsset.objects.update_or_create(
                        company=user_company,
                        serial_number=asset_data['serial_number'],
                        defaults=asset_data # Fields to set/update
                    )
                    if created:
                        imported_count += 1
                    else:
                        updated_count += 1
                except (ValueError, TypeError, Exception) as conversion_error:
                    print(f"Skipping row {index+2} due to error: {conversion_error}")
                    skipped_count += 1
                    continue # Skip to next row

            messages.success(request, f"Import complete: {imported_count} new assets added, {updated_count} assets updated. {skipped_count} rows skipped.")
            return redirect('asset-list')

        except Exception as e:
            messages.error(request, f"An error occurred during import: {e}")
            return redirect('import-assets')

    # If GET request, just show the upload form
    return render(request, 'rentals/import_assets.html')

@login_required
def import_items_view(request):
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Company required.")
        return redirect('home-dashboard')

    if request.method == 'POST':
        file = request.FILES.get('item_file')
        if not file:
            messages.error(request, "No file uploaded.")
            return redirect('import-items')

        try:
            # Read file using pandas
            if file.name.endswith('.csv'):
                df = pd.read_csv(io.StringIO(file.read().decode('utf-8')))
            elif file.name.endswith(('.xls', '.xlsx')):
                df = pd.read_excel(file)
            else:
                messages.error(request, "Unsupported format. Use CSV or Excel.")
                return redirect('import-items')

            # Clean column names (lowercase, underscore spaces)
            df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')

            required = ['name', 'category', 'current_stock', 'daily_rental_rate', 'unit_replacement_cost', 'unit_of_measure', 'unit_cost']
            optional = ['low_stock_threshold']

            # Check if all required columns exist
            missing_cols = [col for col in required if col not in df.columns]
            if missing_cols:
                messages.error(request, f"Missing required columns: {', '.join(missing_cols)}")
                return redirect('import-items')

            imported_count = 0
            updated_count = 0
            skipped_count = 0

            for index, row in df.iterrows():
                name = row.get('name')
                # Basic check for required data presence
                if pd.isna(name) or not str(name).strip() or pd.isna(row.get('category')) or pd.isna(row.get('current_stock')) or pd.isna(row.get('daily_rental_rate')) or pd.isna(row.get('unit_replacement_cost')):
                     skipped_count += 1
                     continue

                try:
                    # Prepare data, converting types and handling optionals with defaults
                    item_data = {
                        'company': user_company,
                        'name': str(name).strip(),
                        'category': str(row.get('category')).strip(),
                        'current_stock': int(row.get('current_stock')),
                        'daily_rental_rate': Decimal(row.get('daily_rental_rate')),
                        'unit_replacement_cost': Decimal(row.get('unit_replacement_cost')),
                        'low_stock_threshold': int(row.get('low_stock_threshold', 5)),
                    }

                    # Use update_or_create: finds item by company & name, updates if found, creates if not
                    obj, created = Item.objects.update_or_create(
                        company=user_company,
                        name=item_data['name'],
                        defaults=item_data # Fields to set/update
                    )
                    if created: imported_count += 1
                    else: updated_count += 1
                except (ValueError, TypeError, Exception) as conversion_error:
                    # Catch errors during data conversion (e.g., text in number field)
                    print(f"Skipping row {index+2} due to error: {conversion_error}") # Log for debugging
                    skipped_count += 1
                    continue # Skip to next row

            messages.success(request, f"Import complete: {imported_count} new items added, {updated_count} items updated. {skipped_count} rows skipped.")
            return redirect('item-list')

        except Exception as e:
            messages.error(request, f"An error occurred during import: {e}")
            return redirect('import-items')

    # If GET request, just show the upload form
    return render(request, 'rentals/import_items.html')

@login_required
def import_consumables_view(request):
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Company required.")
        return redirect('home-dashboard')

    if request.method == 'POST':
        file = request.FILES.get('consumable_file')
        if not file:
            messages.error(request, "No file uploaded.")
            return redirect('import-consumables')

        try:
            # Read file using pandas
            if file.name.endswith('.csv'):
                df = pd.read_csv(io.StringIO(file.read().decode('utf-8')))
            elif file.name.endswith(('.xls', '.xlsx')):
                df = pd.read_excel(file)
            else:
                messages.error(request, "Unsupported format. Use CSV or Excel.")
                return redirect('import-consumables')

            # Clean column names
            df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')
            required = ['name', 'category', 'current_stock']

            # Check required columns
            missing_cols = [col for col in required if col not in df.columns]
            if missing_cols:
                messages.error(request, f"Missing required columns: {', '.join(missing_cols)}")
                return redirect('import-consumables')

            imported_count = 0
            updated_count = 0
            skipped_count = 0

            for index, row in df.iterrows():
                name = row.get('name')
                # Basic check for required data presence
                if pd.isna(name) or not str(name).strip() or pd.isna(row.get('category')) or pd.isna(row.get('current_stock')):
                    skipped_count += 1
                    continue

                try:
                    # Prepare data, convert types
                    data = {
                        'company': user_company,
                        'name': str(name).strip(),
                        'category': str(row.get('category')).strip(),
                        'current_stock': int(row.get('current_stock')),
                    }

                    # Use update_or_create: finds by company & name, updates/creates
                    obj, created = Consumable.objects.update_or_create(
                        company=user_company,
                        name=data['name'],
                        defaults=data # Fields to set/update
                    )
                    if created: imported_count += 1
                    else: updated_count += 1
                except (ValueError, TypeError, Exception) as conversion_error:
                    print(f"Skipping row {index+2} due to error: {conversion_error}")
                    skipped_count += 1
                    continue

            messages.success(request, f"Import complete: {imported_count} new consumables added, {updated_count} updated. {skipped_count} rows skipped.")
            return redirect('consumable-list')

        except Exception as e:
            messages.error(request, f"An error occurred during import: {e}")
            return redirect('import-consumables')

    # If GET request, just show the upload form
    return render(request, 'rentals/import_consumables.html')

@login_required
def import_employees_view(request):
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "Company required.")
        return redirect('home-dashboard')

    if request.method == 'POST':
        file = request.FILES.get('employee_file')
        if not file:
            messages.error(request, "No file uploaded.")
            return redirect('import-employees')

        try:
            # Read file using pandas
            if file.name.endswith('.csv'):
                df = pd.read_csv(io.StringIO(file.read().decode('utf-8')))
            elif file.name.endswith(('.xls', '.xlsx')):
                df = pd.read_excel(file)
            else:
                messages.error(request, "Unsupported format. Use CSV or Excel.")
                return redirect('import-employees')

            # Clean column names
            df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')
            required = ['name', 'role', 'billing_rate_to_client', 'pay_structure', 'pay_rate']

            # Check required columns
            missing_cols = [col for col in required if col not in df.columns]
            if missing_cols:
                messages.error(request, f"Missing required columns: {', '.join(missing_cols)}")
                return redirect('import-employees')

            imported_count = 0
            updated_count = 0
            skipped_count = 0

            valid_structures = [choice[0] for choice in Employee.PAY_STRUCTURE_CHOICES]

            for index, row in df.iterrows():
                name = row.get('name')
                pay_structure_input = str(row.get('pay_structure', '')).strip().capitalize()

                # Basic check for required data presence
                if pd.isna(name) or not str(name).strip() or pd.isna(row.get('role')) or pd.isna(row.get('billing_rate_to_client')) or pd.isna(row.get('pay_rate')):
                    skipped_count += 1
                    continue

                # Validate pay structure, default if invalid
                pay_structure = pay_structure_input if pay_structure_input in valid_structures else 'Daily'

                try:
                    # Prepare data, convert types
                    data = {
                        'company': user_company,
                        'name': str(name).strip(),
                        'role': str(row.get('role')).strip(),
                        'billing_rate_to_client': Decimal(row.get('billing_rate_to_client')),
                        'pay_structure': pay_structure,
                        'pay_rate': Decimal(row.get('pay_rate')),
                    }

                    # Use update_or_create based on name (assuming names unique per company)
                    obj, created = Employee.objects.update_or_create(
                        company=user_company,
                        name=data['name'],
                        defaults=data # Fields to set/update
                    )
                    if created: imported_count += 1
                    else: updated_count += 1
                except (ValueError, TypeError, Exception) as conversion_error:
                    print(f"Skipping row {index+2} due to error: {conversion_error}")
                    skipped_count += 1
                    continue

            messages.success(request, f"Import complete: {imported_count} new employees added, {updated_count} updated. {skipped_count} rows skipped.")
            return redirect('employee-list')

        except Exception as e:
            messages.error(request, f"An error occurred during import: {e}")
            return redirect('import-employees')

    # If GET request, just show the upload form
    return render(request, 'rentals/import_employees.html')

@login_required
@user_passes_test(is_company_admin_or_superuser)
def manage_roles_view(request):
    """Displays and manages company-specific roles."""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "You must belong to a company to manage roles.")
        return redirect('home-dashboard')

    # Get roles for the current company
    roles = CompanyRole.objects.filter(company=user_company)

    if request.method == 'POST':
        role_name = request.POST.get('role_name')
        description = request.POST.get('description', '')
        
        if role_name:
            # Check if role already exists for this company
            if not CompanyRole.objects.filter(company=user_company, name=role_name).exists():
                CompanyRole.objects.create(
                    company=user_company,
                    name=role_name,
                    description=description
                )
                messages.success(request, f"Role '{role_name}' created successfully.")
            else:
                messages.warning(request, f"Role '{role_name}' already exists in your company.")
            return redirect('manage-roles')
        else:
            messages.error(request, "Role name cannot be empty.")

    context = {
        'roles': roles
    }
    return render(request, 'rentals/manage_roles.html', context)

@login_required
@user_passes_test(is_company_admin_or_superuser)
def delete_role_view(request, role_id):
    """Delete a company-specific role."""
    user_company = get_user_company(request)
    if not user_company:
        messages.error(request, "You must belong to a company to delete roles.")
        return redirect('home-dashboard')
    
    try:
        role = CompanyRole.objects.get(id=role_id, company=user_company)
        
        # Company admins can only delete roles from their own company
        if not request.user.is_superuser and role.company != user_company:
            messages.error(request, "You can only delete roles from your own company.")
            return redirect('manage-roles')
        
        role_name = role.name
        role.delete()  # This will also delete the associated Group due to the delete method in CompanyRole model
        messages.success(request, f"Role '{role_name}' has been deleted successfully.")
    except CompanyRole.DoesNotExist:
        messages.error(request, "Role not found or you don't have permission to delete it.")
    
    return redirect('manage-roles')

# Add this new view in rentals/views.py

@login_required
@user_passes_test(is_company_admin_or_superuser) # Company admins and superusers can edit permissions
def edit_role_permissions_view(request, group_id):
    """Allows editing the permissions assigned to a specific role (group)."""
    group = get_object_or_404(Group, pk=group_id)
    user_company = get_user_company(request)
    
    # Company admins can only edit roles from their own company
    if not request.user.is_superuser:
        if not user_company:
            messages.error(request, "You must belong to a company to edit role permissions.")
            return redirect('manage-roles')
        # Check if this group belongs to a CompanyRole for this company
        try:
            company_role = CompanyRole.objects.get(group=group, company=user_company)
        except CompanyRole.DoesNotExist:
            # If it's not a CompanyRole, check if it's the Company Admin group
            if group.name != 'Company Admin':
                messages.error(request, "You can only edit roles from your own company.")
                return redirect('manage-roles')

    if request.method == 'POST':
        # Get the IDs of the permissions that were checked in the form
        selected_permission_ids = request.POST.getlist('permissions')
        # Convert IDs from strings to integers
        selected_permission_ids = [int(pid) for pid in selected_permission_ids]

        # Get the actual Permission objects based on the selected IDs
        selected_permissions = Permission.objects.filter(id__in=selected_permission_ids)

        # Set the permissions for the group (this replaces all existing permissions)
        group.permissions.set(selected_permissions)

        messages.success(request, f"Permissions updated for role '{group.name}'.")
        return redirect('manage-roles') # Redirect back to the roles list

    # For a GET request, get all permissions and the group's current permissions

    # Get all permissions relevant to your 'rentals' app (or others if needed)
    # Exclude Django's internal models for simplicity
    excluded_apps = ['admin', 'auth', 'contenttypes', 'sessions']
    content_types = ContentType.objects.exclude(app_label__in=excluded_apps)
    all_permissions = Permission.objects.filter(content_type__in=content_types).order_by('content_type__app_label', 'codename')

    group_permissions = group.permissions.all()

    context = {
        'group': group,
        'all_permissions': all_permissions,
        'group_permissions': group_permissions,
        # Group permissions by model for better display (optional but nice)
        'permissions_by_model': {} 
    }
    # --- Optional: Group permissions by model ---
    for perm in all_permissions:
        model_name = perm.content_type.model_class().__name__ # Get the model name (e.g., 'Item')
        if model_name not in context['permissions_by_model']:
            context['permissions_by_model'][model_name] = []
        context['permissions_by_model'][model_name].append(perm)
    # --- End optional grouping ---

    return render(request, 'rentals/edit_role_permissions.html', context)

@login_required
@user_passes_test(is_company_admin_or_superuser)
def manage_users_view(request):
    """Lists users and allows navigating to edit their roles."""
    user_company = get_user_company(request)
    
    # Superusers see all users, company admins see only their company's users
    if request.user.is_superuser:
        users = User.objects.all().prefetch_related('groups', 'profile')
    else:
        if not user_company:
            messages.error(request, "You must belong to a company to manage users.")
            return redirect('home-dashboard')
        users = User.objects.filter(profile__company=user_company).prefetch_related('groups')
    
    context = {
        'users': users
    }
    return render(request, 'rentals/manage_users.html', context)

@login_required
@user_passes_test(is_company_admin_or_superuser)
def edit_user_roles_view(request, user_id):
    """Allows assigning roles (groups) to a specific user."""
    user_to_edit = get_object_or_404(User, pk=user_id)
    user_company = get_user_company(request)
    
    # Company admins can only edit users from their own company
    if not request.user.is_superuser:
        if not user_company or not hasattr(user_to_edit, 'profile') or user_to_edit.profile.company != user_company:
            messages.error(request, "You can only edit users from your own company.")
            return redirect('manage-users')

    if request.method == 'POST':
        # Get IDs of groups selected in the form
        selected_group_ids = request.POST.getlist('groups')
        selected_group_ids = [int(gid) for gid in selected_group_ids]

        # Get the actual Group objects
        selected_groups = Group.objects.filter(id__in=selected_group_ids)
        
        # Validate that company admins can only assign their company's roles
        if not request.user.is_superuser and user_company:
            company_role_groups = CompanyRole.objects.filter(company=user_company).values_list('group', flat=True)
            try:
                company_admin_group = Group.objects.get(name='Company Admin')
                valid_group_ids = list(company_role_groups) + [company_admin_group.id]
            except Group.DoesNotExist:
                valid_group_ids = list(company_role_groups)
            
            # Filter to only allow valid groups
            selected_groups = selected_groups.filter(id__in=valid_group_ids)
            
            if selected_groups.count() != len(selected_group_ids):
                messages.warning(request, "Some invalid roles were removed. Only your company's roles can be assigned.")

        # Set the user's groups (replaces existing groups)
        user_to_edit.groups.set(selected_groups)

        messages.success(request, f"Roles updated for user '{user_to_edit.username}'.")
        return redirect('manage-users') # Back to the user list

    # GET request: show the form
    # Only show groups that belong to this company's roles
    if request.user.is_superuser:
        # Superusers can see all groups
        all_groups = Group.objects.all()
    else:
        # Company admins only see their company's roles
        if not user_company:
            messages.error(request, "You must belong to a company to edit user roles.")
            return redirect('manage-users')
        
        # Get groups from CompanyRoles for this company
        company_role_groups = CompanyRole.objects.filter(company=user_company).values_list('group', flat=True)
        
        # Also include the "Company Admin" group if it exists
        try:
            company_admin_group = Group.objects.get(name='Company Admin')
            all_groups = Group.objects.filter(
                id__in=list(company_role_groups) + [company_admin_group.id]
            ).distinct()
        except Group.DoesNotExist:
            all_groups = Group.objects.filter(id__in=list(company_role_groups))
    
    user_groups = user_to_edit.groups.all()
    context = {
        'user_to_edit': user_to_edit,
        'all_groups': all_groups,
        'user_groups': user_groups,
    }
    return render(request, 'rentals/edit_user_roles.html', context)

# --- INVOICE MANAGEMENT VIEWS ---

@login_required
def invoice_list_view(request):
    """List all invoices for the company"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    invoices = RentalInvoice.objects.filter(company=user_company).select_related(
        'customer', 'rental_order', 'created_by'
    ).prefetch_related('dispatch_logs', 'line_items').order_by('-invoice_date', '-created_at')
    
    # Filtering
    invoice_type_filter = request.GET.get('type', '')
    status_filter = request.GET.get('status', '')
    customer_filter = request.GET.get('customer', '')
    
    if invoice_type_filter:
        invoices = invoices.filter(invoice_type=invoice_type_filter)
    if status_filter:
        invoices = invoices.filter(status=status_filter)
    if customer_filter:
        invoices = invoices.filter(customer_id=customer_filter)
    
    # Pagination
    paginator = Paginator(invoices, 25)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'page_obj': page_obj,
        'invoices': page_obj,
        'invoice_types': RentalInvoice.INVOICE_TYPE_CHOICES,
        'statuses': RentalInvoice.STATUS_CHOICES,
        'customers': Customer.objects.filter(company=user_company).order_by('name'),
        'current_type': invoice_type_filter,
        'current_status': status_filter,
        'current_customer': customer_filter,
    }
    return render(request, 'rentals/invoice_list.html', context)

@login_required
def invoice_detail_view(request, invoice_id):
    """View details of a specific invoice"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    invoice = get_object_or_404(
        RentalInvoice,
        pk=invoice_id,
        company=user_company
    )
    
    # Get related objects
    related_order = invoice.rental_order
    related_dispatches = invoice.dispatch_logs.select_related('asset').all()
    
    context = {
        'invoice': invoice,
        'line_items': invoice.line_items.all(),
        'related_order': related_order,
        'related_dispatches': related_dispatches,
    }
    return render(request, 'rentals/invoice_detail.html', context)

@login_required
def view_invoice_pdf(request, invoice_id):
    """Generate PDF for a saved invoice"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    invoice = get_object_or_404(
        RentalInvoice,
        pk=invoice_id,
        company=user_company
    )
    
    # Generate PDF based on invoice type
    if invoice.invoice_type == 'rental_order' and invoice.rental_order:
        return generate_order_invoice_pdf(request, invoice.rental_order.id)
    elif invoice.invoice_type == 'asset_dispatch':
        dispatch_ids = list(invoice.dispatch_logs.values_list('id', flat=True))
        dispatch_ids_param = ','.join(map(str, dispatch_ids))
        return redirect(f"{reverse('generate-dispatch-invoice')}?dispatch_ids={dispatch_ids_param}")
    else:
        messages.error(request, "Invoice data not found.")
        return redirect('invoice-list')

@login_required
def invoice_print_view(request, invoice_id):
    """Print-friendly view that opens PDF and triggers print dialog"""
    user_company = get_user_company(request)
    if not user_company:
        return redirect('home-dashboard')
    
    invoice = get_object_or_404(
        RentalInvoice,
        pk=invoice_id,
        company=user_company
    )
    
    # Generate absolute URL for PDF
    pdf_url = request.build_absolute_uri(reverse('view-invoice-pdf', args=[invoice.id])) + '?preview=true'
    
    context = {
        'invoice': invoice,
        'pdf_url': pdf_url,
    }
    return render(request, 'rentals/invoice_print.html', context)