from django import template
from django.contrib.auth.models import User

register = template.Library()

@register.filter
def is_company_admin_or_superuser(user):
    """Template filter to check if user is company admin or superuser."""
    if not user or not user.is_authenticated:
        return False
    
    if user.is_superuser:
        return True
    
    # Check if user is in Company Admin group
    if user.groups.filter(name='Company Admin').exists():
        return True
    
    # Check if user is the first/owner of their company (by creation date)
    try:
        if hasattr(user, 'profile') and user.profile.company:
            company = user.profile.company
            # Get the first user (by date_joined) for this company
            first_user = User.objects.filter(profile__company=company).order_by('date_joined').first()
            if first_user and first_user.id == user.id:
                return True
    except:
        pass
    
    return False
