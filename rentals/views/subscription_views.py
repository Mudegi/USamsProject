from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.conf import settings
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.utils import timezone

from ..models import Company, SubscriptionPlan, Subscription, PaymentMethod
from ..utils.stripe_utils import (
    create_checkout_session,
    create_billing_portal_session,
    handle_webhook_event,
    get_payment_method
)

@login_required
def subscription_plans_view(request):
    """Display available subscription plans"""
    user_company = request.user.profile.company
    current_plan = None
    if user_company and hasattr(user_company, 'subscription'):
        current_plan = user_company.subscription.plan

    plans = SubscriptionPlan.objects.filter(is_active=True).order_by('price_monthly')
    
    context = {
        'plans': plans,
        'current_plan': current_plan,
        'stripe_public_key': settings.STRIPE_PUBLISHABLE_KEY
    }
    return render(request, 'rentals/subscription/plans.html', context)

@login_required
def create_checkout_session_view(request, plan_id):
    """Create a Stripe Checkout Session for subscription"""
    try:
        plan = get_object_or_404(SubscriptionPlan, id=plan_id, is_active=True)
        company = request.user.profile.company
        
        if not company:
            messages.error(request, "Please create a company profile first.")
            return redirect('create-company')
        
        # Get or create price in Stripe
        price_id = plan.get_stripe_price_id()
        if not price_id:
            messages.error(request, "This plan is not available for purchase.")
            return redirect('subscription-plans')
        
        # Create checkout session
        checkout_session = create_checkout_session(company, price_id)
        
        return JsonResponse({'sessionId': checkout_session.id})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)

@login_required
def subscription_success_view(request):
    """Handle successful subscription"""
    messages.success(request, "Your subscription has been activated successfully!")
    return redirect('subscription-management')

@login_required
def subscription_cancel_view(request):
    """Handle cancelled subscription attempt"""
    messages.info(request, "The subscription process was cancelled.")
    return redirect('subscription-plans')

@login_required
def subscription_management_view(request):
    """Manage existing subscription"""
    company = request.user.profile.company
    if not company or not hasattr(company, 'subscription'):
        return redirect('subscription-plans')
    
    subscription = company.subscription
    payment_methods = company.payment_methods.all().order_by('-is_default')
    
    context = {
        'subscription': subscription,
        'payment_methods': payment_methods,
        'stripe_public_key': settings.STRIPE_PUBLISHABLE_KEY
    }
    return render(request, 'rentals/subscription/management.html', context)

@login_required
def create_portal_session_view(request):
    """Create a Stripe Customer Portal session"""
    try:
        company = request.user.profile.company
        if not company or not company.subscription or not company.subscription.stripe_customer_id:
            messages.error(request, "No active subscription found.")
            return redirect('subscription-plans')
        
        portal_session = create_billing_portal_session(
            company.subscription.stripe_customer_id
        )
        return redirect(portal_session.url)
    except Exception as e:
        messages.error(request, str(e))
        return redirect('subscription-management')

@csrf_exempt
@require_POST
def stripe_webhook_view(request):
    """Handle Stripe webhooks"""
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
    
    try:
        event = handle_webhook_event(payload, sig_header)
    except Exception as e:
        return HttpResponse(str(e), status=400)
    
    # Handle the event
    if event.type == 'customer.subscription.created':
        handle_subscription_created(event.data.object)
    elif event.type == 'customer.subscription.updated':
        handle_subscription_updated(event.data.object)
    elif event.type == 'customer.subscription.deleted':
        handle_subscription_deleted(event.data.object)
    elif event.type == 'invoice.paid':
        handle_invoice_paid(event.data.object)
    elif event.type == 'invoice.payment_failed':
        handle_invoice_failed(event.data.object)
    
    return HttpResponse(status=200)

def handle_subscription_created(subscription_data):
    """Handle subscription created webhook"""
    try:
        company_id = subscription_data.metadata.get('company_id')
        if not company_id:
            return
        
        company = Company.objects.get(id=company_id)
        subscription = Subscription.objects.create(
            company=company,
            stripe_subscription_id=subscription_data.id,
            stripe_customer_id=subscription_data.customer,
            status=subscription_data.status,
            current_period_start=timezone.datetime.fromtimestamp(subscription_data.current_period_start),
            current_period_end=timezone.datetime.fromtimestamp(subscription_data.current_period_end)
        )
        
        # Create payment method record
        if subscription_data.default_payment_method:
            payment_method = get_payment_method(subscription_data.default_payment_method)
            PaymentMethod.objects.create(
                company=company,
                stripe_payment_method_id=payment_method.id,
                card_brand=payment_method.card.brand,
                card_last4=payment_method.card.last4,
                card_exp_month=payment_method.card.exp_month,
                card_exp_year=payment_method.card.exp_year,
                is_default=True
            )
    except Exception as e:
        print(f"Error handling subscription created: {str(e)}")

def handle_subscription_updated(subscription_data):
    """Handle subscription updated webhook"""
    try:
        subscription = Subscription.objects.get(stripe_subscription_id=subscription_data.id)
        subscription.status = subscription_data.status
        subscription.current_period_start = timezone.datetime.fromtimestamp(subscription_data.current_period_start)
        subscription.current_period_end = timezone.datetime.fromtimestamp(subscription_data.current_period_end)
        subscription.cancel_at_period_end = subscription_data.cancel_at_period_end
        if subscription_data.canceled_at:
            subscription.canceled_at = timezone.datetime.fromtimestamp(subscription_data.canceled_at)
        subscription.save()
    except Subscription.DoesNotExist:
        print(f"Subscription not found: {subscription_data.id}")
    except Exception as e:
        print(f"Error handling subscription updated: {str(e)}")

def handle_subscription_deleted(subscription_data):
    """Handle subscription deleted webhook"""
    try:
        subscription = Subscription.objects.get(stripe_subscription_id=subscription_data.id)
        subscription.status = 'canceled'
        subscription.canceled_at = timezone.now()
        subscription.save()
    except Subscription.DoesNotExist:
        print(f"Subscription not found: {subscription_data.id}")
    except Exception as e:
        print(f"Error handling subscription deleted: {str(e)}")

def handle_invoice_paid(invoice_data):
    """Handle invoice paid webhook"""
    from ..models import Invoice
    try:
        subscription = Subscription.objects.get(stripe_subscription_id=invoice_data.subscription)
        Invoice.objects.create(
            company=subscription.company,
            stripe_invoice_id=invoice_data.id,
            amount=invoice_data.amount_paid / 100.0,  # Convert from cents
            status='paid',
            invoice_pdf=invoice_data.invoice_pdf,
            paid_at=timezone.now()
        )
    except Subscription.DoesNotExist:
        print(f"Subscription not found: {invoice_data.subscription}")
    except Exception as e:
        print(f"Error handling invoice paid: {str(e)}")

def handle_invoice_failed(invoice_data):
    """Handle invoice payment failed webhook"""
    try:
        subscription = Subscription.objects.get(stripe_subscription_id=invoice_data.subscription)
        subscription.status = 'past_due'
        subscription.save()
    except Subscription.DoesNotExist:
        print(f"Subscription not found: {invoice_data.subscription}")
    except Exception as e:
        print(f"Error handling invoice failed: {str(e)}")
