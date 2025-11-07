# Logging Guide

## Overview

Logging is now configured for your Django application. This helps you track errors, debug issues, and monitor system behavior.

## Log Files

Logs are stored in the `logs/` directory:

- **`django.log`** - General application logs (INFO level and above)
- **`django_errors.log`** - Error logs only (ERROR level)
- **Console** - Logs also appear in the console/terminal

## Log Levels

- **DEBUG** - Detailed information for debugging
- **INFO** - General information about system operation
- **WARNING** - Warning messages for potential issues
- **ERROR** - Error messages for problems that need attention
- **CRITICAL** - Critical errors that may cause system failure

## Using Logging in Your Code

### Basic Usage:

```python
import logging

logger = logging.getLogger('rentals')

# Log an info message
logger.info('User logged in successfully')

# Log a warning
logger.warning('Low stock alert for item')

# Log an error with exception details
try:
    # some code
    pass
except Exception as e:
    logger.error(
        f'Failed to process order: {str(e)}',
        extra={'order_id': order.id, 'user_id': user.id},
        exc_info=True  # Include full traceback
    )
```

### Example from Your Code:

The contact form now logs errors properly:
```python
except Exception as e:
    logger = logging.getLogger('rentals')
    logger.error(
        f'Contact form submission failed: {str(e)}',
        extra={
            'user_email': email,
            'user_name': name,
            'request_path': request.path,
        },
        exc_info=True
    )
```

## Log Rotation

- Log files automatically rotate when they reach 5 MB
- `django.log` keeps 5 backup files
- `django_errors.log` keeps 10 backup files (errors are more important to keep)

## Viewing Logs

### In Development:
- Check the console output
- Check `logs/django.log` for general logs
- Check `logs/django_errors.log` for errors

### In Production:
- Monitor log files on your server
- Set up log aggregation (e.g., ELK stack, CloudWatch, etc.)
- Use monitoring tools to alert on errors

## Configuration

Logging is configured in `usams/settings.py` under the `LOGGING` dictionary.

### Current Configuration:
- **Console handler**: Logs to terminal (INFO level)
- **File handler**: Logs to `logs/django.log` (INFO level)
- **Error file handler**: Logs to `logs/django_errors.log` (ERROR level)
- **Email handler**: Sends errors to admins (if configured)

## Best Practices

1. **Log errors with context**: Include relevant IDs, user info, etc.
2. **Use appropriate log levels**: Don't log everything as ERROR
3. **Include stack traces**: Use `exc_info=True` for exceptions
4. **Don't log sensitive data**: Never log passwords, credit cards, etc.
5. **Use structured logging**: Use the `extra` parameter for additional context

## Example Log Output

```
ERROR 2025-11-04 18:30:45 rentals/views/public_views.py:71 contact_view Contact form submission failed: Connection refused
Traceback (most recent recent call last):
  File "rentals/views/public_views.py", line 45, in contact_view
    send_mail(...)
  ...
ConnectionRefusedError: Connection refused
Extra: {'user_email': 'user@example.com', 'user_name': 'John Doe', 'request_path': '/contact/'}
```

## Next Steps

1. Add logging to more views (especially error handlers)
2. Add logging to service functions
3. Set up log monitoring in production
4. Configure email alerts for critical errors

