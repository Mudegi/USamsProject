# Session Timeout Guide

## Overview

The system now automatically logs out users after **10 minutes of inactivity** for security reasons.

## How It Works

### Server-Side (Django)
- **Session timeout**: 10 minutes (600 seconds)
- **Activity resets timer**: Any page request or activity resets the countdown
- **Session expires on browser close**: Enabled for additional security

### Client-Side (JavaScript)
- **Monitors user activity**: Tracks mouse, keyboard, and touch events
- **Warning before logout**: Shows warning 1 minute before session expires
- **Auto-logout**: Automatically redirects to login page after timeout
- **Stay logged in**: Users can click button to extend session

## User Experience

### Normal Flow:
1. User logs in → Session starts
2. User is active → Session timer resets with each activity
3. User becomes inactive → Timer counts down
4. **1 minute before timeout** → Warning popup appears
5. User clicks "Stay Logged In" → Session extended
6. **OR** user ignores warning → Automatically logged out after 10 minutes

### What Resets the Timer:
- Clicking anywhere on the page
- Moving the mouse
- Typing on the keyboard
- Scrolling the page
- Any page navigation
- Any AJAX request

### What Doesn't Reset the Timer:
- Browser tab is hidden (paused)
- Computer is locked/sleeping
- No user interaction

## Configuration

### Change Timeout Duration

Edit `usams/settings.py` or set environment variable:

```python
SESSION_COOKIE_AGE = int(os.getenv('SESSION_COOKIE_AGE', '600'))  # 10 minutes
```

Or in `.env` file:
```env
SESSION_COOKIE_AGE=900  # 15 minutes (900 seconds)
```

### Disable Session Timeout (Not Recommended)

Comment out the session settings in `settings.py`, but this is **not recommended** for security.

### Change Warning Time

Edit `rentals/static/js/session_timeout.js`:

```javascript
const WARNING_TIME = 120000; // 2 minutes before timeout (120 seconds * 1000)
```

## Security Features

✅ **Automatic logout** - Prevents unauthorized access to abandoned sessions
✅ **Activity-based reset** - Active users stay logged in
✅ **Warning system** - Users are notified before logout
✅ **Secure cookies** - Session cookies are HTTP-only and SameSite protected
✅ **Browser close** - Session expires when browser closes

## Customization

### Customize Warning Message

Edit `rentals/static/js/session_timeout.js` - `showWarning()` function.

### Customize Timeout Message

Edit `rentals/templates/registration/logged_out.html` - Already includes timeout message.

### Disable for Specific Users

Modify `rentals/templates/rentals/base.html`:

```html
{% if user.is_authenticated and not user.is_staff %}
<script src="{% static 'js/session_timeout.js' %}"></script>
{% endif %}
```

## Testing

### Test Session Timeout:

1. **Set shorter timeout for testing:**
   ```python
   SESSION_COOKIE_AGE = 120  # 2 minutes for testing
   ```

2. **Login and wait:**
   - Don't interact with page for 2 minutes
   - Warning should appear after 1 minute
   - Auto-logout after 2 minutes

3. **Test activity reset:**
   - Wait 1 minute 50 seconds
   - Click anywhere
   - Timer should reset

### Test Warning Popup:

1. Set `WARNING_TIME = 60000` (1 minute)
2. Set `SESSION_TIMEOUT = 120000` (2 minutes)
3. Login and wait 1 minute
4. Warning should appear

## Troubleshooting

### Issue: Session not expiring
- **Check**: `SESSION_SAVE_EVERY_REQUEST = True` in settings
- **Check**: JavaScript file is loaded (check browser console)
- **Check**: User is authenticated (script only runs for logged-in users)

### Issue: Warning not appearing
- **Check**: JavaScript console for errors
- **Check**: `session_timeout.js` is loaded correctly
- **Check**: Browser allows JavaScript

### Issue: Timer resets too often
- **Normal**: This is expected behavior - any activity resets timer
- **If unwanted**: Adjust activity event listeners in JavaScript

### Issue: Session expires too quickly
- **Check**: `SESSION_COOKIE_AGE` setting
- **Check**: Time is in seconds (600 = 10 minutes)
- **Check**: User activity is being detected

## Best Practices

1. **Keep 10 minutes** - Good balance between security and usability
2. **Show warning** - Always warn users before logout
3. **Allow extension** - Let users stay logged in if active
4. **Clear messaging** - Explain why session expired
5. **Secure cookies** - Use HTTPS in production

## Production Recommendations

1. **Enable secure cookies:**
   ```env
   SESSION_COOKIE_SECURE=True
   ```

2. **Use HTTPS** - Required for secure cookies

3. **Monitor timeouts** - Log session timeouts for security analysis

4. **User education** - Inform users about the timeout feature

## Summary

✅ **Automatic logout** after 10 minutes of inactivity
✅ **Warning system** - Users notified 1 minute before
✅ **Activity detection** - Any interaction resets timer
✅ **Secure implementation** - HTTP-only cookies, SameSite protection
✅ **User-friendly** - Clear messages and option to extend session

The system is now more secure with automatic session timeout!

