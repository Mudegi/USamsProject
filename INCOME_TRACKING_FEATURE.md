# Income Tracking Feature

## Overview
A comprehensive income tracking system that automatically records and tracks all income from rental orders, bookings, asset dispatches, invoices, and manual entries.

## Features

### 1. Income Model (`Income`)
- Tracks income from all sources:
  - Rental orders (base rental + fees)
  - Asset dispatches (rental fees)
  - Bookings (deposits + payments)
  - Invoices (payments received)
  - Manual entries (miscellaneous income)
- Breakdown tracking:
  - Base rental amount
  - Late fees
  - Damage/replacement fees
  - Deposits
  - Other fees
- Payment method tracking (cash, check, credit card, bank transfer, Stripe, other)
- Reference number for checks/transaction IDs
- Links to source transactions (rental orders, bookings, dispatches, invoices)

### 2. Service Functions
All income recording is handled through service functions in `rentals/services.py`:

- `record_rental_order_income()` - Records rental order payments
- `record_booking_deposit_income()` - Records booking deposits
- `record_asset_dispatch_income()` - Records asset rental income
- `record_asset_dispatch_fee_income()` - Records late/damage fees
- `record_invoice_payment_income()` - Records invoice payments
- `record_manual_income()` - Records miscellaneous income
- `calculate_rental_order_base_amount()` - Calculates base rental from line items

### 3. Views
- **Income Dashboard** (`/income/`) - Analytics, trends, and summary stats
- **Income List** (`/income/list/`) - Filterable list with pagination
- **Record Income** (`/income/record/`) - Manual income entry form
- **Income Detail** (`/income/<id>/`) - View individual income records

### 4. Automatic Integration
Income is automatically recorded when:
- ✅ Booking deposits are paid (at creation or when marked paid)
- ✅ Rental order payments are reconciled (fees or base rental)
- ✅ Asset dispatch late fees are paid
- ✅ Asset dispatch damage fees are paid

### 5. Dashboard Features
- **Today's Income** - Total income received today
- **This Month** - Total income for current month
- **This Year** - Total income for current year
- **Total Income** - All-time income
- **Monthly Trend** - Last 6 months income visualization
- **Income by Source** - Breakdown by income type
- **Income by Payment Method** - Breakdown by payment method
- **Recent Transactions** - Last 10 income records

### 6. Filtering & Reporting
Income list supports filtering by:
- Source (rental order, booking, asset dispatch, etc.)
- Payment method
- Customer
- Date range (from/to)
- Search (description, reference number, customer name, notes)

## Usage

### Manual Income Entry
1. Navigate to **Income** → **Record Income**
2. Fill in the form:
   - Customer (optional)
   - Amount (required)
   - Description (required)
   - Payment method
   - Payment date
   - Reference number (optional)
   - Notes (optional)
3. Submit to record the income

### Viewing Income
- **Dashboard**: `/income/` - Overview with analytics
- **List**: `/income/list/` - All income records with filters
- **Detail**: Click any income record to view details

### Automatic Recording
Income is automatically recorded when:
- A booking deposit is marked as paid
- A rental order payment is reconciled
- An asset dispatch fee is paid
- An invoice payment is received

## Database Migration

To apply the new Income model, run:

```bash
python manage.py makemigrations rentals
python manage.py migrate
```

## Future Enhancements
- Function income tracking (if functions charge fees)
- Export income reports to Excel/PDF
- Income forecasts/predictions
- Payment method analytics
- Customer payment history reports
- Integration with accounting software

