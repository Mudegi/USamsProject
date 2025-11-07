# Booking Feature Documentation

## Overview

The booking feature allows customers and functions to reserve inventory items and serialized assets for future dates. This enables:
- **Customer Bookings**: Customers can book items/assets for future dates, pay a deposit, and clear the balance when they actually take the items.
- **Function Bookings**: Functions can book items/assets for scheduled events.

## Key Features

1. **Booking Types**:
   - Customer bookings (linked to a customer)
   - Function bookings (linked to a function/event)

2. **Booking Management**:
   - Create bookings with scheduled pickup and return dates
   - Add multiple items/assets to a booking
   - Pay deposits upfront
   - Track booking status (pending, confirmed, converted, cancelled, expired)
   - Convert bookings to rental orders when items are picked up

3. **Financial Tracking**:
   - Estimated total cost calculation
   - Deposit amount tracking
   - Deposit payment status
   - Balance due calculation

4. **Integration**:
   - Seamlessly converts to rental orders when customer picks up items
   - Applies deposit as initial payment to rental order
   - Handles both inventory items and serialized assets

## Models

### Booking Model
- `booking_type`: 'customer' or 'function'
- `customer`: ForeignKey (required for customer bookings)
- `function`: ForeignKey (required for function bookings)
- `scheduled_pickup_date`: When items will be picked up
- `scheduled_return_date`: When items are expected to be returned
- `estimated_total_cost`: Calculated from line items
- `deposit_amount`: Deposit paid at booking time
- `deposit_paid`: Boolean flag
- `status`: pending, confirmed, converted, cancelled, expired
- `booking_number`: Unique booking reference (auto-generated)
- `converted_rental_order`: Link to rental order if converted

### BookingLineItem Model
- `booking`: ForeignKey to Booking
- `item_type`: 'item' or 'asset'
- `item`: ForeignKey to Item (if item_type is 'item')
- `asset`: ForeignKey to SerializedAsset (if item_type is 'asset')
- `quantity`: Quantity for items (always 1 for assets)
- `daily_rate_at_booking`: Snapshot of rate at booking time
- `estimated_rental_days`: Estimated rental period
- `estimated_line_total`: Calculated total for this line item

## Views

- `booking_list_view`: List all bookings with filtering and search
- `create_booking_view`: Create a new booking
- `booking_detail_view`: View booking details and manage line items
- `add_booking_line_item_view`: Add items/assets to a booking
- `remove_booking_line_item_view`: Remove items from a booking
- `convert_booking_view`: Convert booking to rental order
- `cancel_booking_view`: Cancel a booking
- `mark_deposit_paid_view`: Mark deposit as paid

## URLs

All booking URLs are under `/bookings/`:
- `/bookings/` - List bookings
- `/bookings/create/` - Create new booking
- `/bookings/<id>/` - Booking detail
- `/bookings/<id>/add-item/` - Add line item
- `/bookings/<id>/remove-item/<line_item_id>/` - Remove line item
- `/bookings/<id>/convert/` - Convert to rental order
- `/bookings/<id>/cancel/` - Cancel booking
- `/bookings/<id>/mark-deposit-paid/` - Mark deposit paid

## Workflow

1. **Create Booking**:
   - Select booking type (customer or function)
   - Choose customer or function
   - Set scheduled pickup and return dates
   - Optionally set deposit amount and mark as paid

2. **Add Items**:
   - Add inventory items or serialized assets
   - System calculates estimated totals automatically
   - Rates are snapshot at booking time

3. **Manage Booking**:
   - View booking details
   - Add/remove items (if status is pending or confirmed)
   - Mark deposit as paid
   - Cancel booking if needed

4. **Convert to Rental Order**:
   - When customer picks up items, convert booking to rental order
   - System creates RentalOrder and RentalLineItems
   - For assets, creates DispatchLog entries
   - Applies deposit as initial payment
   - Updates booking status to 'converted'

## Service Functions

### `convert_booking_to_rental_order(booking)`
Converts a booking to a rental order:
- Validates booking can be converted
- Creates RentalOrder with deposit as initial payment
- Creates RentalLineItems for inventory items
- Creates DispatchLog entries for serialized assets
- Updates stock levels
- Links booking to created rental order

## Next Steps

1. **Templates**: Create HTML templates for:
   - `booking_list.html` - List all bookings
   - `create_booking.html` - Create booking form
   - `booking_detail.html` - Booking detail view
   - `add_booking_line_item.html` - Add items form
   - `convert_booking.html` - Convert confirmation
   - `cancel_booking.html` - Cancel confirmation

2. **Migration**: Run migrations to create database tables:
   ```bash
   python manage.py makemigrations rentals
   python manage.py migrate
   ```

3. **Navigation**: Add booking links to navigation menu

4. **Notifications**: Optionally add email notifications for:
   - Booking confirmations
   - Reminders before pickup date
   - Deposit payment confirmations

