import stripe
from django.conf import settings
from django.urls import reverse

stripe.api_key = settings.STRIPE_SECRET_KEY

def create_stripe_customer(company, payment_method_id=None):
    """Create a Stripe customer for a company"""
    try:
        customer = stripe.Customer.create(
            name=company.name,
            email=company.email,
            metadata={
                'company_id': company.id,
            },
            payment_method=payment_method_id
        )
        return customer
    except stripe.error.StripeError as e:
        raise Exception(f"Failed to create Stripe customer: {str(e)}")

def create_subscription(customer_id, price_id, payment_method_id=None):
    """Create a Stripe subscription"""
    try:
        if payment_method_id:
            # Attach payment method to customer
            stripe.PaymentMethod.attach(
                payment_method_id,
                customer=customer_id,
            )
            
            # Set as default payment method
            stripe.Customer.modify(
                customer_id,
                invoice_settings={
                    'default_payment_method': payment_method_id,
                },
            )

        # Create the subscription
        subscription = stripe.Subscription.create(
            customer=customer_id,
            items=[{'price': price_id}],
            payment_behavior='default_incomplete',
            payment_settings={'save_default_payment_method': 'on_subscription'},
            expand=['latest_invoice.payment_intent'],
        )
        return subscription
    except stripe.error.StripeError as e:
        raise Exception(f"Failed to create subscription: {str(e)}")

def cancel_subscription(subscription_id):
    """Cancel a Stripe subscription"""
    try:
        return stripe.Subscription.delete(subscription_id)
    except stripe.error.StripeError as e:
        raise Exception(f"Failed to cancel subscription: {str(e)}")

def create_checkout_session(company, price_id, success_url=None, cancel_url=None):
    """Create a Stripe Checkout Session"""
    try:
        if not success_url:
            success_url = settings.SITE_URL + reverse('subscription-success')
        if not cancel_url:
            cancel_url = settings.SITE_URL + reverse('subscription-cancel')

        checkout_session = stripe.checkout.Session.create(
            customer_email=company.email if not company.subscription else None,
            customer=company.subscription.stripe_customer_id if company.subscription else None,
            payment_method_types=['card'],
            line_items=[{
                'price': price_id,
                'quantity': 1,
            }],
            mode='subscription',
            success_url=success_url,
            cancel_url=cancel_url,
            metadata={
                'company_id': company.id,
            }
        )
        return checkout_session
    except stripe.error.StripeError as e:
        raise Exception(f"Failed to create checkout session: {str(e)}")

def create_billing_portal_session(customer_id, return_url=None):
    """Create a Stripe Billing Portal Session"""
    try:
        if not return_url:
            return_url = settings.SITE_URL + reverse('subscription-management')

        portal_session = stripe.billing_portal.Session.create(
            customer=customer_id,
            return_url=return_url,
        )
        return portal_session
    except stripe.error.StripeError as e:
        raise Exception(f"Failed to create billing portal session: {str(e)}")

def get_payment_method(payment_method_id):
    """Get payment method details from Stripe"""
    try:
        return stripe.PaymentMethod.retrieve(payment_method_id)
    except stripe.error.StripeError as e:
        raise Exception(f"Failed to retrieve payment method: {str(e)}")

def handle_webhook_event(payload, sig_header):
    """Handle Stripe webhook events"""
    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
        return event
    except stripe.error.SignatureVerificationError as e:
        raise Exception("Invalid signature")
    except Exception as e:
        raise Exception(f"Webhook error: {str(e)}")
