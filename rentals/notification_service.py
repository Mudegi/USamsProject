"""
Notification service for sending in-app and email notifications
"""
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
from django.utils import timezone
from .models import Notification, NotificationPreference, Company
import logging

logger = logging.getLogger('rentals')


def get_or_create_preferences(user, company):
    """Get or create notification preferences for a user"""
    preferences, created = NotificationPreference.objects.get_or_create(
        user=user,
        company=company,
        defaults={
            'email_booking_created': True,
            'email_booking_reminder': True,
            'email_payment_received': True,
            'email_payment_reminder': True,
            'email_low_stock': True,
            'email_overdue_rental': True,
            'email_overdue_payment': True,
            'email_function_reminder': True,
            'email_system_alerts': True,
            'in_app_enabled': True,
        }
    )
    return preferences


def should_send_email(notification_type, user, company):
    """Check if email should be sent based on user preferences"""
    try:
        preferences = NotificationPreference.objects.get(user=user, company=company)
        field_map = {
            'booking_created': 'email_booking_created',
            'booking_reminder': 'email_booking_reminder',
            'booking_confirmed': 'email_booking_created',
            'booking_cancelled': 'email_booking_created',
            'booking_converted': 'email_booking_created',
            'payment_received': 'email_payment_received',
            'payment_reminder': 'email_payment_reminder',
            'low_stock': 'email_low_stock',
            'overdue_rental': 'email_overdue_rental',
            'overdue_payment': 'email_overdue_payment',
            'function_reminder': 'email_function_reminder',
            'system_alert': 'email_system_alerts',
            'item_returned': 'email_payment_received',
        }
        field_name = field_map.get(notification_type, 'email_system_alerts')
        return getattr(preferences, field_name, True)
    except NotificationPreference.DoesNotExist:
        return True  # Default to sending if preferences don't exist


def create_notification(
    notification_type,
    title,
    message,
    user=None,
    company=None,
    priority='normal',
    related_object=None,
    action_url='',
    send_email=True
):
    """
    Create a notification (in-app and optionally email)
    
    Args:
        notification_type: One of Notification.NOTIFICATION_TYPES
        title: Notification title
        message: Notification message
        user: User to notify (None for company-wide)
        company: Company context
        priority: 'low', 'normal', 'high', or 'urgent'
        related_object: Model instance to link to
        action_url: URL to view related object
        send_email: Whether to send email notification
    """
    # Get content type if related object provided
    content_type = None
    object_id = None
    if related_object:
        content_type = ContentType.objects.get_for_model(related_object.__class__)
        object_id = related_object.pk
    
    # Create in-app notification
    notification = Notification.objects.create(
        user=user,
        company=company,
        notification_type=notification_type,
        title=title,
        message=message,
        priority=priority,
        content_type=content_type,
        object_id=object_id,
        action_url=action_url,
    )
    
    # Send email if requested and user has email
    if send_email and user and user.email:
        if should_send_email(notification_type, user, company):
            try:
                send_notification_email(notification, user)
                notification.email_sent = True
                notification.email_sent_at = timezone.now()
                notification.save(update_fields=['email_sent', 'email_sent_at'])
            except Exception as e:
                logger.error(f"Failed to send notification email: {str(e)}", exc_info=True)
    
    return notification


def send_notification_email(notification, user):
    """Send email notification"""
    # Determine email template based on notification type
    template_map = {
        'booking_created': 'rentals/email/booking_created.html',
        'booking_confirmed': 'rentals/email/booking_confirmed.html',
        'booking_reminder': 'rentals/email/booking_reminder.html',
        'booking_cancelled': 'rentals/email/booking_cancelled.html',
        'payment_received': 'rentals/email/payment_received.html',
        'payment_reminder': 'rentals/email/payment_reminder.html',
        'low_stock': 'rentals/email/low_stock.html',
        'overdue_rental': 'rentals/email/overdue_rental.html',
        'overdue_payment': 'rentals/email/overdue_payment.html',
        'function_reminder': 'rentals/email/function_reminder.html',
        'item_returned': 'rentals/email/item_returned.html',
    }
    
    template_name = template_map.get(notification.notification_type, 'rentals/email/generic_notification.html')
    
    # Build context
    context = {
        'notification': notification,
        'user': user,
        'site_name': getattr(settings, 'SITE_NAME', 'USAMS'),
        'site_url': getattr(settings, 'SITE_URL', 'http://localhost:8000'),
        'action_url': notification.action_url or '',
    }
    
    # Render email
    try:
        html_message = render_to_string(template_name, context)
        plain_message = strip_tags(html_message)
        
        send_mail(
            subject=notification.title,
            message=plain_message,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@usams.com'),
            recipient_list=[user.email],
            html_message=html_message,
            fail_silently=False,
        )
    except Exception as e:
        logger.error(f"Error rendering email template {template_name}: {str(e)}", exc_info=True)
        # Fallback to generic template
        try:
            html_message = render_to_string('rentals/email/generic_notification.html', context)
            plain_message = strip_tags(html_message)
            send_mail(
                subject=notification.title,
                message=plain_message,
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@usams.com'),
                recipient_list=[user.email],
                html_message=html_message,
                fail_silently=False,
            )
        except Exception as e2:
            logger.error(f"Failed to send fallback email: {str(e2)}", exc_info=True)
            raise


def notify_booking_created(booking, user=None):
    """Notify when a booking is created"""
    company = booking.company
    customer_name = booking.customer.name if booking.customer else booking.function.name if booking.function else 'Customer'
    
    # Notify company users
    company_users = User.objects.filter(profile__company=company, is_active=True)
    for company_user in company_users:
        create_notification(
            notification_type='booking_created',
            title=f'New Booking: {booking.booking_number}',
            message=f'Booking {booking.booking_number} created for {customer_name}. Pickup scheduled for {booking.scheduled_pickup_date}.',
            user=company_user,
            company=company,
            priority='normal',
            related_object=booking,
            action_url=f'/bookings/{booking.id}/',
            send_email=True
        )
    
    # Notify customer - extract email from contact_info
    if booking.customer:
        customer_email = None
        
        # Try to extract email from contact_info
        # Format is usually: "phone\nEmail: email@example.com" or just "email@example.com"
        contact_info = booking.customer.contact_info or ''
        
        # Look for email pattern in contact_info
        import re
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        email_matches = re.findall(email_pattern, contact_info)
        
        if email_matches:
            customer_email = email_matches[0]  # Take the first email found
        
        # Also check if customer has a direct email attribute (for backward compatibility)
        if hasattr(booking.customer, 'email') and booking.customer.email:
            customer_email = booking.customer.email
        
        if customer_email:
            # Create notification for customer (if they have a user account)
            customer_user = User.objects.filter(email=customer_email).first()
            if customer_user:
                create_notification(
                    notification_type='booking_created',
                    title=f'Booking Confirmation: {booking.booking_number}',
                    message=f'Your booking {booking.booking_number} has been confirmed. Pickup scheduled for {booking.scheduled_pickup_date}.',
                    user=customer_user,
                    company=company,
                    priority='normal',
                    related_object=booking,
                    action_url=f'/bookings/{booking.id}/',
                    send_email=True
                )
            else:
                # Send email to customer even if they don't have an account
                try:
                    context = {
                        'booking': booking,
                        'customer': booking.customer,
                        'company': company,
                        'site_name': getattr(settings, 'SITE_NAME', 'USAMS'),
                        'site_url': getattr(settings, 'SITE_URL', 'http://localhost:8000'),
                    }
                    html_message = render_to_string('rentals/email/booking_created.html', context)
                    plain_message = strip_tags(html_message)
                    send_mail(
                        subject=f'Booking Confirmation: {booking.booking_number} - {company.name}',
                        message=plain_message,
                        from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@usams.com'),
                        recipient_list=[customer_email],
                        html_message=html_message,
                        fail_silently=False,
                    )
                    logger.info(f"Booking confirmation email sent to {customer_email} for booking {booking.booking_number}")
                except Exception as e:
                    logger.error(f"Failed to send booking email to customer {customer_email}: {str(e)}", exc_info=True)


def notify_payment_received(income, amount, payment_method='cash'):
    """Notify when a payment is received"""
    # This will be called from income recording functions
    company = income.company if hasattr(income, 'company') else None
    if not company:
        return
    
    # Get customer name if available
    customer_name = ''
    if hasattr(income, 'customer') and income.customer:
        customer_name = f' from {income.customer.name}'
    
    # Build action URL
    action_url = ''
    if hasattr(income, 'rental_order') and income.rental_order:
        action_url = f'/rental-orders/{income.rental_order.id}/'
    elif hasattr(income, 'booking') and income.booking:
        action_url = f'/bookings/{income.booking.id}/'
    
    # Notify company users
    company_users = User.objects.filter(profile__company=company, is_active=True)
    for company_user in company_users:
        create_notification(
            notification_type='payment_received',
            title=f'Payment Received: ${amount:.2f}',
            message=f'Payment of ${amount:.2f}{customer_name} received via {payment_method}.',
            user=company_user,
            company=company,
            priority='normal',
            related_object=income,
            action_url=action_url,
            send_email=True
        )


def notify_low_stock(item, company):
    """Notify when item stock is low"""
    company_users = User.objects.filter(profile__company=company, is_active=True)
    for company_user in company_users:
        create_notification(
            notification_type='low_stock',
            title=f'Low Stock Alert: {item.name}',
            message=f'{item.name} is running low. Current stock: {item.current_stock} {item.get_unit_of_measure_display()}. Threshold: {item.low_stock_threshold}.',
            user=company_user,
            company=company,
            priority='high',
            related_object=item,
            action_url=f'/items/{item.id}/',
            send_email=True
        )


def notify_overdue_rental(rental_order):
    """Notify when a rental is overdue"""
    company = rental_order.company
    days_overdue = (timezone.now().date() - rental_order.expected_return_date).days
    
    company_users = User.objects.filter(profile__company=company, is_active=True)
    for company_user in company_users:
        create_notification(
            notification_type='overdue_rental',
            title=f'Overdue Rental: Order #{rental_order.company_order_number}',
            message=f'Rental order #{rental_order.company_order_number} for {rental_order.customer.name} is {days_overdue} day(s) overdue. Expected return: {rental_order.expected_return_date}.',
            user=company_user,
            company=company,
            priority='urgent',
            related_object=rental_order,
            action_url=f'/rental-orders/{rental_order.id}/',
            send_email=True
        )
    
    # Notify customer if they have an account
    if rental_order.customer and rental_order.customer.email:
        customer_user = User.objects.filter(email=rental_order.customer.email).first()
        if customer_user:
            create_notification(
                notification_type='overdue_rental',
                title=f'Overdue Rental Reminder',
                message=f'Your rental order #{rental_order.company_order_number} was due on {rental_order.expected_return_date}. Please return items as soon as possible.',
                user=customer_user,
                company=company,
                priority='high',
                related_object=rental_order,
                action_url=f'/rental-orders/{rental_order.id}/',
                send_email=True
            )


def notify_booking_reminder(booking):
    """Notify about upcoming booking (1 day before pickup)"""
    company = booking.company
    customer_name = booking.customer.name if booking.customer else booking.function.name if booking.function else 'Customer'
    
    company_users = User.objects.filter(profile__company=company, is_active=True)
    for company_user in company_users:
        create_notification(
            notification_type='booking_reminder',
            title=f'Booking Reminder: {booking.booking_number}',
            message=f'Booking {booking.booking_number} for {customer_name} is scheduled for pickup tomorrow ({booking.scheduled_pickup_date}).',
            user=company_user,
            company=company,
            priority='normal',
            related_object=booking,
            action_url=f'/bookings/{booking.id}/',
            send_email=True
        )


def notify_company_users(company, notification_type, title, message, priority='normal', related_object=None, action_url=''):
    """Notify all active users in a company"""
    company_users = User.objects.filter(profile__company=company, is_active=True)
    for company_user in company_users:
        create_notification(
            notification_type=notification_type,
            title=title,
            message=message,
            user=company_user,
            company=company,
            priority=priority,
            related_object=related_object,
            action_url=action_url,
            send_email=True
        )

