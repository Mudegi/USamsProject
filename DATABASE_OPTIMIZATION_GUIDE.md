# Database Query Optimization Guide

## Overview

This guide helps you optimize database queries to improve performance, especially as your data grows.

## Current Status

✅ **Some views already optimized:**
- `site_list_view` - Uses `prefetch_related` for employees
- `invoice_list_view` - Uses `select_related` and `prefetch_related`
- `status_page_view` - Uses `prefetch_related` for related objects

⚠️ **Views that need optimization:**
- `customer_detail_view` - Multiple queries that could be optimized
- `home_dashboard_view` - Could benefit from select_related
- Many list views that fetch related objects

## Common Optimization Patterns

### 1. select_related() - For ForeignKey and OneToOne

**Use when:** You need to access a related object via ForeignKey or OneToOne

**Before:**
```python
orders = RentalOrder.objects.filter(company=user_company)
# Each order.customer access triggers a new query
for order in orders:
    print(order.customer.name)  # N+1 query problem!
```

**After:**
```python
orders = RentalOrder.objects.filter(company=user_company).select_related(
    'customer', 'company'
)
# All related objects fetched in one query
for order in orders:
    print(order.customer.name)  # No additional queries!
```

### 2. prefetch_related() - For ManyToMany and Reverse ForeignKey

**Use when:** You need to access reverse relationships or ManyToMany

**Before:**
```python
customers = Customer.objects.filter(company=user_company)
# Each customer.rentalorder_set access triggers a new query
for customer in customers:
    print(customer.rentalorder_set.count())  # N+1 query problem!
```

**After:**
```python
customers = Customer.objects.filter(company=user_company).prefetch_related(
    'rentalorder_set'
)
# All related orders fetched in one query
for customer in customers:
    print(customer.rentalorder_set.count())  # No additional queries!
```

### 3. only() and defer() - Limit Fields

**Use when:** You only need specific fields

```python
# Only fetch name and email fields
customers = Customer.objects.only('name', 'email')

# Fetch all fields except large ones
assets = SerializedAsset.objects.defer('condition_notes')
```

### 4. Prefetch with Custom Queryset

**Use when:** You need to filter or order related objects

```python
from django.db.models import Prefetch

customers = Customer.objects.prefetch_related(
    Prefetch(
        'rentalorder_set',
        queryset=RentalOrder.objects.filter(is_finalized=True).select_related('customer'),
        to_attr='finalized_orders'
    )
)
```

## Examples to Fix

### Example 1: customer_detail_view

**Current (inefficient):**
```python
unreconciled_orders = RentalOrder.objects.filter(
    customer=customer,
    company=user_company,
    is_fully_reconciled=False,
    is_finalized=True
)
# Accessing customer.company triggers new query if not selected
```

**Optimized:**
```python
unreconciled_orders = RentalOrder.objects.filter(
    customer=customer,
    company=user_company,
    is_fully_reconciled=False,
    is_finalized=True
).select_related('customer', 'company')
```

### Example 2: home_dashboard_view

**Current:**
```python
assets_rented_count = SerializedAsset.objects.filter(
    company=user_company, 
    status='Rented'
).count()
```

**Optimized (if you need the objects later):**
```python
# If you only need count, current is fine
# If you need objects, use select_related
assets_rented = SerializedAsset.objects.filter(
    company=user_company, 
    status='Rented'
).select_related('company')
```

## Tools for Identifying Problems

### 1. Django Debug Toolbar (Development)

Install:
```bash
pip install django-debug-toolbar
```

Add to settings.py:
```python
if DEBUG:
    INSTALLED_APPS += ['debug_toolbar']
    MIDDLEWARE += ['debug_toolbar.middleware.DebugToolbarMiddleware']
    INTERNAL_IPS = ['127.0.0.1']
```

### 2. Django Extensions (Shell Plus)

```bash
pip install django-extensions
python manage.py shell_plus --print-sql
```

### 3. Logging Queries

Add to settings.py:
```python
LOGGING['loggers']['django.db.backends'] = {
    'handlers': ['console'],
    'level': 'DEBUG',
    'propagate': False,
}
```

## Best Practices

1. **Always use select_related for ForeignKey access**
2. **Always use prefetch_related for reverse ForeignKey or ManyToMany**
3. **Use only() when you don't need all fields**
4. **Use count() instead of len() for querysets**
5. **Use exists() instead of count() > 0**
6. **Use values() or values_list() when you only need specific fields**
7. **Index frequently queried fields in database**

## Database Indexes

Add indexes to models for frequently queried fields:

```python
class Customer(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE, db_index=True)
    name = models.CharField(max_length=255, db_index=True)
    email = models.EmailField(db_index=True)
    
    class Meta:
        indexes = [
            models.Index(fields=['company', 'name']),
            models.Index(fields=['company', 'is_on_watch_list']),
        ]
```

## Performance Testing

### Check Query Count:
```python
from django.test.utils import override_settings
from django.db import connection

with override_settings(DEBUG=True):
    # Your view code
    print(f"Queries: {len(connection.queries)}")
```

## Priority Fixes

1. **High Priority:**
   - `customer_detail_view` - Multiple related queries
   - `home_dashboard_view` - Dashboard queries
   - List views with filtering

2. **Medium Priority:**
   - Views with nested relationships
   - Views that iterate over querysets

3. **Low Priority:**
   - Single object views
   - Views with simple queries

## Next Steps

1. Install django-debug-toolbar
2. Identify slow queries
3. Apply optimizations systematically
4. Test performance improvements
5. Add database indexes where needed

