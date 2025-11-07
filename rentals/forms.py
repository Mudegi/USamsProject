"""
Django Forms for the rentals app.

These forms provide proper validation and error handling
instead of using request.POST.get() directly.
"""
from django import forms
from django.core.exceptions import ValidationError
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from decimal import Decimal
from django.db.models import Q, Sum
from django.utils import timezone
from datetime import date, timedelta
from .models import (
    Customer, Item, SerializedAsset, Company, Site, Function, Booking, BookingLineItem,
    FunctionExpense, FunctionChecklistItem, FunctionTemplate, FunctionTemplateItem, FunctionSignature,
    DispatchLog
)


class UserProfileForm(forms.ModelForm):
    """Form for updating user profile information"""
    
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']
        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'First Name'
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Last Name'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'Email Address'
            }),
        }
    
    def clean_email(self):
        """Validate email uniqueness"""
        email = self.cleaned_data.get('email')
        if email:
            # Check if email is already used by another user
            existing_user = User.objects.filter(email=email).exclude(pk=self.instance.pk).first()
            if existing_user:
                raise ValidationError('This email is already in use by another account.')
        return email


class CustomerForm(forms.ModelForm):
    """Form for creating and editing customers"""
    
    class Meta:
        model = Customer
        fields = ['name', 'contact_info']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Customer Name',
                'required': True
            }),
            'contact_info': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Contact information (phone, email, address, etc.)'
            }),
        }
    
    def __init__(self, *args, **kwargs):
        self.company = kwargs.pop('company', None)
        super().__init__(*args, **kwargs)
    
    def clean_name(self):
        """Validate customer name"""
        name = self.cleaned_data.get('name')
        if not name or len(name.strip()) < 2:
            raise ValidationError('Customer name must be at least 2 characters long.')
        return name.strip()


class ItemForm(forms.ModelForm):
    """Form for creating and editing items"""
    
    class Meta:
        model = Item
        fields = [
            'name', 'category', 'unit_replacement_cost',
            'daily_rental_rate', 'current_stock', 'low_stock_threshold',
            'unit_of_measure', 'image'
        ]
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Item Name',
                'required': True
            }),
            'category': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Category (e.g., Tools, Equipment)'
            }),
            'unit_replacement_cost': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
                'placeholder': '0.00'
            }),
            'daily_rental_rate': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
                'placeholder': '0.00'
            }),
            'current_stock': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0',
                'placeholder': '0'
            }),
            'low_stock_threshold': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0',
                'placeholder': '0'
            }),
            'unit_of_measure': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Each, Box, Set'
            }),
        }
    
    def __init__(self, *args, **kwargs):
        self.company = kwargs.pop('company', None)
        super().__init__(*args, **kwargs)
    
    def clean_name(self):
        """Validate item name"""
        name = self.cleaned_data.get('name')
        if not name or len(name.strip()) < 2:
            raise ValidationError('Item name must be at least 2 characters long.')
        return name.strip()
    
    def clean_current_stock(self):
        """Validate current stock"""
        stock = self.cleaned_data.get('current_stock')
        if stock is not None and stock < 0:
            raise ValidationError('Current stock cannot be negative.')
        return stock
    
    def clean_daily_rental_rate(self):
        """Validate daily rental rate"""
        rate = self.cleaned_data.get('daily_rental_rate')
        if rate is not None and rate < 0:
            raise ValidationError('Daily rental rate cannot be negative.')
        return rate
    
    def clean_unit_replacement_cost(self):
        """Validate unit replacement cost"""
        cost = self.cleaned_data.get('unit_replacement_cost')
        if cost is not None and cost < 0:
            raise ValidationError('Unit replacement cost cannot be negative.')
        return cost


class SerializedAssetForm(forms.ModelForm):
    """Form for creating and editing serialized assets"""
    
    class Meta:
        model = SerializedAsset
        fields = [
            'name', 'asset_type', 'serial_number',
            'cost_price', 'daily_rental_rate', 'replacement_cost',
            'condition_notes', 'image'
        ]
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Asset Name (e.g., Makita Power Drill)',
                'required': True
            }),
            'asset_type': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Asset Type (e.g., Power Tool)',
                'required': True
            }),
            'serial_number': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Serial Number',
                'required': True
            }),
            'cost_price': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
                'value': '0.00',
                'placeholder': '0.00'
            }),
            'daily_rental_rate': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
                'value': '0.00',
                'placeholder': '0.00'
            }),
            'replacement_cost': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
                'value': '0.00',
                'placeholder': '0.00'
            }),
            'condition_notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Condition notes (optional)'
            }),
        }
    
    def __init__(self, *args, **kwargs):
        self.company = kwargs.pop('company', None)
        super().__init__(*args, **kwargs)
    
    def clean_name(self):
        """Validate asset name"""
        name = self.cleaned_data.get('name')
        if not name or len(name.strip()) < 2:
            raise ValidationError('Asset name must be at least 2 characters long.')
        return name.strip()
    
    def clean_serial_number(self):
        """Validate serial number uniqueness within company"""
        serial_number = self.cleaned_data.get('serial_number')
        if not serial_number:
            raise ValidationError('Serial number is required.')
        
        # Check for uniqueness within company
        if self.company:
            existing = SerializedAsset.objects.filter(
                company=self.company,
                serial_number=serial_number
            )
            if self.instance.pk:
                existing = existing.exclude(pk=self.instance.pk)
            
            if existing.exists():
                raise ValidationError(
                    f'An asset with serial number "{serial_number}" already exists for this company.'
                )
        
        return serial_number.strip()
    
    def clean_cost_price(self):
        """Validate cost price"""
        cost = self.cleaned_data.get('cost_price')
        if cost is not None and cost < 0:
            raise ValidationError('Cost price cannot be negative.')
        return cost
    
    def clean_daily_rental_rate(self):
        """Validate daily rental rate"""
        rate = self.cleaned_data.get('daily_rental_rate')
        if rate is not None and rate < 0:
            raise ValidationError('Daily rental rate cannot be negative.')
        return rate
    
    def clean_replacement_cost(self):
        """Validate replacement cost"""
        cost = self.cleaned_data.get('replacement_cost')
        if cost is not None and cost < 0:
            raise ValidationError('Replacement cost cannot be negative.')
        return cost


class ContactForm(forms.Form):
    """Form for contact page submissions"""
    name = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Your Name',
            'required': True
        })
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'your.email@example.com',
            'required': True
        })
    )
    message = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 5,
            'placeholder': 'Your message...',
            'required': True
        })
    )
    
    def clean_name(self):
        """Validate name"""
        name = self.cleaned_data.get('name')
        if not name or len(name.strip()) < 2:
            raise ValidationError('Please enter your full name.')
        return name.strip()
    
    def clean_message(self):
        """Validate message"""
        message = self.cleaned_data.get('message')
        if not message or len(message.strip()) < 10:
            raise ValidationError('Message must be at least 10 characters long.')
        return message.strip()


class BookingForm(forms.ModelForm):
    """Form for creating and editing bookings"""
    
    class Meta:
        model = Booking
        fields = [
            'booking_type', 'customer', 'function', 
            'scheduled_pickup_date', 'scheduled_return_date',
            'deposit_amount', 'deposit_paid', 'notes', 'customer_notes'
        ]
        widgets = {
            'booking_type': forms.Select(attrs={
                'class': 'form-control',
                'id': 'booking_type',
                'onchange': 'toggleBookingFields()'
            }),
            'customer': forms.Select(attrs={
                'class': 'form-control',
                'id': 'booking_customer'
            }),
            'function': forms.Select(attrs={
                'class': 'form-control',
                'id': 'booking_function'
            }),
            'scheduled_pickup_date': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
                'min': str(date.today())
            }),
            'scheduled_return_date': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
                'min': str(date.today())
            }),
            'deposit_amount': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
                'value': '0.00',
                'placeholder': '0.00'
            }),
            'deposit_paid': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Internal notes (not visible to customer)'
            }),
            'customer_notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Notes visible to customer'
            }),
        }
    
    def __init__(self, *args, **kwargs):
        self.company = kwargs.pop('company', None)
        initial = kwargs.get('initial', {})
        booking_type = initial.get('booking_type') if initial else None
        
        # Get booking_type from POST data if creating new booking
        if not booking_type and args and len(args) > 0:
            booking_type = args[0].get('booking_type') if hasattr(args[0], 'get') else None
        
        super().__init__(*args, **kwargs)
        
        # Filter customers and functions by company
        if self.company:
            self.fields['customer'].queryset = Customer.objects.filter(company=self.company).order_by('name')
            self.fields['function'].queryset = Function.objects.filter(company=self.company).order_by('-date', 'name')
        
        # Make customer/function required based on booking type
        if self.instance and self.instance.pk:
            if self.instance.booking_type == 'customer':
                self.fields['customer'].required = True
                self.fields['function'].required = False
                self.fields['function'].widget.attrs['disabled'] = True
            elif self.instance.booking_type == 'function':
                self.fields['function'].required = True
                self.fields['customer'].required = False
                self.fields['customer'].widget.attrs['disabled'] = True
        
        # For both function and customer bookings, hide deposit fields - they'll be set after items are added
        current_booking_type = booking_type or (self.instance.booking_type if self.instance.pk else None)
        if current_booking_type in ['function', 'customer']:
            self.fields['deposit_amount'].widget = forms.HiddenInput()
            self.fields['deposit_paid'].widget = forms.HiddenInput()
            self.fields['deposit_amount'].initial = Decimal('0.00')
            self.fields['deposit_paid'].initial = False
    
    def clean(self):
        """Validate booking type and related fields"""
        cleaned_data = super().clean()
        booking_type = cleaned_data.get('booking_type')
        customer = cleaned_data.get('customer')
        function = cleaned_data.get('function')
        scheduled_pickup_date = cleaned_data.get('scheduled_pickup_date')
        scheduled_return_date = cleaned_data.get('scheduled_return_date')
        
        # Validate booking type requirements
        if booking_type == 'customer':
            if not customer:
                raise ValidationError({'customer': 'Customer is required for customer bookings.'})
        elif booking_type == 'function':
            if not function:
                raise ValidationError({'function': 'Function is required for function bookings.'})
        
        # Validate dates
        if scheduled_pickup_date and scheduled_return_date:
            if scheduled_return_date < scheduled_pickup_date:
                raise ValidationError({
                    'scheduled_return_date': 'Return date must be after or equal to pickup date.'
                })
            
            if scheduled_pickup_date < date.today():
                raise ValidationError({
                    'scheduled_pickup_date': 'Pickup date cannot be in the past.'
                })
        
        return cleaned_data
    
    def clean_deposit_amount(self):
        """Validate deposit amount"""
        deposit = self.cleaned_data.get('deposit_amount')
        if deposit is not None and deposit < 0:
            raise ValidationError('Deposit amount cannot be negative.')
        return deposit


class BookingLineItemForm(forms.ModelForm):
    """Form for adding line items to a booking"""
    
    class Meta:
        model = BookingLineItem
        fields = ['item_type', 'item', 'asset', 'quantity', 'estimated_rental_days', 'notes']
        widgets = {
            'item_type': forms.Select(attrs={
                'class': 'form-control',
                'id': 'line_item_type',
                'onchange': 'toggleLineItemFields(this)'
            }),
            'item': forms.Select(attrs={
                'class': 'form-control',
                'id': 'line_item'
            }),
            'asset': forms.Select(attrs={
                'class': 'form-control',
                'id': 'line_asset'
            }),
            'quantity': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '1',
                'value': '1'
            }),
            'estimated_rental_days': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '1',
                'value': '1'
            }),
            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
                'placeholder': 'Optional notes'
            }),
        }
    
    def __init__(self, *args, **kwargs):
        self.company = kwargs.pop('company', None)
        self.booking = kwargs.pop('booking', None)
        super().__init__(*args, **kwargs)
        
        # Filter items and assets by company
        if self.company:
            self.fields['item'].queryset = Item.objects.filter(company=self.company).order_by('name')
            self.fields['asset'].queryset = SerializedAsset.objects.filter(
                company=self.company,
                status='Available'
            ).order_by('name', 'serial_number')
        
        # Auto-calculate estimated rental days from booking dates
        if self.booking and self.booking.scheduled_pickup_date and self.booking.scheduled_return_date:
            from datetime import date
            pickup_date = self.booking.scheduled_pickup_date
            return_date = self.booking.scheduled_return_date
            if isinstance(pickup_date, date) and isinstance(return_date, date):
                rental_days = (return_date - pickup_date).days + 1  # +1 to include both pickup and return day
                if rental_days < 1:
                    rental_days = 1
                self.fields['estimated_rental_days'].initial = rental_days
                # Field will be rendered as hidden in template, so we don't need to modify widget attrs
    
    def clean(self):
        """Validate item type and related fields"""
        cleaned_data = super().clean()
        item_type = cleaned_data.get('item_type')
        item = cleaned_data.get('item')
        asset = cleaned_data.get('asset')
        quantity = cleaned_data.get('quantity', 1)
        
        # Auto-calculate estimated rental days from booking dates if not provided
        if self.booking and self.booking.scheduled_pickup_date and self.booking.scheduled_return_date:
            from datetime import date
            pickup_date = self.booking.scheduled_pickup_date
            return_date = self.booking.scheduled_return_date
            if isinstance(pickup_date, date) and isinstance(return_date, date):
                rental_days = (return_date - pickup_date).days + 1  # +1 to include both pickup and return day
                if rental_days < 1:
                    rental_days = 1
                cleaned_data['estimated_rental_days'] = rental_days
        
        # Validate item type requirements
        if item_type == 'item':
            if not item:
                raise ValidationError({'item': 'Item is required when item type is Inventory Item.'})
            # Validate availability across overlapping bookings (pending/confirmed)
            if self.booking and self.booking.scheduled_pickup_date and self.booking.scheduled_return_date:
                pickup = self.booking.scheduled_pickup_date
                ret = self.booking.scheduled_return_date
                overlapping_qty = BookingLineItem.objects.filter(
                    item_type='item',
                    item=item,
                    booking__company=self.booking.company,
                    booking__status__in=['pending', 'confirmed'],
                ).exclude(booking=self.booking).filter(
                    Q(booking__scheduled_pickup_date__lte=ret) & Q(booking__scheduled_return_date__gte=pickup)
                ).aggregate(total=Sum('quantity'))['total'] or 0
                available = max(0, (item.current_stock or 0) - overlapping_qty)
                if quantity is None:
                    quantity = 1
                if quantity > available:
                    raise ValidationError({
                        'quantity': f'Only {available} available for the selected dates due to other bookings.'
                    })
        elif item_type == 'asset':
            if not asset:
                raise ValidationError({'asset': 'Asset is required when item type is Serialized Asset.'})
            # Assets are always quantity 1
            cleaned_data['quantity'] = 1
            # Check if asset is available
            if asset.status != 'Available':
                raise ValidationError({
                    'asset': f'Asset {asset.serial_number} is not available (Status: {asset.status}).'
                })
            # Validate no overlapping bookings or dispatches for this asset
            if self.booking and self.booking.scheduled_pickup_date and self.booking.scheduled_return_date:
                pickup = self.booking.scheduled_pickup_date
                ret = self.booking.scheduled_return_date
                conflict_booking = BookingLineItem.objects.filter(
                    item_type='asset',
                    asset=asset,
                    booking__company=self.booking.company,
                    booking__status__in=['pending', 'confirmed'],
                ).exclude(booking=self.booking).filter(
                    Q(booking__scheduled_pickup_date__lte=ret) & Q(booking__scheduled_return_date__gte=pickup)
                ).exists()
                if conflict_booking:
                    raise ValidationError({'asset': 'This asset is already booked for the selected dates.'})
                # Also check active dispatch logs overlap
                dispatch_conflict = DispatchLog.objects.filter(
                    asset=asset,
                    expected_return_date__gte=pickup,
                    dispatch_date__date__lte=ret,
                ).filter(
                    Q(actual_return_date__isnull=True) | Q(actual_return_date__gte=pickup)
                ).exists()
                if dispatch_conflict:
                    raise ValidationError({'asset': 'This asset is dispatched during the selected dates.'})
        
        return cleaned_data
    
    def clean_quantity(self):
        """Validate quantity"""
        quantity = self.cleaned_data.get('quantity')
        if quantity is not None and quantity < 1:
            raise ValidationError('Quantity must be at least 1.')
        return quantity
    
    def clean_estimated_rental_days(self):
        """Validate rental days"""
        days = self.cleaned_data.get('estimated_rental_days')
        if days is not None and days < 1:
            raise ValidationError('Rental days must be at least 1.')
        return days
    
    def save(self, commit=True):
        """Save line item and set daily rate"""
        line_item = super().save(commit=False)
        
        # Set daily rate based on item type
        if line_item.item_type == 'item' and line_item.item:
            line_item.daily_rate_at_booking = line_item.item.daily_rental_rate
        elif line_item.item_type == 'asset' and line_item.asset:
            line_item.daily_rate_at_booking = line_item.asset.daily_rental_rate
        
        if commit:
            line_item.save()
        return line_item

# --- FUNCTION ENHANCEMENT FORMS ---

class FunctionExpenseForm(forms.ModelForm):
    """Form for recording function expenses"""
    
    class Meta:
        model = FunctionExpense
        fields = ['expense_type', 'description', 'amount', 'expense_date', 'receipt_number', 'notes']
        widgets = {
            'expense_type': forms.Select(attrs={'class': 'form-control'}),
            'description': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Expense description'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'expense_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'receipt_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Receipt/Invoice #'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Additional notes'}),
        }
    
    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount and amount <= 0:
            raise ValidationError('Amount must be greater than zero.')
        return amount

class FunctionChecklistItemForm(forms.ModelForm):
    """Form for function checklist items"""
    
    class Meta:
        model = FunctionChecklistItem
        fields = ['item_text', 'notes']
        widgets = {
            'item_text': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Checklist item'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Notes'}),
        }

class FunctionRevenueForm(forms.Form):
    """Form for recording function revenue"""
    amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
        help_text='Revenue amount'
    )
    payment_method = forms.ChoiceField(
        choices=[
            ('cash', 'Cash'),
            ('check', 'Check'),
            ('credit_card', 'Credit Card'),
            ('bank_transfer', 'Bank Transfer'),
            ('stripe', 'Stripe'),
            ('other', 'Other'),
        ],
        widget=forms.Select(attrs={'class': 'form-control'}),
        initial='cash'
    )
    payment_date = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        initial=date.today,
        help_text='Date payment was received'
    )
    reference_number = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Check #, Transaction ID, etc.'}),
        help_text='Reference number (optional)'
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Additional notes'}),
        help_text='Additional notes (optional)'
    )
    
    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount and amount <= 0:
            raise ValidationError('Amount must be greater than zero.')
        return amount

class FunctionCompletionForm(forms.ModelForm):
    """Form for function completion summary"""
    
    class Meta:
        model = Function
        fields = ['completion_summary', 'completion_notes']
        widgets = {
            'completion_summary': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 5,
                'placeholder': 'Summary of what happened during the function...'
            }),
            'completion_notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Additional notes...'
            }),
        }

class FunctionTemplateForm(forms.ModelForm):
    """Form for creating/editing function templates"""
    
    class Meta:
        model = FunctionTemplate
        fields = ['name', 'description', 'default_location', 'default_time', 'default_notes', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Template name'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Template description'}),
            'default_location': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Default location'}),
            'default_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'default_notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Default notes'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

class FunctionTemplateItemForm(forms.ModelForm):
    """Form for adding items/assets to function templates"""
    
    class Meta:
        model = FunctionTemplateItem
        fields = ['item_type', 'item', 'asset', 'quantity', 'notes']
        widgets = {
            'item_type': forms.Select(attrs={'class': 'form-control'}),
            'item': forms.Select(attrs={'class': 'form-control'}),
            'asset': forms.Select(attrs={'class': 'form-control'}),
            'quantity': forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'value': 1}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Notes'}),
        }
    
    def __init__(self, *args, **kwargs):
        company = kwargs.pop('company', None)
        super().__init__(*args, **kwargs)
        
        if company:
            # Filter items and assets by company
            self.fields['item'].queryset = Item.objects.filter(company=company)
            self.fields['asset'].queryset = SerializedAsset.objects.filter(company=company)
    
    def clean(self):
        cleaned_data = super().clean()
        item_type = cleaned_data.get('item_type')
        item = cleaned_data.get('item')
        asset = cleaned_data.get('asset')
        
        if item_type == 'item' and not item:
            raise ValidationError({'item': 'Item is required when item type is Inventory Item.'})
        elif item_type == 'asset' and not asset:
            raise ValidationError({'asset': 'Asset is required when item type is Serialized Asset.'})
        
        return cleaned_data

class FunctionSignatureForm(forms.ModelForm):
    """Form for recording function signatures"""
    
    class Meta:
        model = FunctionSignature
        fields = ['signature_type', 'signee_name', 'signee_contact', 'signature_data', 'confirmation_notes']
        widgets = {
            'signature_type': forms.Select(attrs={'class': 'form-control'}),
            'signee_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Name of person signing'}),
            'signee_contact': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contact information'}),
            'signature_data': forms.HiddenInput(),  # Will be populated via JavaScript
            'confirmation_notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Confirmation notes'}),
        }

