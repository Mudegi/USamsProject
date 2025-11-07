from django.db import models
from django.db.models import Sum
from django.utils import timezone # Make sure this is imported
from decimal import Decimal
from django.contrib.auth.models import User, Group
from django.utils.crypto import get_random_string
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.urls import reverse


print("LOADING LATEST models.py FILE!")

class SubscriptionPlan(models.Model):
    PLAN_TYPES = [
        ('free', 'Free'),
        ('basic', 'Basic'),
        ('pro', 'Pro')
    ]
    
    name = models.CharField(max_length=100)
    plan_type = models.CharField(max_length=20, choices=PLAN_TYPES, unique=True, default='free')
    stripe_price_id = models.CharField(max_length=100, blank=True, null=True)
    price_monthly = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    description = models.TextField(blank=True)
    max_users = models.PositiveIntegerField(null=True, blank=True)  # None means unlimited
    max_items = models.PositiveIntegerField(null=True, blank=True)  # None means unlimited
    features = models.JSONField(default=list)  # Store list of features
    is_active = models.BooleanField(default=True)
    
    def __str__(self):
        return f"{self.name} (${self.price_monthly}/month)"
    
    def get_stripe_price_id(self):
        """Get the Stripe price ID from settings if not set in database"""
        if self.stripe_price_id:
            return self.stripe_price_id
        from django.conf import settings
        return settings.SUBSCRIPTION_PLANS.get(self.plan_type, {}).get('stripe_price_id')
    
    def get_limits(self):
        """Get the plan limits"""
        return {
            'max_users': self.max_users,
            'max_items': self.max_items
        }
    
    def check_limit(self, limit_type, current_count):
        """Check if a specific limit has been reached"""
        limit = getattr(self, f'max_{limit_type}')
        if limit is None:  # None means unlimited
            return True
        return current_count < limit


class Subscription(models.Model):
    company = models.OneToOneField('Company', on_delete=models.CASCADE, related_name='subscription')
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    stripe_customer_id = models.CharField(max_length=100, blank=True, null=True)
    stripe_subscription_id = models.CharField(max_length=100, blank=True, null=True)
    status = models.CharField(max_length=50, default='active')  # active, past_due, canceled, etc.
    current_period_start = models.DateTimeField(null=True, blank=True)
    current_period_end = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    canceled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.company.name}'s {self.plan.name} Subscription"
    
    def is_active(self):
        return self.status == 'active' and not self.cancel_at_period_end
    
    def can_add_users(self, count=1):
        if not self.is_active():
            return False
        current_users = self.company.userprofile_set.count()
        return self.plan.check_limit('users', current_users + count)
    
    def can_add_items(self, count=1):
        if not self.is_active():
            return False
        current_items = self.company.item_set.count()
        return self.plan.check_limit('items', current_items + count)

class PaymentMethod(models.Model):
    company = models.ForeignKey('Company', on_delete=models.CASCADE, related_name='payment_methods')
    stripe_payment_method_id = models.CharField(max_length=100)
    card_brand = models.CharField(max_length=50)  # visa, mastercard, etc.
    card_last4 = models.CharField(max_length=4)
    card_exp_month = models.IntegerField()
    card_exp_year = models.IntegerField()
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.card_brand} **** {self.card_last4}"

class Invoice(models.Model):
    company = models.ForeignKey('Company', on_delete=models.CASCADE, related_name='invoices')
    stripe_invoice_id = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=50)  # paid, open, void, etc.
    invoice_pdf = models.URLField(max_length=500, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Invoice {self.stripe_invoice_id} for {self.company.name}"

class CompanySetupTask(models.Model):
    """Tasks that companies need to complete during onboarding"""
    TASK_TYPES = [
        ('required', 'Required'),
        ('recommended', 'Recommended'),
        ('optional', 'Optional')
    ]

    name = models.CharField(max_length=100)
    description = models.TextField()
    task_type = models.CharField(max_length=20, choices=TASK_TYPES, default='required')
    order = models.PositiveIntegerField(default=0)
    url_pattern = models.CharField(max_length=200, help_text="URL pattern name for completing this task")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

class CompanySetupProgress(models.Model):
    """Tracks company's progress in completing setup tasks"""
    company = models.OneToOneField('Company', on_delete=models.CASCADE, related_name='setup_progress')
    completed_tasks = models.ManyToManyField(CompanySetupTask, through='CompanyTaskCompletion')
    last_updated = models.DateTimeField(auto_now=True)

    def get_completion_percentage(self):
        """Calculate the percentage of required tasks completed"""
        required_tasks = CompanySetupTask.objects.filter(task_type='required', is_active=True).count()
        completed_required = self.completed_tasks.filter(task_type='required', is_active=True).count()
        if required_tasks == 0:
            return 100
        return (completed_required / required_tasks) * 100

    def get_next_task(self):
        """Get the next incomplete required task"""
        completed_ids = self.completed_tasks.values_list('id', flat=True)
        return CompanySetupTask.objects.filter(
            task_type='required',
            is_active=True
        ).exclude(
            id__in=completed_ids
        ).order_by('order').first()

    def __str__(self):
        return f"Setup Progress for {self.company.name}"

class TutorialStep(models.Model):
    """Steps in the onboarding tutorial"""
    title = models.CharField(max_length=100)
    description = models.TextField()
    target_element = models.CharField(max_length=100, help_text="CSS selector for the element to highlight")
    position = models.CharField(max_length=20, choices=[
        ('top', 'Top'),
        ('bottom', 'Bottom'),
        ('left', 'Left'),
        ('right', 'Right'),
    ], default='bottom')
    order = models.PositiveIntegerField(default=0)
    page_url = models.CharField(max_length=200, help_text="URL pattern name where this step should appear")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return self.title

class TutorialProgress(models.Model):
    """Tracks user's progress through the tutorial"""
    user = models.OneToOneField('auth.User', on_delete=models.CASCADE, related_name='tutorial_progress')
    completed_steps = models.ManyToManyField(TutorialStep)
    is_completed = models.BooleanField(default=False)
    last_step = models.ForeignKey(TutorialStep, null=True, blank=True, on_delete=models.SET_NULL, related_name='last_step_users')
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Tutorial Progress for {self.user.username}"

    def get_next_step(self):
        """Get the next uncompleted step"""
        completed_ids = self.completed_steps.values_list('id', flat=True)
        return TutorialStep.objects.filter(
            is_active=True
        ).exclude(
            id__in=completed_ids
        ).order_by('order').first()

    def mark_step_complete(self, step):
        """Mark a step as complete and update progress"""
        if step not in self.completed_steps.all():
            self.completed_steps.add(step)
            self.last_step = step
            
            # Check if this was the last step
            remaining_steps = TutorialStep.objects.filter(
                is_active=True
            ).exclude(
                id__in=self.completed_steps.values_list('id', flat=True)
            ).exists()
            
            if not remaining_steps:
                self.is_completed = True
                self.completed_at = timezone.now()
            
            self.save()

class SystemComponent(models.Model):
    """Represents a system component that can be monitored (e.g., API, Database, Storage)"""
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=[
        ('operational', 'Operational'),
        ('degraded', 'Degraded Performance'),
        ('partial_outage', 'Partial Outage'),
        ('major_outage', 'Major Outage'),
        ('maintenance', 'Under Maintenance'),
    ], default='operational')
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    last_checked = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

class MaintenanceEvent(models.Model):
    """Scheduled maintenance events"""
    title = models.CharField(max_length=200)
    description = models.TextField()
    components = models.ManyToManyField(SystemComponent)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    status = models.CharField(max_length=20, choices=[
        ('scheduled', 'Scheduled'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], default='scheduled')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-start_time']

    def __str__(self):
        return self.title

    def is_active(self):
        """Check if maintenance is currently active"""
        now = timezone.now()
        return (
            self.status == 'in_progress' and
            self.start_time <= now and
            self.end_time >= now
        )

class SystemIncident(models.Model):
    """Records system incidents and outages"""
    title = models.CharField(max_length=200)
    description = models.TextField()
    components = models.ManyToManyField(SystemComponent)
    severity = models.CharField(max_length=20, choices=[
        ('minor', 'Minor'),
        ('major', 'Major'),
        ('critical', 'Critical'),
    ])
    status = models.CharField(max_length=20, choices=[
        ('investigating', 'Investigating'),
        ('identified', 'Identified'),
        ('monitoring', 'Monitoring'),
        ('resolved', 'Resolved'),
    ], default='investigating')
    started_at = models.DateTimeField()
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-started_at']

    def __str__(self):
        return self.title

    def is_active(self):
        """Check if incident is still active"""
        return self.status != 'resolved'

class IncidentUpdate(models.Model):
    """Updates for system incidents"""
    incident = models.ForeignKey(SystemIncident, on_delete=models.CASCADE, related_name='updates')
    message = models.TextField()
    status = models.CharField(max_length=20, choices=[
        ('investigating', 'Investigating'),
        ('identified', 'Identified'),
        ('monitoring', 'Monitoring'),
        ('resolved', 'Resolved'),
    ])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Update for {self.incident.title}"

class CompanyTaskCompletion(models.Model):
    """Records when a company completes a setup task"""
    setup_progress = models.ForeignKey(CompanySetupProgress, on_delete=models.CASCADE)
    task = models.ForeignKey(CompanySetupTask, on_delete=models.CASCADE)
    completed_at = models.DateTimeField(auto_now_add=True)
    completed_by = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True)

    class Meta:
        unique_together = ['setup_progress', 'task']

    def __str__(self):
        return f"{self.task.name} completed for {self.setup_progress.company.name}"

class Company(models.Model):
    CURRENCY_CHOICES = [
        ('USD', 'US Dollar ($)'),
        ('EUR', 'Euro (€)'),
        ('GBP', 'British Pound (£)'),
        ('JPY', 'Japanese Yen (¥)'),
        ('AUD', 'Australian Dollar (A$)'),
        ('CAD', 'Canadian Dollar (C$)'),
        ('CHF', 'Swiss Franc (CHF)'),
        ('CNY', 'Chinese Yuan (¥)'),
        ('INR', 'Indian Rupee (₹)'),
        ('KES', 'Kenyan Shilling (KSh)'),
        ('NGN', 'Nigerian Naira (₦)'),
        ('ZAR', 'South African Rand (R)'),
        ('UGX', 'Ugandan Shilling (USh)'),
        ('TZS', 'Tanzanian Shilling (TSh)'),
        ('RWF', 'Rwandan Franc (RF)'),
    ]
    
    name = models.CharField(max_length=255, unique=True) # Each company needs a unique name
    email = models.EmailField(max_length=255, blank=True, null=True) # Optional email
    phone = models.CharField(max_length=50, blank=True, null=True)   # Optional phone
    address = models.TextField(blank=True, null=True)
    logo = models.ImageField(upload_to='company_logos/', blank=True, null=True, help_text="Company logo for invoices and branding")
    created_at = models.DateTimeField(auto_now_add=True)
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.SET_NULL, null=True, blank=True)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default='USD')
    trial_ends_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    
    # Public Booking Settings
    public_slug = models.SlugField(
        max_length=100, 
        unique=True, 
        blank=True, 
        null=True,
        help_text="Unique URL slug for public booking page (e.g., 'acme-corp')"
    )
    public_bookings_enabled = models.BooleanField(
        default=False,
        help_text="Enable public booking page for customers"
    )
    public_description = models.TextField(
        blank=True,
        help_text="Description shown on public booking page"
    )
    public_welcome_message = models.CharField(
        max_length=500,
        blank=True,
        help_text="Welcome message shown at top of public booking page"
    )
    public_contact_email = models.EmailField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Contact email shown on public booking page"
    )
    public_contact_phone = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        help_text="Contact phone shown on public booking page"
    )
    public_rental_terms = models.TextField(
        blank=True,
        help_text="Rental terms and conditions shown to customers (damages, lost items, late returns, replacement fees, etc.)"
    )
    require_deposit = models.BooleanField(
        default=False,
        help_text="Require deposit payment for bookings"
    )
    deposit_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=50.00,
        help_text="Deposit percentage of total cost (e.g., 50.00 for 50%)"
    )
    stripe_enabled = models.BooleanField(
        default=False,
        help_text="Enable Stripe payment processing for online deposits"
    )
    stripe_secret_key = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Stripe Secret Key (starts with sk_test_ or sk_live_)"
    )
    stripe_publishable_key = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Stripe Publishable Key (starts with pk_test_ or pk_live_)"
    )
    mobile_money_enabled = models.BooleanField(
        default=False,
        help_text="Enable Mobile Money (MTN & Airtel) payment processing for online deposits"
    )
    mtn_mobile_money_number = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        help_text="MTN Mobile Money phone number (e.g., 0777123456)"
    )
    airtel_money_number = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        help_text="Airtel Money phone number (e.g., 0700123456)"
    )
    flutterwave_enabled = models.BooleanField(
        default=False,
        help_text="Enable Flutterwave payment processing for online deposits"
    )
    flutterwave_public_key = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Flutterwave Public Key"
    )
    flutterwave_secret_key = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Flutterwave Secret Key"
    )
    flutterwave_encryption_key = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Flutterwave Encryption Key (optional)"
    )
    paypal_enabled = models.BooleanField(
        default=False,
        help_text="Enable PayPal payment processing for online deposits"
    )
    paypal_client_id = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="PayPal Client ID"
    )
    paypal_secret = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="PayPal Secret Key"
    )
    paypal_mode = models.CharField(
        max_length=10,
        choices=[('sandbox', 'Sandbox (Testing)'), ('live', 'Live (Production)')],
        default='sandbox',
        help_text="PayPal mode: Sandbox for testing, Live for production"
    )

    def get_subscription_status(self):
        """Get the current subscription status"""
        if hasattr(self, 'subscription'):
            return self.subscription.status
        return 'no_subscription'

    def is_subscription_active(self):
        """Check if the company has an active subscription"""
        if not self.is_active:
            return False
        
        if hasattr(self, 'subscription'):
            return self.subscription.is_active()
        
        # Check trial period
        if self.trial_ends_at and self.trial_ends_at > timezone.now():
            return True
            
        return False

    def is_on_trial(self):
        """Check if the company is on trial period"""
        return self.trial_ends_at and self.trial_ends_at > timezone.now()

    def get_current_plan(self):
        """Get the current subscription plan"""
        if hasattr(self, 'subscription'):
            return self.subscription.plan
        return None

    def can_add_users(self, count=1):
        """Check if company can add more users"""
        # Always allow if company is active (even without subscription/trial)
        # For new companies, be permissive
        if not self.is_active:
            return False
        
        # If company has an active subscription, check those limits
        if hasattr(self, 'subscription') and self.subscription:
            return self.subscription.can_add_users(count)
        
        # If on trial, use the basic plan limits
        if self.is_on_trial():
            basic_plan = SubscriptionPlan.objects.filter(plan_type='basic').first()
            if basic_plan:
                current_users = self.userprofile_set.count()
                return basic_plan.check_limit('users', current_users + count)
        
        # For companies without subscription or trial, allow unlimited (or reasonable default)
        # This allows new companies to add users during setup
        return True

    def can_add_items(self, count=1):
        """Check if company can add more items"""
        if not self.is_subscription_active():
            return False
        
        if hasattr(self, 'subscription'):
            return self.subscription.can_add_items(count)
        
        # During trial, use the basic plan limits
        basic_plan = SubscriptionPlan.objects.filter(plan_type='basic').first()
        if basic_plan:
            current_items = self.item_set.count()
            return basic_plan.check_limit('items', current_items + count)
            
        return False

    def get_usage_stats(self):
        """Get current usage statistics"""
        return {
            'users': {
                'current': self.userprofile_set.count(),
                'limit': self.get_current_plan().max_users if self.get_current_plan() else 0
            },
            'items': {
                'current': self.item_set.count(),
                'limit': self.get_current_plan().max_items if self.get_current_plan() else 0
            }
        }
    
    def save(self, *args, **kwargs):
        """Auto-generate public_slug if not provided"""
        if not self.public_slug and self.name:
            from django.utils.text import slugify
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1
            # Ensure uniqueness
            while Company.objects.filter(public_slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.public_slug = slug
        super().save(*args, **kwargs)
    
    def get_public_url(self):
        """Get the public booking page URL"""
        if self.public_slug and self.public_bookings_enabled:
            from django.urls import reverse
            try:
                return reverse('public-catalog', kwargs={'company_slug': self.public_slug})
            except:
                return None
        return None
   
    def __str__(self):
        return self.name

class Customer(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    contact_info = models.TextField()
    is_on_watch_list = models.BooleanField(default=False)
    watch_list_reason = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.name

class Item(models.Model):
    """Represents bulk rental items like chairs, tables."""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    category = models.CharField(max_length=100)
    UNIT_CHOICES = [
        ('piece', 'Piece'),
        ('kg', 'Kilogram'),
        ('g', 'Gram'),
        ('l', 'Liter'),
        ('ml', 'Milliliter'),
        ('m', 'Meter'),
        ('cm', 'Centimeter'),
        ('sqm', 'Square Meter'),
        ('box', 'Box'),
        ('set', 'Set'),
        ('unit', 'Unit'),
        ('pack', 'Pack'),
        ('roll', 'Roll'),
        ('other', 'Other')
    ]
    unit_of_measure = models.CharField(max_length=20, choices=UNIT_CHOICES, default='piece')
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2, help_text="Purchase cost per unit", default=0.00)
    unit_replacement_cost = models.DecimalField(max_digits=10, decimal_places=2)
    daily_rental_rate = models.DecimalField(max_digits=10, decimal_places=2)
    current_stock = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=5)
    image = models.ImageField(
        upload_to='items/',
        blank=True,
        null=True,
        help_text="Image of the item for display on public booking page"
    )

    def __str__(self):
        return f"{self.name} (Stock: {self.current_stock})"

class CompanyRole(models.Model):
    """Defines company-specific roles with associated Django Group"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    group = models.ForeignKey('auth.Group', on_delete=models.CASCADE)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} ({self.company.name})"

    class Meta:
        unique_together = ['company', 'name']

    def save(self, *args, **kwargs):
        # Create or update corresponding Django Group
        if not self.group_id:
            self.group = Group.objects.create(name=f"{self.company.name}_{self.name}")
        elif self.group.name != f"{self.company.name}_{self.name}":
            self.group.name = f"{self.company.name}_{self.name}"
            self.group.save()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        # Delete associated Django Group
        if self.group:
            self.group.delete()
        super().delete(*args, **kwargs)

class FunctionRole(models.Model):
    """Defines possible roles that can be assigned at functions"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)  # e.g., "Pallbearer", "Usher", "Director"
    description = models.TextField(blank=True)
    required_skills = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name

    class Meta:
        unique_together = ['company', 'name']

class Function(models.Model):
    """Represents a funeral service or event"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    name = models.CharField(max_length=255)  # e.g., "Smith Family Service"
    date = models.DateField()
    time = models.TimeField()
    location = models.CharField(max_length=255)
    client_name = models.CharField(max_length=255)
    client_contact = models.CharField(max_length=255)
    notes = models.TextField(blank=True)
    
    # Financial tracking
    total_revenue = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Total revenue from this function")
    total_expenses = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Total expenses for this function")
    revenue_paid = models.BooleanField(default=False, help_text="Whether revenue has been paid")
    revenue_paid_date = models.DateTimeField(null=True, blank=True, help_text="Date revenue was paid")
    
    # Completion tracking
    completion_summary = models.TextField(blank=True, help_text="Post-function completion summary")
    completion_notes = models.TextField(blank=True, help_text="Additional completion notes")
    completed_at = models.DateTimeField(null=True, blank=True, help_text="When function was marked as completed")
    
    # Template reference (for templates)
    template_name = models.CharField(max_length=255, blank=True, help_text="Name of template used (if any)")
    
    STATUS_CHOICES = [
        ('Scheduled', 'Scheduled'),
        ('In Progress', 'In Progress'),
        ('Completed', 'Completed'),
        ('Cancelled', 'Cancelled')
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Scheduled')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} - {self.date}"
    
    @property
    def net_profit(self):
        """Calculate net profit (revenue - expenses)"""
        return self.total_revenue - self.total_expenses
    
    def save(self, *args, **kwargs):
        # Auto-set completed_at when status changes to Completed
        if self.status == 'Completed' and not self.completed_at:
            from django.utils import timezone
            self.completed_at = timezone.now()
        super().save(*args, **kwargs)

class Employee(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    PAY_STRUCTURE_CHOICES = [
        ('Monthly', 'Monthly'),
        ('Daily', 'Daily'),
        ('Per Function', 'Per Function'),
    ]
    name = models.CharField(max_length=255)
    role = models.CharField(max_length=100, null=True, blank=True)  # Simple text field for role
    billing_rate_to_client = models.DecimalField(max_digits=10, decimal_places=2)
    pay_structure = models.CharField(max_length=20, choices=PAY_STRUCTURE_CHOICES, default='Per Function')
    pay_rate = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.role})"
    
    def is_available_on_date(self, date):
        """Check if employee is available on a specific date"""
        assignments = self.functionassignment_set.filter(
            function__date=date,
            status__in=['Assigned', 'Confirmed']
        )
        return not assignments.exists()
    
    def get_assignments_for_date(self, date):
        """Get all assignments for a specific date"""
        return self.functionassignment_set.filter(
            function__date=date
        ).select_related('function', 'role')
    
    def get_primary_site(self):
        """Get the employee's primary site assignment"""
        try:
            return self.siteassignment_set.get(is_primary=True).site
        except SiteAssignment.DoesNotExist:
            return None
    
    def get_all_sites(self):
        """Get all sites the employee is assigned to"""
        return Site.objects.filter(siteassignment__employee=self)

class FunctionAssignment(models.Model):
    """Links employees to functions with specific roles"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    function = models.ForeignKey(Function, on_delete=models.CASCADE, related_name='assignments')
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE)
    role = models.ForeignKey(FunctionRole, on_delete=models.CASCADE)
    STATUS_CHOICES = [
        ('Assigned', 'Assigned'),
        ('Confirmed', 'Confirmed'),
        ('Completed', 'Completed'),
        ('No Show', 'No Show'),
        ('Cancelled', 'Cancelled')
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Assigned')
    start_time = models.TimeField()
    end_time = models.TimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    performance_rating = models.PositiveSmallIntegerField(null=True, blank=True)  # 1-5 rating
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ['function', 'employee', 'role']

    def __str__(self):
        return f"{self.employee.name} as {self.role.name} at {self.function.name}"

class FunctionIssue(models.Model):
    """Tracks problems or incidents during functions"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    function = models.ForeignKey(Function, on_delete=models.CASCADE, related_name='issues')
    reported_by = models.ForeignKey(Employee, on_delete=models.SET_NULL, null=True, related_name='reported_issues')
    SEVERITY_CHOICES = [
        ('Low', 'Low'),
        ('Medium', 'Medium'),
        ('High', 'High'),
        ('Critical', 'Critical')
    ]
    title = models.CharField(max_length=255)
    description = models.TextField()
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default='Medium')
    STATUS_CHOICES = [
        ('Reported', 'Reported'),
        ('Under Review', 'Under Review'),
        ('Resolved', 'Resolved'),
        ('Closed', 'Closed')
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Reported')
    resolution_notes = models.TextField(blank=True)
    resolved_by = models.ForeignKey(Employee, on_delete=models.SET_NULL, null=True, blank=True, related_name='resolved_issues')
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} - {self.function.name}"

class FunctionItemAssignment(models.Model):
    """Links inventory items and assets to functions for booking"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    function = models.ForeignKey(Function, on_delete=models.CASCADE, related_name='item_assignments')
    
    # Item type - either inventory item or serialized asset
    item_type = models.CharField(
        max_length=20,
        choices=[
            ('item', 'Inventory Item'),
            ('asset', 'Serialized Asset'),
        ]
    )
    
    # Link to Item (if item_type is 'item')
    item = models.ForeignKey(
        'Item',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        help_text="Required if item_type is 'item'"
    )
    
    # Link to SerializedAsset (if item_type is 'asset')
    asset = models.ForeignKey(
        'SerializedAsset',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        help_text="Required if item_type is 'asset'"
    )
    
    # Quantity (for items, always 1 for assets)
    quantity = models.PositiveIntegerField(default=1, help_text="Quantity for items, always 1 for assets")
    
    # Booking status
    STATUS_CHOICES = [
        ('booked', 'Booked'),
        ('dispatched', 'Dispatched'),
        ('returned', 'Returned'),
        ('cancelled', 'Cancelled'),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='booked')
    
    # Notes
    notes = models.TextField(blank=True, help_text="Notes about this assignment")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['function__date', 'item_type', 'id']
        indexes = [
            models.Index(fields=['company', 'function']),
            models.Index(fields=['item']),
            models.Index(fields=['asset']),
            models.Index(fields=['status']),
        ]
    
    def __str__(self):
        item_name = self.item.name if self.item else self.asset.name
        return f"{self.function.name} - {item_name} (x{self.quantity})"
    
    def get_item_name(self):
        """Get the name of the item or asset"""
        if self.item_type == 'item' and self.item:
            return self.item.name
        elif self.item_type == 'asset' and self.asset:
            return f"{self.asset.name} ({self.asset.serial_number})"
        return "Unknown"
    
    def is_available(self):
        """Check if the item/asset is available for the function date"""
        if self.item_type == 'item':
            # Check if enough stock is available
            return self.item.current_stock >= self.quantity
        elif self.item_type == 'asset':
            # Check if asset is available (not rented or in maintenance)
            return self.asset.status == 'Available'
        return False
    
    # Dispatch tracking
    dispatched_at = models.DateTimeField(null=True, blank=True, help_text="When items/assets were dispatched to function")
    dispatched_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='dispatched_function_items')

class FunctionExpense(models.Model):
    """Track expenses associated with a function"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    function = models.ForeignKey(Function, on_delete=models.CASCADE, related_name='expenses')
    
    EXPENSE_TYPE_CHOICES = [
        ('transportation', 'Transportation/Fuel'),
        ('setup', 'Setup Fees'),
        ('labor', 'Labor Costs'),
        ('equipment', 'Equipment Rental'),
        ('supplies', 'Supplies/Materials'),
        ('other', 'Other'),
    ]
    
    expense_type = models.CharField(max_length=30, choices=EXPENSE_TYPE_CHOICES, default='other')
    description = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    expense_date = models.DateField(default=timezone.now, help_text="Date expense was incurred")
    receipt_number = models.CharField(max_length=100, blank=True, help_text="Receipt/invoice number")
    notes = models.TextField(blank=True)
    
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='recorded_function_expenses')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-expense_date', '-created_at']
        indexes = [
            models.Index(fields=['company', 'function']),
            models.Index(fields=['expense_type']),
        ]
    
    def __str__(self):
        return f"{self.function.name} - {self.description} (${self.amount})"
    
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Update function total_expenses
        total = FunctionExpense.objects.filter(function=self.function).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00')
        self.function.total_expenses = total
        self.function.save(update_fields=['total_expenses'])

class FunctionChecklistItem(models.Model):
    """Pre-function checklist items"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    function = models.ForeignKey(Function, on_delete=models.CASCADE, related_name='checklist_items')
    
    item_text = models.CharField(max_length=255, help_text="Checklist item description")
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='completed_checklist_items')
    notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['id']
        indexes = [
            models.Index(fields=['company', 'function']),
            models.Index(fields=['is_completed']),
        ]
    
    def __str__(self):
        status = "✓" if self.is_completed else "○"
        return f"{status} {self.item_text}"

class FunctionTemplate(models.Model):
    """Templates for creating functions quickly"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    name = models.CharField(max_length=255, help_text="Template name (e.g., 'Standard Memorial Service')")
    description = models.TextField(blank=True, help_text="Template description")
    
    # Default function fields
    default_location = models.CharField(max_length=255, blank=True)
    default_time = models.TimeField(null=True, blank=True)
    default_notes = models.TextField(blank=True)
    
    # Template items/assets (stored as JSON or related model)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['name']
        unique_together = ['company', 'name']
    
    def __str__(self):
        return self.name

class FunctionTemplateItem(models.Model):
    """Items/assets included in a function template"""
    template = models.ForeignKey(FunctionTemplate, on_delete=models.CASCADE, related_name='template_items')
    
    item_type = models.CharField(
        max_length=20,
        choices=[
            ('item', 'Inventory Item'),
            ('asset', 'Serialized Asset'),
        ]
    )
    
    item = models.ForeignKey('Item', on_delete=models.CASCADE, null=True, blank=True)
    asset = models.ForeignKey('SerializedAsset', on_delete=models.CASCADE, null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['item_type', 'id']
    
    def __str__(self):
        item_name = self.item.name if self.item else self.asset.name
        return f"{self.template.name} - {item_name} (x{self.quantity})"

class FunctionActivity(models.Model):
    """Activity log/timeline for functions"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    function = models.ForeignKey(Function, on_delete=models.CASCADE, related_name='activities')
    
    ACTIVITY_TYPE_CHOICES = [
        ('item_dispatched', 'Item/Asset Dispatched'),
        ('item_returned', 'Item/Asset Returned'),
        ('staff_assigned', 'Staff Assigned'),
        ('staff_arrived', 'Staff Arrived'),
        ('function_started', 'Function Started'),
        ('issue_reported', 'Issue Reported'),
        ('issue_resolved', 'Issue Resolved'),
        ('expense_recorded', 'Expense Recorded'),
        ('revenue_recorded', 'Revenue Recorded'),
        ('note_added', 'Note Added'),
        ('status_changed', 'Status Changed'),
        ('other', 'Other'),
    ]
    
    activity_type = models.CharField(max_length=30, choices=ACTIVITY_TYPE_CHOICES, default='other')
    description = models.TextField()
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='function_activities')
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['company', 'function']),
            models.Index(fields=['activity_type']),
            models.Index(fields=['created_at']),
        ]
    
    def __str__(self):
        return f"{self.function.name} - {self.get_activity_type_display()} ({self.created_at})"

class FunctionSignature(models.Model):
    """Customer signature/confirmation for function items"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    function = models.ForeignKey(Function, on_delete=models.CASCADE, related_name='signatures')
    
    signature_type = models.CharField(
        max_length=20,
        choices=[
            ('pickup', 'Items Pickup Confirmation'),
            ('return', 'Items Return Confirmation'),
            ('function', 'Function Completion Confirmation'),
        ]
    )
    
    signee_name = models.CharField(max_length=255, help_text="Name of person signing")
    signee_contact = models.CharField(max_length=255, blank=True, help_text="Contact information")
    signature_data = models.TextField(blank=True, help_text="Base64 encoded signature image")
    confirmation_notes = models.TextField(blank=True)
    
    signed_at = models.DateTimeField(auto_now_add=True)
    signed_by_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='witnessed_signatures')
    
    class Meta:
        ordering = ['-signed_at']
        indexes = [
            models.Index(fields=['company', 'function']),
            models.Index(fields=['signature_type']),
        ]
    
    def __str__(self):
        return f"{self.function.name} - {self.get_signature_type_display()} by {self.signee_name}"

class Site(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    location = models.CharField(max_length=255, blank=True, null=True)
    contact_person = models.CharField(max_length=255, blank=True, null=True)
    contact_info = models.CharField(max_length=255, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    assigned_employees = models.ManyToManyField('Employee', through='SiteAssignment', related_name='assigned_sites')

    def __str__(self):
        return self.name

class SiteAssignment(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    site = models.ForeignKey(Site, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE)
    assigned_date = models.DateField(auto_now_add=True)
    is_primary = models.BooleanField(default=False)  # Indicates if this is the employee's primary site
    notes = models.TextField(blank=True)

    class Meta:
        unique_together = ['site', 'employee']  # An employee can only be assigned to a site once

    def __str__(self):
        return f"{self.employee.name} at {self.site.name}"

class SerializedAsset(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    """Represents unique, trackable assets like tools, vehicles."""
    STATUS_CHOICES = [
        ('Available', 'Available'),
        ('Rented', 'Rented'),
        ('Maintenance', 'Needs Maintenance'),
        ('Lost', 'Lost'),
    ]
    name = models.CharField(max_length=255)
    asset_type = models.CharField(max_length=100)
    serial_number = models.CharField(max_length=255)
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Original purchase cost of the asset")
    replacement_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    daily_rental_rate = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Daily rate for late fee calculation")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Available')
    condition_notes = models.TextField(blank=True, null=True)
    image = models.ImageField(
        upload_to='assets/',
        blank=True,
        null=True,
        help_text="Image of the asset for display on public booking page"
    )

    class Meta:
        unique_together = [['company', 'serial_number']]

    def __str__(self):
        return f"{self.name} ({self.serial_number})"

class Consumable(models.Model):
    UNIT_CHOICES = [
        ('piece', 'Piece'),
        ('kg', 'Kilogram'),
        ('g', 'Gram'),
        ('l', 'Liter'),
        ('ml', 'Milliliter'),
        ('m', 'Meter'),
        ('cm', 'Centimeter'),
        ('sqm', 'Square Meter'),
        ('box', 'Box'),
        ('set', 'Set'),
        ('pack', 'Pack'),
        ('bottle', 'Bottle'),
        ('bag', 'Bag'),
        ('roll', 'Roll'),
    ]
    
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    """Represents items that get used up, like cement, fuel."""
    name = models.CharField(max_length=255)
    category = models.CharField(max_length=100)
    unit_of_measure = models.CharField(max_length=20, choices=UNIT_CHOICES, default='piece')
    current_stock = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.name} (Stock: {self.current_stock})"

class Alert(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    LEVEL_CHOICES = [
        ('Info', 'Info'),
        ('Warning', 'Warning'),
        ('Critical', 'Critical'),
    ]
    message = models.TextField()
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default='Info')
    created_at = models.DateTimeField(auto_now_add=True)
    is_resolved = models.BooleanField(default=False)

    def __str__(self):
        return f"[{self.level}] {self.message}"

class Notification(models.Model):
    """In-app notifications for users"""
    NOTIFICATION_TYPES = [
        ('booking_created', 'Booking Created'),
        ('booking_confirmed', 'Booking Confirmed'),
        ('booking_reminder', 'Booking Reminder'),
        ('booking_cancelled', 'Booking Cancelled'),
        ('booking_converted', 'Booking Converted'),
        ('payment_received', 'Payment Received'),
        ('payment_reminder', 'Payment Reminder'),
        ('low_stock', 'Low Stock Alert'),
        ('overdue_rental', 'Overdue Rental'),
        ('overdue_payment', 'Overdue Payment'),
        ('function_reminder', 'Function Reminder'),
        ('item_returned', 'Item Returned'),
        ('system_alert', 'System Alert'),
        ('other', 'Other'),
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('normal', 'Normal'),
        ('high', 'High'),
        ('urgent', 'Urgent'),
    ]
    
    # Recipient
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications', null=True, blank=True)
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='notifications', null=True, blank=True)
    
    # Notification details
    notification_type = models.CharField(max_length=30, choices=NOTIFICATION_TYPES, default='other')
    title = models.CharField(max_length=255)
    message = models.TextField()
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='normal')
    
    # Status
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    
    # Related object (for linking to relevant pages)
    content_type = models.ForeignKey('contenttypes.ContentType', on_delete=models.SET_NULL, null=True, blank=True)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    action_url = models.CharField(max_length=500, blank=True, help_text="URL to view related object")
    
    # Email tracking
    email_sent = models.BooleanField(default=False)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['company', '-created_at']),
            models.Index(fields=['is_read', '-created_at']),
            models.Index(fields=['notification_type', '-created_at']),
        ]
    
    def __str__(self):
        return f"{self.title} - {self.user.username if self.user else 'System'}"
    
    def mark_as_read(self):
        """Mark notification as read"""
        self.is_read = True
        self.read_at = timezone.now()
        self.save(update_fields=['is_read', 'read_at'])

class NotificationPreference(models.Model):
    """User preferences for notifications"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='notification_preferences')
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='notification_preferences')
    
    # Email preferences
    email_booking_created = models.BooleanField(default=True)
    email_booking_reminder = models.BooleanField(default=True)
    email_payment_received = models.BooleanField(default=True)
    email_payment_reminder = models.BooleanField(default=True)
    email_low_stock = models.BooleanField(default=True)
    email_overdue_rental = models.BooleanField(default=True)
    email_overdue_payment = models.BooleanField(default=True)
    email_function_reminder = models.BooleanField(default=True)
    email_system_alerts = models.BooleanField(default=True)
    
    # In-app preferences
    in_app_enabled = models.BooleanField(default=True)
    
    # Digest preferences
    daily_digest = models.BooleanField(default=False)
    weekly_digest = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = 'Notification Preference'
        verbose_name_plural = 'Notification Preferences'
    
    def __str__(self):
        return f"Preferences for {self.user.username}"

class SavedFilter(models.Model):
    """Saved search filters for quick access"""
    FILTER_TYPES = [
        ('global', 'Global Search'),
        ('items', 'Items'),
        ('customers', 'Customers'),
        ('orders', 'Rental Orders'),
        ('bookings', 'Bookings'),
        ('assets', 'Assets'),
        ('functions', 'Functions'),
        ('expenses', 'Expenses'),
        ('income', 'Income'),
        ('payroll', 'Payroll'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='saved_filters')
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='saved_filters')
    
    name = models.CharField(max_length=255, help_text="Name for this saved filter")
    filter_type = models.CharField(max_length=20, choices=FILTER_TYPES, default='global')
    
    # Search parameters stored as JSON
    search_params = models.JSONField(default=dict, help_text="Stored search parameters")
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_default = models.BooleanField(default=False, help_text="Use as default filter")
    
    class Meta:
        ordering = ['-is_default', '-updated_at']
        unique_together = [['user', 'company', 'name', 'filter_type']]
        indexes = [
            models.Index(fields=['user', 'company', 'filter_type']),
        ]
    
    def __str__(self):
        return f"{self.name} ({self.get_filter_type_display()})"

class AuditLog(models.Model):
    """Comprehensive audit trail for tracking all changes in the system"""
    ACTION_CHOICES = [
        ('create', 'Created'),
        ('update', 'Updated'),
        ('delete', 'Deleted'),
        ('view', 'Viewed'),
    ]
    
    # User information
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs')
    username = models.CharField(max_length=150, blank=True, help_text="Stored username in case user is deleted")
    
    # Action information
    action = models.CharField(max_length=10, choices=ACTION_CHOICES)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    
    # Model information
    content_type = models.ForeignKey('contenttypes.ContentType', on_delete=models.SET_NULL, null=True)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    model_name = models.CharField(max_length=100, db_index=True)
    object_repr = models.CharField(max_length=255, blank=True, help_text="String representation of the object")
    
    # Company context (for multi-tenant filtering)
    company = models.ForeignKey(Company, on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs')
    
    # Change details
    changes = models.JSONField(default=dict, blank=True, help_text="Field changes: {'field': {'old': value, 'new': value}}")
    additional_info = models.TextField(blank=True, help_text="Additional context or notes")
    
    # Request information
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    
    class Meta:
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['-timestamp']),
            models.Index(fields=['model_name', 'object_id']),
            models.Index(fields=['user', '-timestamp']),
            models.Index(fields=['company', '-timestamp']),
            models.Index(fields=['action', '-timestamp']),
        ]
        verbose_name = 'Audit Log'
        verbose_name_plural = 'Audit Logs'
    
    def __str__(self):
        user_str = self.username or (self.user.username if self.user else 'System')
        return f"{user_str} {self.get_action_display()} {self.model_name} #{self.object_id} at {self.timestamp}"
    
    def get_changes_display(self):
        """Format changes for display"""
        if not self.changes:
            return "No field changes"
        
        changes_list = []
        for field, change_data in self.changes.items():
            old_val = change_data.get('old', 'N/A')
            new_val = change_data.get('new', 'N/A')
            changes_list.append(f"{field}: {old_val} → {new_val}")
        
        return "; ".join(changes_list)

# --- MODELS FOR RENTALS (NEW SYSTEM) ---

class RentalOrder(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    checkout_date = models.DateTimeField(auto_now_add=True)
    expected_return_date = models.DateField()
    is_finalized = models.BooleanField(default=False)
    actual_return_date = models.DateField(null=True, blank=True)
    total_late_fee_calculated = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_replacement_fee_calculated = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    is_fully_reconciled = models.BooleanField(default=False)
    currency = models.CharField(
        max_length=3,
        choices=Company.CURRENCY_CHOICES,
        default='USD',
        help_text="Currency at time of order creation"
    )

    @property
    def company_order_number(self):
        """Get the order number for this company by counting previous orders"""
        return RentalOrder.objects.filter(
            company=self.company,
            id__lte=self.id
        ).count()

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)

    # --- FUNCTION MOVED HERE ---
    def get_total_outstanding(self):
        outstanding = (self.total_late_fee_calculated + self.total_replacement_fee_calculated) - self.total_amount_paid
        return max(Decimal('0.00'), outstanding) # Ensure it doesn't go below zero

    def __str__(self):
        return f"Order #{self.company_order_number} for {self.customer.name}"


class RentalLineItem(models.Model):
    order = models.ForeignKey(RentalOrder, related_name='line_items', on_delete=models.CASCADE)
    item = models.ForeignKey(Item, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField()
    daily_rate_at_time_of_rental = models.DecimalField(max_digits=10, decimal_places=2)

    # --- get_total_outstanding IS REMOVED FROM HERE ---

    # Optional: Keep the get_total for line item if needed elsewhere, otherwise remove
    # def get_total(self):
    #     rental_days = (self.order.expected_return_date - self.order.checkout_date.date()).days + 1
    #     if rental_days <= 0:
    #         rental_days = 1
    #     return rental_days * self.quantity * self.daily_rate_at_time_of_rental

    def __str__(self):
        return f"{self.quantity} x {self.item.name} for Order #{self.order.id}"

# --- LOGGING AND RELATIONSHIP MODELS ---

class DispatchLog(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    """Log for tracking SerializedAssets to Customers OR Sites."""
    asset = models.ForeignKey(SerializedAsset, on_delete=models.CASCADE)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, null=True, blank=True)
    site = models.ForeignKey(Site, on_delete=models.CASCADE, null=True, blank=True)
    dispatch_date = models.DateTimeField(auto_now_add=True)
    expected_return_date = models.DateField()
    actual_return_date = models.DateField(blank=True, null=True)
    condition_out = models.CharField(max_length=255)
    condition_in = models.CharField(max_length=255, blank=True, null=True)
    replacement_fee_charged = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    late_fee_calculated = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Late fee for returning after expected date")
    late_fee_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Amount of late fee that has been paid")
    is_late_fee_reconciled = models.BooleanField(default=False, help_text="Whether the late fee has been fully reconciled")
    is_damage_reconciled = models.BooleanField(default=False, help_text="Whether damage/replacement fees have been fully reconciled")

    def get_total_outstanding(self):
        """Calculate total outstanding fees (late fee + replacement fee - amounts paid)"""
        late_outstanding = max(Decimal('0.00'), self.late_fee_calculated - self.late_fee_paid)
        replacement_outstanding = max(Decimal('0.00'), self.replacement_fee_charged)
        return late_outstanding + replacement_outstanding
    
    def get_days_late(self):
        """Calculate number of days late based on return date"""
        if self.actual_return_date and self.expected_return_date:
            days = (self.actual_return_date - self.expected_return_date).days
            return max(0, days)
        return 0
    
    def is_fully_reconciled(self):
        """Check if all fees are reconciled"""
        return self.is_late_fee_reconciled and (
            self.replacement_fee_charged == Decimal('0.00') or self.is_damage_reconciled
        )

    def __str__(self):
        destination = self.customer.name if self.customer else self.site.name
        return f"Dispatch of {self.asset.serial_number} to {destination}"

class ConsumableLog(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    """Log for tracking Consumables issued to Sites."""
    consumable = models.ForeignKey(Consumable, on_delete=models.CASCADE)
    site = models.ForeignKey(Site, on_delete=models.CASCADE)
    quantity_issued = models.PositiveIntegerField()
    date_issued = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Issued {self.quantity_issued} of {self.consumable.name} to {self.site.name}"

class Reconciliation(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    ISSUE_TYPE_CHOICES = [
        ('Late Fee', 'Late Fee'),
        ('Damage Fee', 'Damage/Replacement Fee'),
    ]
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    # Link directly to the order the issue belongs to
    order = models.ForeignKey(RentalOrder, on_delete=models.CASCADE, null=True, blank=True)
    # Link to dispatch log for asset dispatches
    dispatch_log = models.ForeignKey(DispatchLog, on_delete=models.CASCADE, null=True, blank=True, related_name='reconciliations')
    issue_type = models.CharField(max_length=20, choices=ISSUE_TYPE_CHOICES, default='Damage Fee') 
    reconciliation_type = models.CharField(max_length=20, choices=[('Payment', 'Payment'), ('Replacement', 'Item Replacement')]) # Simplified choices
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    quantity_replaced = models.PositiveIntegerField(default=0) # Track quantity if replaced
    item_replaced = models.ForeignKey(Item, on_delete=models.SET_NULL, null=True, blank=True) # Which item was replaced
    asset_replaced = models.ForeignKey(SerializedAsset, on_delete=models.SET_NULL, null=True, blank=True, help_text="For asset replacement")
    notes = models.TextField(blank=True)
    date_reconciled = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Recon for {self.customer.name} ({self.issue_type}) on {self.date_reconciled.date()}"

# --- Supplier & Purchase Order Models ---

class Supplier(models.Model):
    """Represents a supplier/vendor that the company purchases from"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='suppliers')
    name = models.CharField(max_length=255)
    contact_person = models.CharField(max_length=255, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=50, blank=True)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['name']
        
    def __str__(self):
        return f"{self.name} ({self.company.name})"

class PurchaseOrder(models.Model):
    """Represents a bill/purchase order from a supplier (like QuickBooks bills)"""
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='purchase_orders')
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name='purchase_orders')
    bill_number = models.CharField(max_length=100, blank=True, help_text="Supplier's bill/invoice number")
    bill_date = models.DateField(default=timezone.now)
    due_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    
    class Meta:
        ordering = ['-bill_date', '-created_at']
        
    @property
    def total_amount(self):
        """Calculate total amount from line items"""
        return sum(line.total for line in self.line_items.all())
    
    def __str__(self):
        return f"Bill #{self.bill_number or self.id} from {self.supplier.name}"

class PurchaseOrderLineItem(models.Model):
    """Line items on a purchase order (what items were purchased)"""
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name='line_items')
    
    # Item type - inventory item, consumable, or serialized asset
    item_type = models.CharField(
        max_length=20,
        choices=[
            ('item', 'Inventory Item'),
            ('consumable', 'Consumable'),
            ('asset', 'Serialized Asset'),
        ],
        default='item'
    )
    
    # Link to Item (if item_type is 'item')
    item = models.ForeignKey(
        Item,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='purchase_line_items',
        help_text="Required if item_type is 'item'"
    )
    
    # Link to Consumable (if item_type is 'consumable')
    consumable = models.ForeignKey(
        'Consumable',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='purchase_line_items',
        help_text="Required if item_type is 'consumable'"
    )
    
    # Link to SerializedAsset (if item_type is 'asset')
    asset = models.ForeignKey(
        'SerializedAsset',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='purchase_line_items',
        help_text="Required if item_type is 'asset'"
    )
    
    quantity = models.PositiveIntegerField(help_text="Quantity purchased (for items and consumables, always 1 for assets)")
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2, help_text="Cost per unit at time of purchase")
    
    @property
    def total(self):
        """Calculate line item total"""
        return self.quantity * self.unit_cost
    
    @property
    def item_name(self):
        """Get the name of the item/consumable/asset"""
        if self.item_type == 'item' and self.item:
            return self.item.name
        elif self.item_type == 'consumable' and self.consumable:
            return self.consumable.name
        elif self.item_type == 'asset' and self.asset:
            return self.asset.name
        return "Unknown"
    
    class Meta:
        ordering = ['item_type', 'item__name', 'consumable__name', 'asset__name']
        
    def __str__(self):
        item_name = self.item_name
        return f"{self.quantity}x {item_name} @ ${self.unit_cost}"

# --- RENTAL INVOICE MODELS ---

class RentalInvoice(models.Model):
    """Invoice for rental orders or asset dispatches - similar to QuickBooks invoices"""
    INVOICE_TYPE_CHOICES = [
        ('rental_order', 'Rental Order'),
        ('asset_dispatch', 'Asset Dispatch'),
    ]
    
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('sent', 'Sent'),
        ('paid', 'Paid'),
        ('overdue', 'Overdue'),
        ('cancelled', 'Cancelled'),
    ]
    
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='rental_invoices')
    invoice_number = models.CharField(max_length=100, unique=True, help_text="Unique invoice number")
    invoice_type = models.CharField(max_length=20, choices=INVOICE_TYPE_CHOICES)
    currency = models.CharField(
        max_length=3,
        choices=Company.CURRENCY_CHOICES,
        default='USD',
        help_text="Currency at time of invoice creation"
    )
    
    # Link to rental order (if invoice_type is 'rental_order')
    rental_order = models.ForeignKey(RentalOrder, on_delete=models.CASCADE, null=True, blank=True, related_name='invoices')
    
    # Link to dispatch logs (if invoice_type is 'asset_dispatch')
    dispatch_logs = models.ManyToManyField(DispatchLog, related_name='invoices', blank=True)
    
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='rental_invoices')
    invoice_date = models.DateField(default=timezone.now)
    due_date = models.DateField(null=True, blank=True)
    
    # Amounts
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='sent')
    notes = models.TextField(blank=True, help_text="Internal notes")
    terms = models.TextField(blank=True, help_text="Terms and conditions shown on invoice")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    
    class Meta:
        ordering = ['-invoice_date', '-created_at']
        indexes = [
            models.Index(fields=['company', 'invoice_date']),
            models.Index(fields=['customer', 'status']),
        ]
    
    @property
    def balance_due(self):
        """Calculate remaining balance"""
        return max(Decimal('0.00'), self.total_amount - self.amount_paid)
    
    @property
    def is_paid(self):
        """Check if invoice is fully paid"""
        return self.balance_due <= Decimal('0.00')
    
    def __str__(self):
        return f"Invoice #{self.invoice_number} - {self.customer.name} ({self.get_invoice_type_display()})"

class InvoiceLineItem(models.Model):
    """Line items on a rental invoice"""
    invoice = models.ForeignKey(RentalInvoice, on_delete=models.CASCADE, related_name='line_items')
    
    # For rental orders
    rental_line_item = models.ForeignKey(RentalLineItem, on_delete=models.SET_NULL, null=True, blank=True)
    
    # For asset dispatches
    dispatch_log = models.ForeignKey(DispatchLog, on_delete=models.SET_NULL, null=True, blank=True)
    
    # Item/Asset information (stored for historical record)
    description = models.CharField(max_length=255, help_text="Item or asset name")
    serial_number = models.CharField(max_length=255, blank=True, help_text="Serial number for assets")
    quantity = models.PositiveIntegerField(default=1)
    unit_rate = models.DecimalField(max_digits=10, decimal_places=2, help_text="Daily rate at time of invoice")
    days = models.PositiveIntegerField(help_text="Number of rental days")
    line_total = models.DecimalField(max_digits=10, decimal_places=2, help_text="Quantity × Rate × Days")
    
    class Meta:
        ordering = ['id']
    
    def __str__(self):
        return f"{self.description} - ${self.line_total}"

# --- BOOKING MODELS ---

class Booking(models.Model):
    """
    Represents a booking/reservation for items or assets for a future date.
    Can be for a customer OR a function.
    """
    BOOKING_TYPE_CHOICES = [
        ('customer', 'Customer Booking'),
        ('function', 'Function Booking'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('converted', 'Converted to Rental'),
        ('cancelled', 'Cancelled'),
        ('expired', 'Expired'),
    ]
    
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='bookings')
    
    # Booking type - either customer or function
    booking_type = models.CharField(max_length=20, choices=BOOKING_TYPE_CHOICES)
    
    # For customer bookings
    customer = models.ForeignKey(
        Customer, 
        on_delete=models.CASCADE, 
        null=True, 
        blank=True, 
        related_name='bookings',
        help_text="Required if booking_type is 'customer'"
    )
    
    # For function bookings
    function = models.ForeignKey(
        Function,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='bookings',
        help_text="Required if booking_type is 'function'"
    )
    
    # Booking dates
    booking_date = models.DateTimeField(auto_now_add=True, help_text="When the booking was created")
    scheduled_pickup_date = models.DateField(help_text="When items will be picked up/used")
    scheduled_return_date = models.DateField(help_text="When items are expected to be returned")
    
    # Financial information
    estimated_total_cost = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        default=0.00,
        help_text="Estimated total rental cost"
    )
    deposit_amount = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        default=0.00,
        help_text="Deposit paid at booking time"
    )
    deposit_paid = models.BooleanField(default=False, help_text="Whether deposit has been paid")
    deposit_paid_date = models.DateTimeField(null=True, blank=True)
    currency = models.CharField(
        max_length=3,
        choices=Company.CURRENCY_CHOICES,
        default='USD',
        help_text="Currency at time of booking creation"
    )
    
    # Status and tracking
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    booking_number = models.CharField(max_length=50, unique=True, help_text="Unique booking reference")
    
    # Link to converted rental order (if booking was converted)
    converted_rental_order = models.ForeignKey(
        RentalOrder,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='source_booking',
        help_text="Rental order created from this booking"
    )
    
    # Notes
    notes = models.TextField(blank=True, help_text="Internal notes about the booking")
    customer_notes = models.TextField(blank=True, help_text="Notes visible to customer")
    
    # Metadata
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-scheduled_pickup_date', '-created_at']
        indexes = [
            models.Index(fields=['company', 'status']),
            models.Index(fields=['company', 'scheduled_pickup_date']),
            models.Index(fields=['customer', 'status']),
            models.Index(fields=['function', 'status']),
        ]
    
    def save(self, *args, **kwargs):
        """Generate unique booking number if not set"""
        if not self.booking_number:
            prefix = 'BK' if self.booking_type == 'customer' else 'FB'
            self.booking_number = f"{prefix}-{self.company.id:04d}-{timezone.now().strftime('%Y%m%d')}-{get_random_string(6, '0123456789').upper()}"
        super().save(*args, **kwargs)
    
    @property
    def balance_due(self):
        """Calculate remaining balance after deposit"""
        return max(Decimal('0.00'), self.estimated_total_cost - self.deposit_amount)
    
    @property
    def is_past_due(self):
        """Check if scheduled pickup date has passed without conversion"""
        if self.status in ['converted', 'cancelled']:
            return False
        return timezone.now().date() > self.scheduled_pickup_date
    
    @property
    def days_until_pickup(self):
        """Calculate days until scheduled pickup"""
        today = timezone.now().date()
        delta = (self.scheduled_pickup_date - today).days
        return delta
    
    def __str__(self):
        booking_for = self.customer.name if self.booking_type == 'customer' else self.function.name
        return f"Booking {self.booking_number} - {booking_for} ({self.get_status_display()})"


class BookingLineItem(models.Model):
    """
    Line items in a booking - can be either Item (inventory) or SerializedAsset
    """
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name='line_items')
    
    # Item type - either inventory item or serialized asset
    item_type = models.CharField(
        max_length=20,
        choices=[
            ('item', 'Inventory Item'),
            ('asset', 'Serialized Asset'),
        ]
    )
    
    # Link to Item (if item_type is 'item')
    item = models.ForeignKey(
        Item,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        help_text="Required if item_type is 'item'"
    )
    
    # Link to SerializedAsset (if item_type is 'asset')
    asset = models.ForeignKey(
        SerializedAsset,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        help_text="Required if item_type is 'asset'"
    )
    
    # Quantity and rates (snapshot at booking time)
    quantity = models.PositiveIntegerField(default=1, help_text="Quantity for items, always 1 for assets")
    daily_rate_at_booking = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Daily rental rate at time of booking"
    )
    
    # Estimated rental days
    estimated_rental_days = models.PositiveIntegerField(
        default=1,
        help_text="Estimated number of rental days"
    )
    
    # Estimated line total
    estimated_line_total = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0.00,
        help_text="Estimated total: quantity × rate × days"
    )
    
    # Notes
    notes = models.TextField(blank=True)
    
    class Meta:
        ordering = ['id']
    
    def save(self, *args, **kwargs):
        """Calculate estimated line total"""
        if self.daily_rate_at_booking and self.quantity and self.estimated_rental_days:
            self.estimated_line_total = (
                Decimal(str(self.quantity)) * 
                Decimal(str(self.daily_rate_at_booking)) * 
                Decimal(str(self.estimated_rental_days))
            )
        super().save(*args, **kwargs)
    
    def get_item_name(self):
        """Get the name of the item or asset"""
        if self.item_type == 'item' and self.item:
            return self.item.name
        elif self.item_type == 'asset' and self.asset:
            return f"{self.asset.name} ({self.asset.serial_number})"
        return "Unknown"
    
    def __str__(self):
        return f"{self.quantity}x {self.get_item_name()} - ${self.estimated_line_total}"

# --- INCOME TRACKING MODELS ---

class Income(models.Model):
    """
    Unified model to track all income from various sources:
    - Rental orders (base rental + fees)
    - Asset dispatches (rental fees)
    - Bookings (deposits + final payments)
    - Functions (if they charge fees)
    - Invoices (payments received)
    """
    INCOME_SOURCE_CHOICES = [
        ('rental_order', 'Rental Order'),
        ('rental_order_fee', 'Rental Order Fee'),
        ('asset_dispatch', 'Asset Dispatch'),
        ('asset_dispatch_fee', 'Asset Dispatch Fee'),
        ('booking_deposit', 'Booking Deposit'),
        ('booking_payment', 'Booking Payment'),
        ('function_fee', 'Function Fee'),
        ('invoice_payment', 'Invoice Payment'),
        ('manual', 'Manual Entry'),
    ]
    
    PAYMENT_METHOD_CHOICES = [
        ('cash', 'Cash'),
        ('check', 'Check'),
        ('credit_card', 'Credit Card'),
        ('bank_transfer', 'Bank Transfer'),
        ('stripe', 'Stripe'),
        ('flutterwave', 'Flutterwave'),
        ('paypal', 'PayPal'),
        ('mtn_mobile_money', 'MTN Mobile Money'),
        ('airtel_money', 'Airtel Money'),
        ('other', 'Other'),
    ]
    
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='income_records')
    currency = models.CharField(
        max_length=3,
        choices=Company.CURRENCY_CHOICES,
        default='USD',
        help_text="Currency at time of income recording"
    )
    
    # Income source and linking
    income_source = models.CharField(max_length=30, choices=INCOME_SOURCE_CHOICES)
    
    # Links to source transactions (optional, for tracking)
    rental_order = models.ForeignKey(RentalOrder, on_delete=models.SET_NULL, null=True, blank=True, related_name='income_records')
    dispatch_log = models.ForeignKey(DispatchLog, on_delete=models.SET_NULL, null=True, blank=True, related_name='income_records')
    booking = models.ForeignKey(Booking, on_delete=models.SET_NULL, null=True, blank=True, related_name='income_records')
    function = models.ForeignKey(Function, on_delete=models.SET_NULL, null=True, blank=True, related_name='income_records')
    invoice = models.ForeignKey(RentalInvoice, on_delete=models.SET_NULL, null=True, blank=True, related_name='income_records')
    
    # Customer information
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name='income_payments')
    
    # Financial details
    amount = models.DecimalField(max_digits=10, decimal_places=2, help_text="Amount received")
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, default='cash')
    payment_date = models.DateTimeField(default=timezone.now, help_text="Date payment was received")
    
    # Breakdown (for rental orders)
    base_rental_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Base rental income")
    late_fee_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Late fee income")
    damage_fee_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Damage/replacement fee income")
    deposit_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Deposit income")
    other_fee_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Other fees")
    
    # Reference information
    reference_number = models.CharField(max_length=100, blank=True, help_text="Check number, transaction ID, etc.")
    description = models.TextField(blank=True, help_text="Description of this income")
    notes = models.TextField(blank=True, help_text="Internal notes")
    
    # Metadata
    recorded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='recorded_income')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-payment_date', '-created_at']
        indexes = [
            models.Index(fields=['company', 'payment_date']),
            models.Index(fields=['company', 'income_source']),
            models.Index(fields=['customer', 'payment_date']),
            models.Index(fields=['rental_order']),
            models.Index(fields=['booking']),
        ]
        verbose_name_plural = 'Income Records'
    
    def __str__(self):
        source = self.get_income_source_display()
        return f"{source} - ${self.amount} - {self.customer.name if self.customer else 'N/A'} ({self.payment_date.date()})"
    
    @property
    def total_amount(self):
        """Calculate total amount (should match amount field)"""
        return (
            self.base_rental_amount +
            self.late_fee_amount +
            self.damage_fee_amount +
            self.deposit_amount +
            self.other_fee_amount
        )
    
    def save(self, *args, **kwargs):
        """Auto-calculate amount if not explicitly set"""
        if not self.amount or self.amount == 0:
            self.amount = self.total_amount
        super().save(*args, **kwargs)


# --- EXPENSE TRACKING MODELS ---

class Expense(models.Model):
    """
    Track company expenses including:
    - Utilities (Electricity, Water, Internet, etc.)
    - Transport (Fuel, Vehicle maintenance, etc.)
    - Office Supplies
    - Rent/Mortgage
    - Insurance
    - Salaries
    - Other expenses
    """
    EXPENSE_CATEGORY_CHOICES = [
        ('utilities', 'Utilities'),
        ('utilities_electricity', 'Electricity'),
        ('utilities_water', 'Water'),
        ('utilities_internet', 'Internet'),
        ('utilities_phone', 'Phone'),
        ('utilities_other', 'Other Utilities'),
        ('transport', 'Transport'),
        ('transport_fuel', 'Fuel'),
        ('transport_maintenance', 'Vehicle Maintenance'),
        ('transport_insurance', 'Vehicle Insurance'),
        ('transport_other', 'Other Transport'),
        ('office_supplies', 'Office Supplies'),
        ('rent', 'Rent/Mortgage'),
        ('insurance', 'Insurance'),
        ('salaries', 'Salaries'),
        ('marketing', 'Marketing'),
        ('professional_services', 'Professional Services'),
        ('subscriptions', 'Subscriptions'),
        ('maintenance', 'Maintenance'),
        ('repairs', 'Repairs'),
        ('taxes', 'Taxes'),
        ('other', 'Other'),
    ]
    
    PAYMENT_METHOD_CHOICES = [
        ('cash', 'Cash'),
        ('check', 'Check'),
        ('credit_card', 'Credit Card'),
        ('bank_transfer', 'Bank Transfer'),
        ('debit_card', 'Debit Card'),
        ('other', 'Other'),
    ]
    
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='expenses')
    
    # Expense details
    expense_category = models.CharField(max_length=30, choices=EXPENSE_CATEGORY_CHOICES, default='other')
    amount = models.DecimalField(max_digits=10, decimal_places=2, help_text="Expense amount")
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, default='cash')
    expense_date = models.DateField(default=timezone.now, help_text="Date expense was incurred")
    
    # Vendor/Supplier information
    vendor_name = models.CharField(max_length=255, blank=True, help_text="Vendor or supplier name")
    invoice_number = models.CharField(max_length=100, blank=True, help_text="Invoice/Bill number")
    
    # Optional linking to assets/items for tracking (e.g., maintenance for specific asset)
    linked_asset = models.ForeignKey(
        'SerializedAsset',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='expenses',
        help_text="Link this expense to a specific asset (e.g., maintenance, repairs)"
    )
    linked_item = models.ForeignKey(
        'Item',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='expenses',
        help_text="Link this expense to a specific inventory item"
    )
    
    # Description and notes
    description = models.TextField(help_text="Description of the expense")
    notes = models.TextField(blank=True, help_text="Internal notes")
    
    # Reference information
    reference_number = models.CharField(max_length=100, blank=True, help_text="Check number, transaction ID, receipt number, etc.")
    
    # Recurring expense tracking
    is_recurring = models.BooleanField(default=False, help_text="Is this a recurring expense?")
    recurring_frequency = models.CharField(
        max_length=20,
        choices=[
            ('daily', 'Daily'),
            ('weekly', 'Weekly'),
            ('monthly', 'Monthly'),
            ('quarterly', 'Quarterly'),
            ('yearly', 'Yearly'),
        ],
        blank=True,
        null=True,
        help_text="How often does this expense recur?"
    )
    next_due_date = models.DateField(null=True, blank=True, help_text="Next due date for recurring expenses")
    
    # Metadata
    recorded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='recorded_expenses')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-expense_date', '-created_at']
        indexes = [
            models.Index(fields=['company', 'expense_date']),
            models.Index(fields=['company', 'expense_category']),
            models.Index(fields=['expense_category', 'expense_date']),
            models.Index(fields=['is_recurring', 'next_due_date']),
        ]
        verbose_name_plural = 'Expenses'
    
    def __str__(self):
        category = self.get_expense_category_display()
        return f"{category} - ${self.amount} - {self.vendor_name or 'N/A'} ({self.expense_date})"
    
    @property
    def category_group(self):
        """Get the main category group (e.g., 'utilities' from 'utilities_electricity')"""
        if '_' in self.expense_category:
            return self.expense_category.split('_')[0]
        return self.expense_category

# --- PAYROLL MODELS ---

class PayrollPeriod(models.Model):
    """
    Represents a payroll period (weekly, bi-weekly, monthly)
    Helps organize payroll payments and track payroll cycles
    """
    PERIOD_TYPE_CHOICES = [
        ('weekly', 'Weekly'),
        ('bi_weekly', 'Bi-Weekly'),
        ('monthly', 'Monthly'),
        ('custom', 'Custom'),
    ]
    
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='payroll_periods')
    period_type = models.CharField(max_length=20, choices=PERIOD_TYPE_CHOICES, default='monthly')
    period_name = models.CharField(max_length=255, help_text="e.g., 'November 2025' or 'Week 45 - 2025'")
    start_date = models.DateField(help_text="Start date of the payroll period")
    end_date = models.DateField(help_text="End date of the payroll period")
    pay_date = models.DateField(help_text="Date salaries should be paid")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    
    class Meta:
        ordering = ['-start_date', '-created_at']
        indexes = [
            models.Index(fields=['company', 'start_date']),
            models.Index(fields=['company', 'status']),
        ]
        unique_together = ['company', 'period_name', 'start_date']
    
    @property
    def total_payments(self):
        """Calculate total amount paid in this period"""
        return sum(payment.net_pay for payment in self.payments.all())
    
    @property
    def payment_count(self):
        """Count of payments in this period"""
        return self.payments.count()
    
    def __str__(self):
        return f"{self.period_name} ({self.get_period_type_display()})"

class PayrollPayment(models.Model):
    """
    Records individual salary payments to employees
    Automatically creates an Expense entry when marked as paid
    """
    PAYMENT_STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('paid', 'Paid'),
        ('cancelled', 'Cancelled'),
    ]
    
    PAYMENT_METHOD_CHOICES = [
        ('cash', 'Cash'),
        ('check', 'Check'),
        ('bank_transfer', 'Bank Transfer'),
        ('mobile_money', 'Mobile Money'),
        ('other', 'Other'),
    ]
    
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='payroll_payments')
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='payroll_payments')
    payroll_period = models.ForeignKey(
        PayrollPeriod,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='payments',
        help_text="Optional: Link to a payroll period"
    )
    
    # Payment details
    payment_date = models.DateField(default=timezone.now, help_text="Date salary was/will be paid")
    pay_period_start = models.DateField(null=True, blank=True, help_text="Start date of work period")
    pay_period_end = models.DateField(null=True, blank=True, help_text="End date of work period")
    
    # Pay calculation
    gross_pay = models.DecimalField(max_digits=10, decimal_places=2, help_text="Gross salary amount before deductions")
    
    # Deductions (optional)
    tax_deduction = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Tax deduction")
    other_deductions = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Other deductions (benefits, loans, etc.)")
    deduction_notes = models.TextField(blank=True, help_text="Notes about deductions")
    
    @property
    def total_deductions(self):
        """Calculate total deductions"""
        return self.tax_deduction + self.other_deductions
    
    @property
    def net_pay(self):
        """Calculate net pay (gross - deductions)"""
        return max(Decimal('0.00'), self.gross_pay - self.total_deductions)
    
    # Payment information
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, default='bank_transfer')
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    check_number = models.CharField(max_length=100, blank=True, help_text="Check number if paid by check")
    transaction_reference = models.CharField(max_length=100, blank=True, help_text="Transaction reference number")
    
    # Link to expense (created automatically when paid)
    expense = models.OneToOneField(
        Expense,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='payroll_payment',
        help_text="Automatically created expense entry when payment is marked as paid"
    )
    
    # Notes
    notes = models.TextField(blank=True, help_text="Internal notes about this payment")
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_payroll_payments')
    
    class Meta:
        ordering = ['-payment_date', '-created_at']
        indexes = [
            models.Index(fields=['company', 'payment_date']),
            models.Index(fields=['company', 'employee']),
            models.Index(fields=['company', 'payment_status']),
            models.Index(fields=['payroll_period']),
        ]
    
    def save(self, *args, **kwargs):
        """Automatically create expense entry when payment is marked as paid"""
        is_new = self.pk is None
        old_status = None
        
        if not is_new:
            try:
                old_instance = PayrollPayment.objects.get(pk=self.pk)
                old_status = old_instance.payment_status
            except PayrollPayment.DoesNotExist:
                pass
        
        super().save(*args, **kwargs)
        
        # Create expense entry if payment is marked as paid and expense doesn't exist
        if self.payment_status == 'paid' and not self.expense:
            from rentals.services import create_payroll_expense
            create_payroll_expense(self)
        elif self.payment_status != 'paid' and self.expense:
            # Delete expense if payment is no longer marked as paid
            expense = self.expense
            self.expense = None
            # Use update to avoid recursion
            PayrollPayment.objects.filter(pk=self.pk).update(expense=None)
            expense.delete()
    
    def __str__(self):
        return f"{self.employee.name} - ${self.net_pay} - {self.payment_date}"

# --- LEGACY MODELS (Old Transaction System) ---

class LegacyTransaction(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    """The old single-item transaction model."""
    item = models.ForeignKey(Item, on_delete=models.CASCADE)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    quantity_taken = models.PositiveIntegerField()
    checkout_date = models.DateTimeField(auto_now_add=True)
    expected_return_date = models.DateField()
    actual_return_date = models.DateField(blank=True, null=True)
    quantity_returned_total = models.PositiveIntegerField(blank=True, null=True)
    quantity_damaged = models.PositiveIntegerField(blank=True, null=True)
    rental_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    late_penalty_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    replacement_repair_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)

    class Meta:
        db_table = 'rentals_transaction' # Keep old table name

    def __str__(self):
        return f"LegacyTXN-{self.id}: {self.item.name} for {self.customer.name}"



class Assignment(models.Model):
    """Links Employees to legacy Transactions."""
    company = models.ForeignKey(Company, on_delete=models.CASCADE) # <-- ADD THIS LINE
    transaction = models.ForeignKey(LegacyTransaction, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE)
    hours_worked = models.DecimalField(max_digits=5, decimal_places=2)

    def __str__(self):
        return f"{self.employee.name} assigned to LegacyTXN-{self.transaction.id}"
    
class UserProfile(models.Model):
    # --- Fields MUST be indented ---
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    company = models.ForeignKey(Company, on_delete=models.CASCADE, null=True, blank=True)
    email_verified = models.BooleanField(default=False)

    # --- __str__ method MUST be indented ---
    def __str__(self):
        # --- return statement MUST be indented further ---
        return f"{self.user.username}'s Profile"

class HelpCategory(models.Model):
    """Categories for help articles (e.g., Getting Started, Inventory, Billing)"""
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=50, help_text="CSS class for the icon", default="fa-book")
    order = models.PositiveIntegerField(default=0, help_text="Order in which category appears")

    class Meta:
        verbose_name_plural = "Help categories"
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

class HelpArticle(models.Model):
    """Individual help articles/documentation pages"""
    category = models.ForeignKey(HelpCategory, on_delete=models.CASCADE, related_name='articles')
    title = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    content = models.TextField(help_text="Article content in Markdown format")
    is_published = models.BooleanField(default=False)
    is_featured = models.BooleanField(default=False, help_text="Featured articles appear on the help center homepage")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    related_articles = models.ManyToManyField('self', blank=True, symmetrical=False)
    keywords = models.CharField(max_length=255, blank=True, help_text="Comma-separated keywords for search")

    class Meta:
        ordering = ['-is_featured', 'title']

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('help-article', kwargs={'category_slug': self.category.slug, 'article_slug': self.slug})

class FAQ(models.Model):
    """Frequently Asked Questions"""
    category = models.ForeignKey(HelpCategory, on_delete=models.CASCADE, related_name='faqs')
    question = models.CharField(max_length=255)
    answer = models.TextField()
    is_published = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0, help_text="Order in which FAQ appears")

    class Meta:
        ordering = ['order', 'question']
        verbose_name = "FAQ"
        verbose_name_plural = "FAQs"

    def __str__(self):
        return self.question

class EmailVerificationToken(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    token = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    def save(self, *args, **kwargs):
        if not self.token:
            self.token = get_random_string(64)
        if not self.expires_at:
            self.expires_at = timezone.now() + timezone.timedelta(days=7)
        return super().save(*args, **kwargs)

    def is_valid(self):
        return timezone.now() <= self.expires_at

    def __str__(self):
        return f"Verification token for {self.user.email}"

# --- These signal functions MUST NOT be indented (start at column 1) ---
@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    # --- Code inside the function MUST be indented ---
    if created:
        UserProfile.objects.create(user=instance)

@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    # --- Code inside the function MUST be indented ---
    try:
        # --- Code inside try MUST be indented further ---
        instance.profile.save()
    except UserProfile.DoesNotExist:
        # --- Code inside except MUST be indented further ---
        UserProfile.objects.create(user=instance)

        