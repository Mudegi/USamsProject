"""
Django management command to enable deposit payment for a company
Usage: python manage.py enable_deposit [company_slug]
"""
from django.core.management.base import BaseCommand
from rentals.models import Company


class Command(BaseCommand):
    help = 'Enable deposit payment for a company'

    def add_arguments(self, parser):
        parser.add_argument(
            'company_slug',
            nargs='?',
            type=str,
            help='Company public slug (optional, will use first company with public bookings enabled)',
        )
        parser.add_argument(
            '--percentage',
            type=float,
            default=50.0,
            help='Deposit percentage (default: 50.0)',
        )

    def handle(self, *args, **options):
        company_slug = options.get('company_slug')
        deposit_percentage = options.get('percentage', 50.0)
        
        if company_slug:
            try:
                company = Company.objects.get(public_slug=company_slug)
            except Company.DoesNotExist:
                self.stdout.write(self.style.ERROR(f'Company with slug "{company_slug}" not found.'))
                return
        else:
            company = Company.objects.filter(public_bookings_enabled=True).first()
            if not company:
                self.stdout.write(self.style.ERROR('No company with public bookings enabled found.'))
                self.stdout.write('Available companies:')
                for c in Company.objects.all():
                    self.stdout.write(f'  - {c.name} (slug: {c.public_slug})')
                return
        
        self.stdout.write(f'Found company: {company.name}')
        self.stdout.write(f'Current settings:')
        self.stdout.write(f'  - Stripe Enabled: {company.stripe_enabled}')
        self.stdout.write(f'  - Require Deposit: {company.require_deposit}')
        self.stdout.write(f'  - Deposit Percentage: {company.deposit_percentage}%')
        self.stdout.write('')
        
        # Enable deposit payment
        company.stripe_enabled = True
        company.require_deposit = True
        company.deposit_percentage = deposit_percentage
        company.save()
        
        self.stdout.write(self.style.SUCCESS('✅ Deposit payment enabled!'))
        self.stdout.write(f'  - Stripe Enabled: {company.stripe_enabled}')
        self.stdout.write(f'  - Require Deposit: {company.require_deposit}')
        self.stdout.write(f'  - Deposit Percentage: {company.deposit_percentage}%')
        self.stdout.write('')
        self.stdout.write(self.style.WARNING('⚠️  IMPORTANT: Make sure you have Stripe keys configured in your .env file:'))
        self.stdout.write('   STRIPE_SECRET_KEY=sk_test_...')
        self.stdout.write('   STRIPE_PUBLISHABLE_KEY=pk_test_...')
        self.stdout.write('')
        self.stdout.write('You can now test the deposit payment at:')
        self.stdout.write(self.style.SUCCESS(f'   http://127.0.0.1:8000/public/{company.public_slug}/book/'))

