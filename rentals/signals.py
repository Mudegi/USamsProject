"""
Signal handlers for automatic audit logging
"""
from django.db.models.signals import post_save, pre_delete, post_delete
from django.dispatch import receiver
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from django.contrib.auth.models import User
from .models import AuditLog, Company
import json


def get_client_ip(request):
    """Get client IP address from request"""
    if not request:
        return None
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0]
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip


def get_current_user():
    """Get current user from thread-local storage"""
    try:
        from .middleware import get_thread_locals
        _thread_locals = get_thread_locals()
        return getattr(_thread_locals, 'user', None)
    except:
        return None


def get_current_request():
    """Get current request from thread-local storage"""
    try:
        from .middleware import get_thread_locals
        _thread_locals = get_thread_locals()
        return getattr(_thread_locals, 'request', None)
    except:
        return None


def log_audit_action(instance, action, changes=None, additional_info=''):
    """
    Create an audit log entry
    
    Args:
        instance: The model instance being logged
        action: 'create', 'update', or 'delete'
        changes: Dict of field changes {'field': {'old': value, 'new': value}}
        additional_info: Additional context string
    """
    # Skip logging for AuditLog itself to avoid recursion
    if isinstance(instance, AuditLog):
        return
    
    # Get current user and request
    user = get_current_user()
    request = get_current_request()
    
    # Get model information
    content_type = ContentType.objects.get_for_model(instance.__class__)
    model_name = instance.__class__.__name__
    
    # Get company if instance has one
    company = None
    if hasattr(instance, 'company'):
        company = instance.company
    elif hasattr(instance, 'get_company'):
        company = instance.get_company()
    
    # Get object representation
    try:
        object_repr = str(instance)
    except:
        object_repr = f"{model_name} #{instance.pk if hasattr(instance, 'pk') else '?'}"
    
    # Get IP and user agent
    ip_address = None
    user_agent = ''
    if request:
        ip_address = get_client_ip(request)
        user_agent = request.META.get('HTTP_USER_AGENT', '')[:255]
    
    # Create audit log entry
    audit_log = AuditLog.objects.create(
        user=user,
        username=user.username if user else 'System',
        action=action,
        content_type=content_type,
        object_id=instance.pk if hasattr(instance, 'pk') and instance.pk else None,
        model_name=model_name,
        object_repr=object_repr,
        company=company,
        changes=changes or {},
        additional_info=additional_info,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    
    return audit_log


# Store original values for update tracking
_original_values = {}


@receiver(post_save)
def check_low_stock(sender, instance, created, **kwargs):
    """Check for low stock and send notifications"""
    if sender.__name__ == 'Item':
        # Check if stock is low
        if instance.current_stock <= instance.low_stock_threshold:
            try:
                from .notification_service import notify_low_stock
                # Only notify if stock just dropped below threshold (not on every save)
                if hasattr(instance, '_previous_stock'):
                    previous_stock = instance._previous_stock
                    if previous_stock > instance.low_stock_threshold:
                        # Stock just dropped below threshold
                        notify_low_stock(instance, instance.company)
            except Exception as e:
                import logging
                logger = logging.getLogger('rentals')
                logger.error(f"Failed to send low stock notification: {str(e)}", exc_info=True)


@receiver(post_save)
def log_model_save(sender, instance, created, **kwargs):
    """Log create and update actions"""
    # Skip if it's not a model we want to track
    # You can customize this list based on your needs
    tracked_models = [
        'Item', 'SerializedAsset', 'Customer', 'RentalOrder', 'Booking',
        'Expense', 'Income', 'PayrollPayment', 'Employee', 'Function',
        'DispatchLog', 'PurchaseOrder', 'Supplier', 'Site', 'Consumable'
    ]
    
    if sender.__name__ not in tracked_models:
        return
    
    # Store previous stock for Item model
    if sender.__name__ == 'Item' and instance.pk:
        try:
            original = sender.objects.get(pk=instance.pk)
            instance._previous_stock = original.current_stock
        except sender.DoesNotExist:
            instance._previous_stock = None
    
    if created:
        # Log creation
        log_audit_action(
            instance,
            'create',
            changes={},
            additional_info=f"New {sender.__name__} created"
        )
    else:
        # Log update - compare with stored original values
        instance_id = f"{sender.__name__}_{instance.pk}"
        if instance_id in _original_values:
            original = _original_values[instance_id]
            changes = {}
            
            # Compare fields
            for field in instance._meta.fields:
                field_name = field.name
                if field_name in ['id', 'created_at', 'updated_at', 'modified_at']:
                    continue
                
                try:
                    old_value = original.get(field_name)
                    new_value = getattr(instance, field_name)
                    
                    # Handle special cases
                    if hasattr(new_value, 'pk'):
                        new_value = str(new_value)
                    elif hasattr(new_value, 'strftime'):
                        new_value = new_value.strftime('%Y-%m-%d %H:%M:%S')
                    
                    if old_value != new_value:
                        changes[field_name] = {
                            'old': str(old_value) if old_value is not None else None,
                            'new': str(new_value) if new_value is not None else None
                        }
                except:
                    pass
            
            if changes:
                log_audit_action(
                    instance,
                    'update',
                    changes=changes,
                    additional_info=f"{sender.__name__} updated"
                )
            
            # Clean up stored original values
            del _original_values[instance_id]


def store_original_values(instance):
    """Store original field values before update"""
    instance_id = f"{instance.__class__.__name__}_{instance.pk}"
    original = {}
    
    for field in instance._meta.fields:
        field_name = field.name
        try:
            value = getattr(instance, field_name)
            if hasattr(value, 'pk'):
                value = str(value)
            elif hasattr(value, 'strftime'):
                value = value.strftime('%Y-%m-%d %H:%M:%S')
            original[field_name] = value
        except:
            pass
    
    _original_values[instance_id] = original


@receiver(post_save)
def store_pre_save_values(sender, instance, **kwargs):
    """Store original values before save (for updates)"""
    if instance.pk:  # Only for existing instances (updates)
        try:
            # Get the original instance from database
            original_instance = sender.objects.get(pk=instance.pk)
            store_original_values(original_instance)
        except sender.DoesNotExist:
            pass


@receiver(pre_delete)
def log_model_pre_delete(sender, instance, **kwargs):
    """Log delete action - capture data before deletion"""
    tracked_models = [
        'Item', 'SerializedAsset', 'Customer', 'RentalOrder', 'Booking',
        'Expense', 'Income', 'PayrollPayment', 'Employee', 'Function',
        'DispatchLog', 'PurchaseOrder', 'Supplier', 'Site', 'Consumable'
    ]
    
    if sender.__name__ not in tracked_models:
        return
    
    # Store instance data for logging
    instance._audit_delete_data = {
        'object_repr': str(instance),
        'model_name': sender.__name__,
    }


@receiver(post_delete)
def log_model_delete(sender, instance, **kwargs):
    """Log delete action"""
    tracked_models = [
        'Item', 'SerializedAsset', 'Customer', 'RentalOrder', 'Booking',
        'Expense', 'Income', 'PayrollPayment', 'Employee', 'Function',
        'DispatchLog', 'PurchaseOrder', 'Supplier', 'Site', 'Consumable'
    ]
    
    if sender.__name__ not in tracked_models:
        return
    
    # Get stored data
    delete_data = getattr(instance, '_audit_delete_data', {})
    
    # Get company if available
    company = None
    if hasattr(instance, 'company'):
        company = instance.company
    
    # Get current user and request
    user = get_current_user()
    request = get_current_request()
    
    # Get IP and user agent
    ip_address = None
    user_agent = ''
    if request:
        ip_address = get_client_ip(request)
        user_agent = request.META.get('HTTP_USER_AGENT', '')[:255]
    
    # Create audit log entry
    content_type = ContentType.objects.get_for_model(sender)
    
    AuditLog.objects.create(
        user=user,
        username=user.username if user else 'System',
        action='delete',
        content_type=content_type,
        object_id=instance.pk if hasattr(instance, 'pk') else None,
        model_name=delete_data.get('model_name', sender.__name__),
        object_repr=delete_data.get('object_repr', f"{sender.__name__} (deleted)"),
        company=company,
        changes={},
        additional_info=f"{sender.__name__} deleted",
        ip_address=ip_address,
        user_agent=user_agent,
    )
