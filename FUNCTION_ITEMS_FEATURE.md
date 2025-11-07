# Function Items & Assets Feature

## Overview
This feature allows functions (memorial services, events) to book inventory items and serialized assets. The system marks these items as "booked" for the function date and alerts users 2 days before the function to ensure availability.

## Features

### 1. FunctionItemAssignment Model
- Links items/assets to functions
- Tracks booking status (booked, dispatched, returned, cancelled)
- Supports both inventory items (with quantity) and serialized assets (quantity always 1)
- Includes notes for each assignment

### 2. Function Management
- **Add Items/Assets**: When creating or editing a function, you can add items and assets
- **View Assignments**: Function detail page shows all assigned items/assets
- **Remove Assignments**: Can remove items/assets from functions

### 3. Dashboard Integration
- **Item Dashboard**: Shows which items are booked for upcoming functions
- **Asset Dashboard**: Shows which assets are booked for upcoming functions
- Booking information displays the function name and date

### 4. Alert System
- **2-Day Alert**: Automatically checks for functions happening in 2 days
- **Availability Check**: Verifies if items/assets are available
- **Alert Creation**: Creates alerts if items/assets are not available
- Alerts include details about which items/assets need attention

## Usage

### Adding Items/Assets to Functions

1. Navigate to a function detail page
2. Click "Add Item/Asset"
3. Choose either:
   - **Inventory Item**: Select item and quantity
   - **Serialized Asset**: Select specific asset
4. Add notes if needed
5. Save

### Viewing Booked Items

- **Item Dashboard**: Items show booking status with function name and date
- **Asset Dashboard**: Assets show booking status with function name and date
- **Function Detail**: Shows all assigned items/assets with their status

### Alert System

The alert system runs automatically (via scheduled task or management command) to:
1. Find functions happening in 2 days
2. Check all assigned items/assets for availability
3. Create alerts if items are low stock or assets are not available

## Database Migration

To apply the FunctionItemAssignment model, run:

```bash
python manage.py makemigrations rentals
python manage.py migrate
```

## Alert Check Command

Create a management command to run the alert check daily:

```python
# rentals/management/commands/check_function_availability.py
from django.core.management.base import BaseCommand
from rentals.services import check_upcoming_function_availability

class Command(BaseCommand):
    help = 'Check upcoming function availability and create alerts'

    def handle(self, *args, **options):
        alerts = check_upcoming_function_availability()
        self.stdout.write(
            self.style.SUCCESS(f'Successfully checked functions. Created {len(alerts)} alerts.')
        )
```

Then schedule it to run daily (e.g., via cron):
```bash
# Run daily at 9 AM
0 9 * * * cd /path/to/project && python manage.py check_function_availability
```

## Future Enhancements
- Dispatch items/assets directly from function assignments
- Mark items as returned after function completion
- Function-specific inventory reports
- Bulk assignment of items/assets to functions
- Integration with booking system

