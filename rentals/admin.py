# rentals/admin.py
from django.contrib import admin
from .models import (
    Customer, Item, Employee, Assignment, SerializedAsset,
    DispatchLog, Alert, Reconciliation, Site, Consumable,
    ConsumableLog, LegacyTransaction, RentalOrder, RentalLineItem,
    Company, UserProfile, SubscriptionPlan, AuditLog, Notification,
    NotificationPreference, SavedFilter
)



# --- Register other models (make sure Assignment is NOT registered separately) ---
admin.site.register(UserProfile)
@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'phone', 'is_active', 'public_bookings_enabled')
    list_filter = ('is_active', 'public_bookings_enabled', 'currency')
    search_fields = ('name', 'email', 'phone')
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'email', 'phone', 'address', 'logo', 'currency', 'is_active')
        }),
               ('Public Booking Settings', {
                   'fields': ('public_slug', 'public_bookings_enabled', 'public_description',
                             'public_welcome_message', 'public_contact_email', 'public_contact_phone',
                             'public_rental_terms', 'require_deposit', 'deposit_percentage', 
                             'stripe_enabled', 'mobile_money_enabled', 'mtn_mobile_money_number', 'airtel_money_number',
                             'flutterwave_enabled', 'flutterwave_public_key', 'flutterwave_secret_key', 'flutterwave_encryption_key',
                             'paypal_enabled', 'paypal_client_id', 'paypal_secret', 'paypal_mode'),
                   'description': 'Configure settings for the public booking page. Enable Stripe or Mobile Money and require deposit to allow customers to pay deposits online.'
               }),
        ('Subscription', {
            'fields': ('plan', 'trial_ends_at')
        }),
    )
admin.site.register(Customer)
admin.site.register(Item)
admin.site.register(Employee)
# admin.site.register(Assignment) # Don't register Assignment separately
admin.site.register(SerializedAsset)
admin.site.register(DispatchLog)
admin.site.register(Alert)
admin.site.register(Reconciliation)
admin.site.register(Site)
admin.site.register(Consumable)
admin.site.register(ConsumableLog)
admin.site.register(LegacyTransaction)
admin.site.register(Assignment)
# Ensure RentalOrder uses its custom admin if you still have it
# admin.site.register(RentalOrder, RentalOrderAdmin) 
admin.site.register(RentalOrder) # Or register simply if you removed RentalOrderAdmin
admin.site.register(RentalLineItem)

admin.site.register(SubscriptionPlan)

# Register AuditLog with custom admin
@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'username', 'action', 'model_name', 'object_repr', 'company')
    list_filter = ('action', 'model_name', 'timestamp', 'company')
    search_fields = ('username', 'model_name', 'object_repr', 'additional_info')
    readonly_fields = ('timestamp', 'user', 'username', 'action', 'content_type', 'object_id', 
                       'model_name', 'object_repr', 'company', 'changes', 'additional_info', 
                       'ip_address', 'user_agent')
    date_hierarchy = 'timestamp'
    ordering = ('-timestamp',)
    
    def has_add_permission(self, request):
        return False  # Prevent manual creation of audit logs
    
    def has_change_permission(self, request, obj=None):
        return False  # Prevent modification of audit logs

# Register Notification models
@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'notification_type', 'priority', 'is_read', 'created_at')
    list_filter = ('notification_type', 'priority', 'is_read', 'created_at', 'company')
    search_fields = ('title', 'message', 'user__username')
    readonly_fields = ('created_at', 'read_at', 'email_sent_at')
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)

@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ('user', 'company', 'in_app_enabled', 'updated_at')
    list_filter = ('in_app_enabled', 'company')
    search_fields = ('user__username', 'user__email')

@admin.register(SavedFilter)
class SavedFilterAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'filter_type', 'is_default', 'updated_at')
    list_filter = ('filter_type', 'is_default', 'company')
    search_fields = ('name', 'user__username')
    readonly_fields = ('created_at', 'updated_at')