# Stripe Payment Configuration Guide

## Step 1: Get Your Stripe Test Keys

1. **Sign up for Stripe** (if you don't have an account):
   - Go to: https://stripe.com
   - Click "Sign up" (it's free)
   - Create an account

2. **Get your Test API Keys**:
   - Log in to Stripe Dashboard: https://dashboard.stripe.com
   - Make sure you're in **Test mode** (toggle in the top right)
   - Go to: **Developers** → **API keys**
   - You'll see:
     - **Publishable key** (starts with `pk_test_...`)
     - **Secret key** (starts with `sk_test_...`) - Click "Reveal test key"

## Step 2: Create .env File

Create a file named `.env` in your project root directory (`C:\Users\EmmaH\usams_project\.env`)

Add these lines (replace with your actual keys):

```env
# Stripe Configuration
STRIPE_SECRET_KEY=sk_test_your_actual_secret_key_here
STRIPE_PUBLISHABLE_KEY=pk_test_your_actual_publishable_key_here
```

**Example:**
```env
STRIPE_SECRET_KEY=sk_test_51AbC123XyZ789...
STRIPE_PUBLISHABLE_KEY=pk_test_51AbC123XyZ789...
```

## Step 3: Verify Configuration

After creating the `.env` file, restart your Django development server:

```bash
python manage.py runserver
```

## Step 4: Enable Deposit Payment

### Option A: Using Django Admin
1. Go to: http://127.0.0.1:8000/admin/
2. Navigate to: **Rentals** → **Companies**
3. Click on your company
4. In **Public Booking Settings**:
   - ✅ Check **Stripe enabled**
   - ✅ Check **Require deposit**
   - Set **Deposit percentage** to `50.00` (or your preferred percentage)
5. Click **Save**

### Option B: Using Management Command
```bash
python manage.py enable_deposit
```

## Step 5: Test the Payment

1. Visit your public booking page:
   ```
   http://127.0.0.1:8000/public/Kaleb-Rental-Services/book/
   ```

2. Fill out the booking form and select items

3. You should see:
   - "Deposit Required (50%)" section
   - Calculated deposit amount
   - Button: "Submit & Pay Deposit"

4. Click "Submit & Pay Deposit"

5. You'll be redirected to Stripe Checkout

6. **Use Stripe Test Card**:
   - Card Number: `4242 4242 4242 4242`
   - Expiry: Any future date (e.g., `12/25`)
   - CVC: Any 3 digits (e.g., `123`)
   - ZIP: Any 5 digits (e.g., `12345`)

7. Complete the payment - your booking will be automatically confirmed!

## Important Notes

- **Test Mode**: Make sure you're using test keys (start with `sk_test_` and `pk_test_`)
- **Production**: When ready for production, switch to live keys (start with `sk_live_` and `pk_live_`)
- **Security**: Never commit your `.env` file to git (it's already in `.gitignore`)

## Troubleshooting

### "Payment processing is not configured"
- Check that your `.env` file exists in the project root
- Verify the keys start with `sk_test_` and `pk_test_`
- Restart your Django server after creating/updating `.env`

### "Stripe is not installed"
- Run: `pip install stripe`

### Payment not working
- Check browser console for errors
- Verify Stripe keys are correct in `.env`
- Make sure you're using test mode keys (not live keys)

