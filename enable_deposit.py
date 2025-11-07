"""
Script to enable deposit payment for a company
Run: python manage.py shell < enable_deposit.py
Or: python enable_deposit.py (if run from project root)
"""
import os
import django

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'usams.settings')
django.setup()

from rentals.models import Company

# Get the company (assuming Kaleb Rental Services based on previous context)
company = Company.objects.filter(public_bookings_enabled=True).first()

if not company:
    print("No company with public bookings enabled found.")
    print("Available companies:")
    for c in Company.objects.all():
        print(f"  - {c.name} (slug: {c.public_slug})")
else:
    print(f"Found company: {company.name}")
    print(f"Current settings:")
    print(f"  - Stripe Enabled: {company.stripe_enabled}")
    print(f"  - Require Deposit: {company.require_deposit}")
    print(f"  - Deposit Percentage: {company.deposit_percentage}%")
    print()
    
    # Enable deposit payment
    company.stripe_enabled = True
    company.require_deposit = True
    company.deposit_percentage = 50.00  # 50% deposit
    company.save()
    
    print("✅ Deposit payment enabled!")
    print(f"  - Stripe Enabled: {company.stripe_enabled}")
    print(f"  - Require Deposit: {company.require_deposit}")
    print(f"  - Deposit Percentage: {company.deposit_percentage}%")
    print()
    print("⚠️  IMPORTANT: Make sure you have Stripe keys configured in your .env file:")
    print("   STRIPE_SECRET_KEY=sk_test_...")
    print("   STRIPE_PUBLISHABLE_KEY=pk_test_...")
    print()
    print("You can now test the deposit payment at:")
    print(f"   http://127.0.0.1:8000/public/{company.public_slug}/book/")

