"""
Template filters for currency formatting
"""
from django import template

register = template.Library()

# Currency symbol mapping
CURRENCY_SYMBOLS = {
    'USD': '$',
    'EUR': '€',
    'GBP': '£',
    'JPY': '¥',
    'AUD': 'A$',
    'CAD': 'C$',
    'CHF': 'CHF',
    'CNY': '¥',
    'INR': '₹',
    'KES': 'KSh',
    'NGN': '₦',
    'ZAR': 'R',
    'UGX': 'USh',
    'TZS': 'TSh',
    'RWF': 'RF',
}

@register.filter
def currency_symbol(currency_code):
    """Get currency symbol for a currency code"""
    return CURRENCY_SYMBOLS.get(currency_code, '$')

@register.filter
def format_currency(amount, currency_code='USD'):
    """Format amount with currency symbol"""
    symbol = CURRENCY_SYMBOLS.get(currency_code, '$')
    if amount is None:
        amount = 0
    return f"{symbol}{float(amount):,.2f}"

@register.simple_tag
def get_currency_symbol(obj):
    """Get currency symbol for a company or record (Booking, RentalOrder, Invoice, Income)"""
    if obj:
        # Check if it's a Company model
        if hasattr(obj, 'currency'):
            currency_code = obj.currency
        # Check if it's a record with currency field (Booking, RentalOrder, etc.)
        elif hasattr(obj, 'company') and hasattr(obj.company, 'currency'):
            # Use record's currency if available, otherwise fall back to company currency
            currency_code = getattr(obj, 'currency', None) or obj.company.currency
        else:
            return '$'
        return CURRENCY_SYMBOLS.get(currency_code, '$')
    return '$'

