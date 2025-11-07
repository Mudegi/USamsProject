# Environment Variables Setup Guide

## Quick Start

1. **Copy the example file:**
   ```bash
   cp .env.example .env
   ```
   Or on Windows:
   ```powershell
   Copy-Item .env.example .env
   ```

2. **Install python-dotenv (recommended):**
   ```bash
   pip install python-dotenv
   ```

3. **Edit the `.env` file** and fill in your actual values

4. **Generate a new SECRET_KEY:**
   ```bash
   python manage.py shell -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   ```
   Copy the output and paste it as `SECRET_KEY` in your `.env` file.

## Important Notes

- **NEVER commit the `.env` file** to version control
- The `.env` file is already in `.gitignore`
- For production, use actual environment variables or a secret management service (AWS Secrets Manager, Azure Key Vault, etc.)
- If `python-dotenv` is not installed, you can set environment variables directly in your system

## Required Variables

### Critical (Must Set):
- `SECRET_KEY` - Django secret key (generate a new one)
- `DB_PASSWORD` - Your database password
- `EMAIL_HOST_USER` - Your email address
- `EMAIL_HOST_PASSWORD` - Your email app password
- `STRIPE_SECRET_KEY` - Your Stripe secret key (if using Stripe)

### Optional (Have Defaults):
- `DEBUG` - Set to `False` in production
- `ALLOWED_HOSTS` - Comma-separated list of allowed hosts
- `DB_NAME`, `DB_USER`, `DB_HOST`, `DB_PORT` - Database settings

## Production Deployment

For production, **do not** rely on `.env` files. Instead:

1. Set environment variables directly on your server/hosting platform
2. Use a secrets management service
3. Ensure `DEBUG=False` and `ALLOWED_HOSTS` is properly configured

## Current Security Status

✅ **FIXED**: SECRET_KEY is now loaded from environment variables
✅ **FIXED**: Database password is now loaded from environment variables  
✅ **FIXED**: Email credentials are now loaded from environment variables
✅ **FIXED**: Stripe keys are now loaded from environment variables
✅ **FIXED**: `.gitignore` includes `.env` files

