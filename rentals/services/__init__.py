"""
Services package for rentals app
Contains availability_service and other business logic modules

This package also re-exports functions from the parent services.py file
to maintain backward compatibility.
"""
import sys
import os
from pathlib import Path

# Import functions from the parent services.py file
# We need to do this because we have both rentals/services.py (file) and rentals/services/ (directory)
parent_dir = Path(__file__).parent.parent
services_file = parent_dir / 'services.py'

if services_file.exists():
    import importlib.util
    
    spec = importlib.util.spec_from_file_location("rentals.services", str(services_file))
    services_module = importlib.util.module_from_spec(spec)
    
    # Set proper package context for relative imports
    services_module.__package__ = 'rentals'
    services_module.__name__ = 'rentals.services'
    
    # Add parent directory to sys.path temporarily for imports
    import sys
    parent_path = str(parent_dir)
    if parent_path not in sys.path:
        sys.path.insert(0, parent_path)
    
    try:
        spec.loader.exec_module(services_module)
    finally:
        # Clean up sys.path if we added it
        if parent_path in sys.path:
            sys.path.remove(parent_path)
    
    # Re-export all functions from services.py
    process_rental_return = services_module.process_rental_return
    calculate_labor_cost = services_module.calculate_labor_cost
    calculate_internal_labor_cost = services_module.calculate_internal_labor_cost
    dispatch_asset = services_module.dispatch_asset
    return_asset = services_module.return_asset
    calculate_and_save_rental_fee = services_module.calculate_and_save_rental_fee
    convert_booking_to_rental_order = services_module.convert_booking_to_rental_order
    record_rental_order_income = services_module.record_rental_order_income
    calculate_rental_order_base_amount = services_module.calculate_rental_order_base_amount
    record_booking_deposit_income = services_module.record_booking_deposit_income
    record_asset_dispatch_income = services_module.record_asset_dispatch_income
    record_asset_dispatch_fee_income = services_module.record_asset_dispatch_fee_income
    record_invoice_payment_income = services_module.record_invoice_payment_income
    record_manual_income = services_module.record_manual_income
    log_function_activity = services_module.log_function_activity
    dispatch_function_items = services_module.dispatch_function_items
    record_function_revenue = services_module.record_function_revenue
    check_upcoming_function_availability = services_module.check_upcoming_function_availability
    create_payroll_expense = services_module.create_payroll_expense
    
    __all__ = [
        'process_rental_return',
        'calculate_labor_cost',
        'calculate_internal_labor_cost',
        'dispatch_asset',
        'return_asset',
        'calculate_and_save_rental_fee',
        'convert_booking_to_rental_order',
        'record_rental_order_income',
        'calculate_rental_order_base_amount',
        'record_booking_deposit_income',
        'record_asset_dispatch_income',
        'record_asset_dispatch_fee_income',
        'record_invoice_payment_income',
        'record_manual_income',
        'log_function_activity',
        'dispatch_function_items',
        'record_function_revenue',
        'check_upcoming_function_availability',
        'create_payroll_expense',
    ]

