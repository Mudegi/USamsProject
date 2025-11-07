# rentals/management/commands/check_function_availability.py
from django.core.management.base import BaseCommand
from rentals.services import check_upcoming_function_availability


class Command(BaseCommand):
    help = 'Check upcoming function availability and create alerts 2 days before function dates'

    def handle(self, *args, **options):
        """
        This command should be run daily (e.g., via cron) to check for functions
        happening in 2 days and create alerts if items/assets are not available.
        """
        try:
            alerts = check_upcoming_function_availability()
            
            if alerts:
                self.stdout.write(
                    self.style.SUCCESS(
                        f'Successfully checked functions. Created {len(alerts)} alert(s).'
                    )
                )
                for alert in alerts:
                    self.stdout.write(
                        f'  - Alert created for {alert.company.name}: {alert.message[:80]}...'
                    )
            else:
                self.stdout.write(
                    self.style.SUCCESS('Successfully checked functions. No alerts needed.')
                )
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Error checking function availability: {str(e)}')
            )
            raise

