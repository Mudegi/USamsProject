# Testing Guide

## Running Tests

### Run all tests:
```bash
python manage.py test
```

### Run tests for a specific app:
```bash
python manage.py test rentals
```

### Run a specific test class:
```bash
python manage.py test rentals.tests.CustomerModelTest
```

### Run a specific test method:
```bash
python manage.py test rentals.tests.CustomerModelTest.test_customer_creation
```

### Run with verbose output:
```bash
python manage.py test --verbosity=2
```

## Test Coverage

### Install coverage:
```bash
pip install coverage
```

### Run tests with coverage:
```bash
coverage run --source='.' manage.py test rentals
coverage report
coverage html  # Generates HTML report in htmlcov/
```

### View coverage report:
Open `htmlcov/index.html` in your browser

## Writing Tests

### Test Structure:
```python
from django.test import TestCase
from .models import YourModel

class YourModelTest(TestCase):
    def setUp(self):
        # Set up test data
        pass
    
    def test_something(self):
        # Test something
        self.assertEqual(1, 1)
```

### Common Test Assertions:
- `self.assertEqual(a, b)` - Check equality
- `self.assertNotEqual(a, b)` - Check inequality
- `self.assertTrue(x)` - Check if True
- `self.assertFalse(x)` - Check if False
- `self.assertIsNone(x)` - Check if None
- `self.assertIn(item, list)` - Check if item in list
- `self.assertRaises(Exception, function)` - Check if exception is raised

### Testing Views:
```python
from django.test import Client
from django.urls import reverse

class ViewTest(TestCase):
    def setUp(self):
        self.client = Client()
        # Create test user, login, etc.
    
    def test_view(self):
        response = self.client.get(reverse('view-name'))
        self.assertEqual(response.status_code, 200)
```

## Current Test Coverage

- ✅ Company model tests
- ✅ Customer model tests
- ✅ Item model tests
- ✅ SerializedAsset model tests
- ✅ RentalOrder model tests
- ✅ Authentication tests
- ✅ Basic view integration tests

## Next Steps

Add tests for:
- Form validation
- Business logic in services
- Permission checks
- API endpoints (if using DRF)
- Complex workflows
- Edge cases and error handling

