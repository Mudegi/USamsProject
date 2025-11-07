from django import template

register = template.Library()

@register.filter
def get_cart_quantity(cart_items, item_id):
    """Get quantity for an item from cart_items dict"""
    if not cart_items:
        return 0
    return cart_items.get(item_id, 0)

