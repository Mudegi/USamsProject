# Loading States & Feedback System Guide

## Overview

A comprehensive loading states and feedback system has been implemented to improve user experience with:
- **Toast Notifications** - Modern, non-intrusive notifications
- **Loading Spinners** - Visual feedback during operations
- **Progress Bars** - For long-running operations
- **Button Loading States** - Automatic button feedback
- **Form Loading States** - Visual feedback during form submissions

## Features

### 1. Toast Notifications

**Automatic Integration:**
- Django messages are automatically converted to toasts
- No template changes needed - works out of the box

**Manual Usage:**
```javascript
// Success notification
toast.success('Item saved successfully!');

// Error notification
toast.error('An error occurred. Please try again.');

// Warning notification
toast.warning('Stock is running low.');

// Info notification
toast.info('Processing your request...');

// Custom duration
toast.success('Message', 3000); // 3 seconds
```

**Features:**
- Auto-dismisses after 5 seconds (configurable)
- Click to dismiss
- Stacks multiple notifications
- Mobile responsive
- Accessible (ARIA labels)

### 2. Loading Spinners

**Inline Spinner:**
```html
<div class="loading-spinner"></div>
<div class="loading-spinner loading-spinner-lg"></div>
<div class="loading-spinner loading-spinner-sm"></div>
```

**Loading Overlay:**
```javascript
// Show loading overlay
loadingManager.showOverlay('operation-id', 'Loading items...');

// Hide loading overlay
loadingManager.hideOverlay('operation-id');
```

### 3. Button Loading States

**Automatic:**
- All form submit buttons automatically show loading state
- Spinner replaces button text during submission
- Button is disabled during loading

**Manual Control:**
```javascript
const button = document.querySelector('#myButton');

// Show loading
loadingManager.setButtonLoading(button, true);

// Hide loading
loadingManager.setButtonLoading(button, false);
```

**HTML Example:**
```html
<button type="submit" class="btn-primary">
    <span class="btn-text">Save</span>
</button>
```

### 4. Form Loading States

**Automatic:**
- All forms automatically show loading state on submit
- Form is disabled during submission
- Visual overlay indicates processing

**Manual Control:**
```javascript
const form = document.querySelector('#myForm');

// Show loading
loadingManager.setFormLoading(form, true);

// Hide loading
loadingManager.setFormLoading(form, false);
```

**Disable Auto-Loading:**
```html
<form method="POST" data-no-loading>
    <!-- Form won't show automatic loading state -->
</form>
```

### 5. Progress Bars

**Basic Progress Bar:**
```html
<div id="progress-container"></div>
```

```javascript
// Update progress (0-100)
loadingManager.showProgress(
    document.getElementById('progress-container'),
    75,
    '75% Complete'
);
```

**Example Use Case:**
```javascript
// File upload progress
function uploadFile(file) {
    const container = document.getElementById('progress-container');
    
    const xhr = new XMLHttpRequest();
    
    xhr.upload.addEventListener('progress', function(e) {
        if (e.lengthComputable) {
            const percent = (e.loaded / e.total) * 100;
            loadingManager.showProgress(container, percent, `${Math.round(percent)}% Uploaded`);
        }
    });
    
    xhr.addEventListener('load', function() {
        loadingManager.showProgress(container, 100, 'Complete!');
        setTimeout(() => {
            container.innerHTML = '';
        }, 1000);
    });
    
    // ... rest of upload logic
}
```

### 6. Skeleton Loading

For content that's loading, use skeleton placeholders:

```html
<!-- Skeleton Text -->
<div class="skeleton skeleton-text"></div>
<div class="skeleton skeleton-text" style="width: 80%;"></div>

<!-- Skeleton Title -->
<div class="skeleton skeleton-title"></div>

<!-- Skeleton Avatar -->
<div class="skeleton skeleton-avatar"></div>

<!-- Skeleton Card -->
<div class="skeleton-card">
    <div class="skeleton skeleton-title"></div>
    <div class="skeleton skeleton-text"></div>
    <div class="skeleton skeleton-text" style="width: 60%;"></div>
</div>
```

## HTMX Integration

The system automatically integrates with HTMX:

**Automatic Loading:**
- Buttons with HTMX attributes show loading state
- Forms with HTMX show loading state
- Use `hx-overlay` attribute for full-screen loading

**Example:**
```html
<button hx-get="/api/data" hx-target="#results" hx-overlay>
    Load Data
</button>
```

## Best Practices

### 1. Use Toasts for Feedback
```javascript
// ✅ Good - Uses toast
toast.success('Item saved successfully!');

// ❌ Avoid - Alert is intrusive
alert('Item saved successfully!');
```

### 2. Show Loading for Async Operations
```javascript
// ✅ Good - Shows loading state
loadingManager.setButtonLoading(button, true);
fetch('/api/data')
    .then(response => response.json())
    .then(data => {
        loadingManager.setButtonLoading(button, false);
        toast.success('Data loaded!');
    });
```

### 3. Use Progress Bars for Long Operations
```javascript
// ✅ Good - Shows progress
function processItems(items) {
    items.forEach((item, index) => {
        processItem(item);
        const progress = ((index + 1) / items.length) * 100;
        loadingManager.showProgress(container, progress, `Processing ${index + 1}/${items.length}`);
    });
}
```

### 4. Provide Clear Messages
```javascript
// ✅ Good - Clear, actionable message
toast.error('Unable to save item. Please check your connection and try again.');

// ❌ Avoid - Vague message
toast.error('Error');
```

## Integration Examples

### Example 1: Form Submission with Loading
```html
<form method="POST" id="itemForm">
    {% csrf_token %}
    <input type="text" name="name" required>
    <button type="submit" class="btn-primary">
        <span class="btn-text">Save Item</span>
    </button>
</form>
```

No JavaScript needed! Loading state is automatic.

### Example 2: AJAX Form Submission
```html
<form method="POST" data-ajax>
    {% csrf_token %}
    <input type="text" name="name" required>
    <button type="submit">Save</button>
</form>
```

The system automatically handles:
- Button loading state
- Form loading state
- Success/error toasts
- Redirect handling

### Example 3: Custom Loading Overlay
```javascript
// Show loading
loadingManager.showOverlay('import', 'Importing items...');

// Simulate long operation
setTimeout(() => {
    // Hide loading
    loadingManager.hideOverlay('import');
    toast.success('Items imported successfully!');
}, 3000);
```

## CSS Classes Reference

### Loading Spinners
- `.loading-spinner` - Default spinner (20px)
- `.loading-spinner-lg` - Large spinner (40px)
- `.loading-spinner-sm` - Small spinner (16px)

### Loading States
- `.btn-loading` - Button loading state
- `.form-loading` - Form loading state
- `.loading-overlay` - Full-screen overlay
- `.loading-overlay.active` - Active overlay

### Progress Bars
- `.progress-bar-container` - Container
- `.progress-bar` - Progress bar
- `.progress-bar-success` - Success color
- `.progress-bar-warning` - Warning color
- `.progress-bar-error` - Error color

### Skeleton Loading
- `.skeleton` - Base skeleton
- `.skeleton-text` - Text skeleton
- `.skeleton-title` - Title skeleton
- `.skeleton-avatar` - Avatar skeleton
- `.skeleton-card` - Card skeleton

## Accessibility

All components are accessible:
- Toast notifications use ARIA live regions
- Loading states don't block keyboard navigation
- Screen reader friendly
- Keyboard accessible

## Browser Support

- Modern browsers (Chrome, Firefox, Safari, Edge)
- IE11+ (with polyfills)
- Mobile browsers (iOS Safari, Chrome Mobile)

## Troubleshooting

**Toasts not showing:**
- Check browser console for errors
- Ensure `toast.js` is loaded
- Check that CSS is loaded

**Loading states not working:**
- Ensure `loading.js` is loaded
- Check form has proper structure
- Verify button has `type="submit"`

**HTMX integration not working:**
- Ensure HTMX is loaded before `loading.js`
- Check HTMX version (1.9+)

