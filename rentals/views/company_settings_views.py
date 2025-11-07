"""
Company Settings Views - Allow companies to manage their own settings
"""
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from decimal import Decimal
from ..models import Company
from ..views.views import get_user_company, is_company_admin_or_superuser


@login_required
def company_settings_view(request):
    """
    Main company settings page where companies can manage all their settings
    """
    user_company = get_user_company(request)
    
    if not user_company:
        messages.error(request, 'You must be associated with a company to access settings.')
        return redirect('home-dashboard')
    
    # Check if user has permission (company admin or superuser)
    if not is_company_admin_or_superuser(request.user):
        messages.error(request, 'You do not have permission to manage company settings.')
        return redirect('home-dashboard')
    
    if request.method == 'POST':
        section = request.POST.get('section', 'basic')
        
        if section == 'basic':
            # Update basic company information
            user_company.name = request.POST.get('name', '').strip()
            user_company.email = request.POST.get('email', '').strip()
            user_company.phone = request.POST.get('phone', '').strip()
            user_company.address = request.POST.get('address', '').strip()
            user_company.currency = request.POST.get('currency', 'USD')
            
            if 'logo' in request.FILES:
                logo_file = request.FILES['logo']
                if logo_file.content_type.startswith('image/'):
                    user_company.logo = logo_file
            
            try:
                user_company.save()
                messages.success(request, 'Company information updated successfully.')
            except Exception as e:
                messages.error(request, f'Error updating company information: {str(e)}')
        
        elif section == 'public_booking':
            # Update public booking settings
            user_company.public_slug = request.POST.get('public_slug', '').strip()
            user_company.public_bookings_enabled = request.POST.get('public_bookings_enabled') == 'on'
            user_company.public_description = request.POST.get('public_description', '').strip()
            user_company.public_welcome_message = request.POST.get('public_welcome_message', '').strip()
            user_company.public_contact_email = request.POST.get('public_contact_email', '').strip()
            user_company.public_contact_phone = request.POST.get('public_contact_phone', '').strip()
            user_company.public_rental_terms = request.POST.get('public_rental_terms', '').strip()
            
            try:
                user_company.save()
                messages.success(request, 'Public booking settings updated successfully.')
            except Exception as e:
                messages.error(request, f'Error updating public booking settings: {str(e)}')
        
        elif section == 'payment':
            # Update payment/deposit settings
            user_company.stripe_enabled = request.POST.get('stripe_enabled') == 'on'
            user_company.mobile_money_enabled = request.POST.get('mobile_money_enabled') == 'on'
            user_company.flutterwave_enabled = request.POST.get('flutterwave_enabled') == 'on'
            user_company.paypal_enabled = request.POST.get('paypal_enabled') == 'on'
            user_company.require_deposit = request.POST.get('require_deposit') == 'on'
            
            # Update mobile money numbers
            user_company.mtn_mobile_money_number = request.POST.get('mtn_mobile_money_number', '').strip()
            user_company.airtel_money_number = request.POST.get('airtel_money_number', '').strip()
            
            # Update Flutterwave keys
            flutterwave_public = request.POST.get('flutterwave_public_key', '').strip()
            flutterwave_secret = request.POST.get('flutterwave_secret_key', '').strip()
            flutterwave_encryption = request.POST.get('flutterwave_encryption_key', '').strip()
            
            if flutterwave_public and not flutterwave_public.startswith('••••'):
                user_company.flutterwave_public_key = flutterwave_public
            
            if flutterwave_secret and not flutterwave_secret.startswith('••••'):
                if flutterwave_secret.startswith('FLWSECK_TEST_') or flutterwave_secret.startswith('FLWSECK_'):
                    user_company.flutterwave_secret_key = flutterwave_secret
                else:
                    messages.error(request, 'Invalid Flutterwave Secret Key. Must start with FLWSECK_TEST_ or FLWSECK_.')
                    return redirect('company-settings')
            
            if flutterwave_encryption and not flutterwave_encryption.startswith('••••'):
                user_company.flutterwave_encryption_key = flutterwave_encryption
            
            # Update PayPal keys
            paypal_client_id = request.POST.get('paypal_client_id', '').strip()
            paypal_secret = request.POST.get('paypal_secret', '').strip()
            paypal_mode = request.POST.get('paypal_mode', 'sandbox')
            
            if paypal_client_id and not paypal_client_id.startswith('••••'):
                user_company.paypal_client_id = paypal_client_id
            
            if paypal_secret and not paypal_secret.startswith('••••'):
                user_company.paypal_secret = paypal_secret
            
            user_company.paypal_mode = paypal_mode
            
            # Get deposit percentage
            try:
                deposit_percentage = Decimal(request.POST.get('deposit_percentage', '50.00'))
                if 0 <= deposit_percentage <= 100:
                    user_company.deposit_percentage = deposit_percentage
                else:
                    messages.error(request, 'Deposit percentage must be between 0 and 100.')
                    return redirect('company-settings')
            except (ValueError, TypeError):
                messages.error(request, 'Invalid deposit percentage.')
                return redirect('company-settings')
            
            # Update Stripe keys (only if provided)
            stripe_secret = request.POST.get('stripe_secret_key', '').strip()
            stripe_publishable = request.POST.get('stripe_publishable_key', '').strip()
            
            # Only update keys if new values are provided (to allow partial updates)
            # Check if the value is not just dots (masked password) or placeholder
            if stripe_secret and not stripe_secret.startswith('••••') and stripe_secret != 'sk_test_...':
                if stripe_secret.startswith('sk_test_') or stripe_secret.startswith('sk_live_'):
                    user_company.stripe_secret_key = stripe_secret
                else:
                    messages.error(request, 'Invalid Stripe Secret Key. Must start with sk_test_ or sk_live_.')
                    return redirect('company-settings')
            
            if stripe_publishable and not stripe_publishable.endswith('...') and stripe_publishable != 'pk_test_...':
                if stripe_publishable.startswith('pk_test_') or stripe_publishable.startswith('pk_live_'):
                    user_company.stripe_publishable_key = stripe_publishable
                else:
                    messages.error(request, 'Invalid Stripe Publishable Key. Must start with pk_test_ or pk_live_.')
                    return redirect('company-settings')
            
            try:
                user_company.save()
                messages.success(request, 'Payment settings updated successfully.')
            except Exception as e:
                messages.error(request, f'Error updating payment settings: {str(e)}')
        
        return redirect('company-settings')
    
    # GET request - show settings page
    context = {
        'user_company': user_company,
        'currency_choices': Company.CURRENCY_CHOICES,
    }
    return render(request, 'rentals/company_settings.html', context)

