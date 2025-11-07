# Rate Limiting Guide

## Overview

Rate limiting helps protect your application from:
- Brute force attacks
- DDoS attacks
- API abuse
- Resource exhaustion

## Current Status

✅ **Rate limiting middleware created** - Ready to use
⚠️ **Currently disabled** - Commented out in settings (safe default)

## How to Enable

### Step 1: Uncomment Middleware

In `usams/settings.py`, uncomment the rate limiting middleware:

```python
MIDDLEWARE = [
    # ... other middleware ...
    'usams.middleware.RateLimitMiddleware',  # Uncomment this line
]
```

### Step 2: Configure Settings

Add to your `.env` file:

```env
# Rate Limiting
RATE_LIMIT_ENABLED=True
RATE_LIMIT_REQUESTS=100  # requests per window
RATE_LIMIT_WINDOW=60     # seconds (1 minute)
```

### Step 3: Configure Cache (Production)

For production, use Redis or Memcached instead of local memory cache:

```python
# In settings.py, replace CACHES with:
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': os.getenv('REDIS_URL', 'redis://127.0.0.1:6379/1'),
    }
}
```

## Configuration Options

### Basic Settings

- **RATE_LIMIT_ENABLED**: Enable/disable rate limiting (True/False)
- **RATE_LIMIT_REQUESTS**: Number of requests allowed per window
- **RATE_LIMIT_WINDOW**: Time window in seconds

### Excluded Paths

By default, these paths are excluded from rate limiting:
- `/static/` - Static files
- `/media/` - Media files
- `/admin/` - Admin interface

To add more excluded paths, edit `RATE_LIMIT_EXCLUDED_PATHS` in settings.py.

### Excluded Users

Staff/admin users are automatically excluded from rate limiting.

## How It Works

1. **IP-based tracking**: Each IP address is tracked separately
2. **Sliding window**: Uses a time window (default: 60 seconds)
3. **Cache-based**: Uses Django cache to track requests
4. **Automatic reset**: Counter resets after the time window

## Example Scenarios

### Scenario 1: Normal User
- User makes 50 requests in 1 minute → ✅ Allowed
- User makes 101 requests in 1 minute → ❌ Blocked (429 Too Many Requests)

### Scenario 2: Admin User
- Admin makes 1000 requests → ✅ Always allowed (staff users exempt)

### Scenario 3: Static Files
- 1000 requests to `/static/css/style.css` → ✅ Always allowed (excluded path)

## Customization

### Custom Rate Limits per Path

To add custom rate limits for specific paths, modify the middleware:

```python
def _check_rate_limit(self, request):
    # Custom limits for specific paths
    if request.path.startswith('/api/'):
        limit = 200  # Higher limit for API
    else:
        limit = self.rate_limit_requests
    
    # ... rest of logic
```

### Different Limits for Different Users

Modify middleware to check user groups:

```python
if hasattr(request, 'user') and request.user.groups.filter(name='Premium').exists():
    limit = 500  # Higher limit for premium users
```

## Testing

### Test Rate Limiting

1. Enable rate limiting
2. Make rapid requests to a non-excluded path
3. After exceeding limit, you should see "429 Too Many Requests"

### Disable for Testing

Set `RATE_LIMIT_ENABLED=False` in `.env` or comment out middleware.

## Production Recommendations

1. **Use Redis** for cache backend (not local memory)
2. **Set appropriate limits** based on your traffic
3. **Monitor rate limit hits** in logs
4. **Consider using CDN** for static files (reduces load)
5. **Use load balancer** rate limiting for additional protection

## Troubleshooting

### Issue: Too many false positives
- **Solution**: Increase `RATE_LIMIT_REQUESTS` or `RATE_LIMIT_WINDOW`
- **Solution**: Add more paths to `RATE_LIMIT_EXCLUDED_PATHS`

### Issue: Rate limiting not working
- **Check**: Middleware is uncommented in settings
- **Check**: `RATE_LIMIT_ENABLED=True` in `.env`
- **Check**: Cache is configured correctly

### Issue: Performance impact
- **Solution**: Use Redis instead of local memory cache
- **Solution**: Exclude more paths if not needed

## Best Practices

1. **Start with higher limits** and adjust based on traffic
2. **Monitor logs** to see rate limit hits
3. **Use Redis** in production for better performance
4. **Exclude static/media** files (already done)
5. **Consider user-based limits** for authenticated users
6. **Log rate limit violations** for security monitoring

## Alternative Solutions

If you need more advanced rate limiting:

1. **django-ratelimit** - More features, decorator-based
2. **nginx rate limiting** - At web server level
3. **CloudFlare** - DDoS protection at CDN level
4. **AWS WAF** - Web application firewall

## Summary

✅ Rate limiting middleware is **ready to use**
⚠️ Currently **disabled** by default (safe for development)
🚀 **Easy to enable** - Just uncomment and configure

For production, definitely enable rate limiting to protect against abuse!

