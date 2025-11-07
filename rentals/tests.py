"""
Test suite for the rentals app.

Run tests with: python manage.py test rentals
Run specific test: python manage.py test rentals.tests.TestCustomerModel
Run with coverage: coverage run --source='.' manage.py test rentals
"""
from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from decimal import Decimal
from .models import (
    Company, UserProfile, Customer, Item, SerializedAsset,
    RentalOrder, RentalLineItem, SubscriptionPlan, Subscription
)


class CompanyModelTest(TestCase):
    """Test Company model functionality"""
    
    def setUp(self):
        """Set up test data"""
        self.company = Company.objects.create(
            name='Test Company',
            address='123 Test St',
            email='test@company.com',
            phone='555-1234'
        )
    
    def test_company_creation(self):
        """Test that a company can be created"""
        self.assertEqual(self.company.name, 'Test Company')
        self.assertTrue(self.company.is_active)
    
    def test_company_str(self):
        """Test company string representation"""
        self.assertEqual(str(self.company), 'Test Company')


class CustomerModelTest(TestCase):
    """Test Customer model functionality"""
    
    def setUp(self):
        """Set up test data"""
        self.company = Company.objects.create(name='Test Company')
        self.customer = Customer.objects.create(
            company=self.company,
            name='John Doe',
            email='john@example.com',
            phone='555-1234'
        )
    
    def test_customer_creation(self):
        """Test that a customer can be created"""
        self.assertEqual(self.customer.name, 'John Doe')
        self.assertEqual(self.customer.company, self.company)
        self.assertFalse(self.customer.is_on_watch_list)
    
    def test_customer_str(self):
        """Test customer string representation"""
        self.assertEqual(str(self.customer), 'John Doe')


class ItemModelTest(TestCase):
    """Test Item model functionality"""
    
    def setUp(self):
        """Set up test data"""
        self.company = Company.objects.create(name='Test Company')
        self.item = Item.objects.create(
            company=self.company,
            name='Test Item',
            category='Tools',
            current_stock=10,
            daily_rental_rate=Decimal('25.00'),
            unit_cost=Decimal('100.00')
        )
    
    def test_item_creation(self):
        """Test that an item can be created"""
        self.assertEqual(self.item.name, 'Test Item')
        self.assertEqual(self.item.current_stock, 10)
        self.assertEqual(self.item.daily_rental_rate, Decimal('25.00'))
    
    def test_item_stock_decrease(self):
        """Test that stock can be decreased"""
        initial_stock = self.item.current_stock
        self.item.current_stock -= 2
        self.item.save()
        self.assertEqual(self.item.current_stock, initial_stock - 2)


class SerializedAssetModelTest(TestCase):
    """Test SerializedAsset model functionality"""
    
    def setUp(self):
        """Set up test data"""
        self.company = Company.objects.create(name='Test Company')
        self.asset = SerializedAsset.objects.create(
            company=self.company,
            name='Power Drill',
            asset_type='Power Tool',
            serial_number='DR001',
            cost_price=Decimal('150.00'),
            daily_rental_rate=Decimal('30.00'),
            replacement_cost=Decimal('150.00'),
            status='Available'
        )
    
    def test_asset_creation(self):
        """Test that an asset can be created"""
        self.assertEqual(self.asset.name, 'Power Drill')
        self.assertEqual(self.asset.status, 'Available')
        self.assertEqual(self.asset.serial_number, 'DR001')
    
    def test_asset_status_change(self):
        """Test that asset status can be changed"""
        self.asset.status = 'Rented'
        self.asset.save()
        self.assertEqual(self.asset.status, 'Rented')


class RentalOrderModelTest(TestCase):
    """Test RentalOrder model functionality"""
    
    def setUp(self):
        """Set up test data"""
        self.company = Company.objects.create(name='Test Company')
        self.customer = Customer.objects.create(
            company=self.company,
            name='John Doe',
            email='john@example.com'
        )
        self.order = RentalOrder.objects.create(
            company=self.company,
            customer=self.customer,
            expected_return_date=timezone.now().date() + timezone.timedelta(days=7)
        )
    
    def test_order_creation(self):
        """Test that an order can be created"""
        self.assertEqual(self.order.customer, self.customer)
        self.assertFalse(self.order.is_finalized)
        self.assertFalse(self.order.is_fully_reconciled)
    
    def test_order_finalization(self):
        """Test that an order can be finalized"""
        self.order.is_finalized = True
        self.order.save()
        self.assertTrue(self.order.is_finalized)
    
    def test_get_total_outstanding(self):
        """Test total outstanding calculation"""
        self.order.total_late_fee_calculated = Decimal('50.00')
        self.order.total_replacement_fee_calculated = Decimal('100.00')
        self.order.total_amount_paid = Decimal('75.00')
        self.order.save()
        
        outstanding = self.order.get_total_outstanding()
        self.assertEqual(outstanding, Decimal('75.00'))  # 150 - 75 = 75


class AuthenticationTest(TestCase):
    """Test authentication and authorization"""
    
    def setUp(self):
        """Set up test data"""
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass123',
            email='test@example.com'
        )
        self.company = Company.objects.create(name='Test Company')
        self.profile = UserProfile.objects.create(
            user=self.user,
            company=self.company
        )
    
    def test_login_required_redirect(self):
        """Test that protected views redirect to login"""
        response = self.client.get(reverse('home-dashboard'))
        # Should redirect to login page
        self.assertEqual(response.status_code, 302)
    
    def test_authenticated_access(self):
        """Test that authenticated users can access protected views"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(reverse('home-dashboard'))
        # Should be able to access (200 or redirect to company creation)
        self.assertIn(response.status_code, [200, 302])


class ViewIntegrationTest(TestCase):
    """Integration tests for views"""
    
    def setUp(self):
        """Set up test data"""
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass123'
        )
        self.company = Company.objects.create(name='Test Company')
        self.profile = UserProfile.objects.create(
            user=self.user,
            company=self.company
        )
        self.client.login(username='testuser', password='testpass123')
    
    def test_customer_list_view(self):
        """Test customer list view"""
        response = self.client.get(reverse('customer-list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Customer')
    
    def test_item_list_view(self):
        """Test item list view"""
        response = self.client.get(reverse('item-list'))
        self.assertEqual(response.status_code, 200)


# Add more test classes as needed:
# - TestFormValidation
# - TestBusinessLogic
# - TestPermissions
# - TestAPIEndpoints (if using DRF)
