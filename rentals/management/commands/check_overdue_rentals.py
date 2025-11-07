"""
Management command to check for overdue rentals and send notifications
Run this daily via cron to check for overdue rentals
"""
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from rentals.models import RentalOrder, Booking
from rentals.notification_service import notify_overdue_rental, notify_booking_reminder


class Command(BaseCommand):
    help = 'Check for overdue rentals and upcoming bookings, send notifications'

    def handle(self, *args, **options):
        today = timezone.now().date()
        
        # Check for overdue rental orders
        overdue_orders = RentalOrder.objects.filter(
            expected_return_date__lt=today,
            is_finalized=False,
            actual_return_date__isnull=True
        ).select_related('company', 'customer')
        
        overdue_count = 0
        for order in overdue_orders:
            try:
                notify_overdue_rental(order)
                overdue_count += 1
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(f'Failed to notify for order #{order.id}: {str(e)}')
                )
        
        # Check for bookings due tomorrow (reminder)
        tomorrow = today + timedelta(days=1)
        upcoming_bookings = Booking.objects.filter(
            scheduled_pickup_date=tomorrow,
            status__in=['pending', 'confirmed']
        ).select_related('company', 'customer', 'function')
        
        reminder_count = 0
        for booking in upcoming_bookings:
            try:
                notify_booking_reminder(booking)
                reminder_count += 1
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(f'Failed to send reminder for booking #{booking.id}: {str(e)}')
                )
        
        self.stdout.write(
            self.style.SUCCESS(
                f'Successfully processed {overdue_count} overdue rentals and '
                f'{reminder_count} booking reminders.'
            )
        )

