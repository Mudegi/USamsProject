"""
Interactive script to help configure Stripe keys
Run: python setup_stripe.py
"""
import os
from pathlib import Path

def create_env_file():
    """Create or update .env file with Stripe configuration"""
    env_path = Path('.env')
    
    print("=" * 60)
    print("Stripe Payment Configuration Setup")
    print("=" * 60)
    print()
    print("To get your Stripe test keys:")
    print("1. Go to: https://dashboard.stripe.com/test/apikeys")
    print("2. Sign up or log in to Stripe")
    print("3. Make sure you're in TEST mode")
    print("4. Copy your Publishable key (pk_test_...)")
    print("5. Copy your Secret key (sk_test_...)")
    print()
    
    # Check if .env exists
    existing_content = {}
    if env_path.exists():
        print("⚠️  .env file already exists. Reading current values...")
        with open(env_path, 'r') as f:
            for line in f:
                line = line.strip()
                if '=' in line and not line.startswith('#'):
                    key, value = line.split('=', 1)
                    existing_content[key.strip()] = value.strip()
        print()
    
    # Get Stripe keys
    print("Enter your Stripe keys (or press Enter to keep existing values):")
    print()
    
    current_secret = existing_content.get('STRIPE_SECRET_KEY', '')
    current_publishable = existing_content.get('STRIPE_PUBLISHABLE_KEY', '')
    
    secret_key = input(f"Stripe Secret Key (sk_test_...): [{current_secret}] ").strip()
    if not secret_key:
        secret_key = current_secret
    
    publishable_key = input(f"Stripe Publishable Key (pk_test_...): [{current_publishable}] ").strip()
    if not publishable_key:
        publishable_key = current_publishable
    
    # Validate keys
    if secret_key and not secret_key.startswith('sk_test_'):
        print("⚠️  Warning: Secret key should start with 'sk_test_' for test mode")
        confirm = input("Continue anyway? (y/n): ").strip().lower()
        if confirm != 'y':
            print("Cancelled.")
            return
    
    if publishable_key and not publishable_key.startswith('pk_test_'):
        print("⚠️  Warning: Publishable key should start with 'pk_test_' for test mode")
        confirm = input("Continue anyway? (y/n): ").strip().lower()
        if confirm != 'y':
            print("Cancelled.")
            return
    
    # Read existing .env content
    env_lines = []
    if env_path.exists():
        with open(env_path, 'r') as f:
            env_lines = f.readlines()
    
    # Update or add Stripe keys
    updated_lines = []
    stripe_secret_found = False
    stripe_publishable_found = False
    
    for line in env_lines:
        if line.strip().startswith('STRIPE_SECRET_KEY='):
            updated_lines.append(f'STRIPE_SECRET_KEY={secret_key}\n')
            stripe_secret_found = True
        elif line.strip().startswith('STRIPE_PUBLISHABLE_KEY='):
            updated_lines.append(f'STRIPE_PUBLISHABLE_KEY={publishable_key}\n')
            stripe_publishable_found = True
        else:
            updated_lines.append(line)
    
    # Add keys if they don't exist
    if not stripe_secret_found:
        updated_lines.append(f'STRIPE_SECRET_KEY={secret_key}\n')
    if not stripe_publishable_found:
        updated_lines.append(f'STRIPE_PUBLISHABLE_KEY={publishable_key}\n')
    
    # Write .env file
    with open(env_path, 'w') as f:
        f.writelines(updated_lines)
    
    print()
    print("✅ Stripe keys configured successfully!")
    print()
    print("Next steps:")
    print("1. Restart your Django server: python manage.py runserver")
    print("2. Enable deposit payment in Django Admin or run: python manage.py enable_deposit")
    print("3. Test at: http://127.0.0.1:8000/public/Kaleb-Rental-Services/book/")
    print()

if __name__ == '__main__':
    try:
        create_env_file()
    except KeyboardInterrupt:
        print("\n\nCancelled.")
    except Exception as e:
        print(f"\n❌ Error: {e}")

