# Import all views here for backward compatibility
from .views import *  # Import all views from the main views.py file
try:
    from .subscription_views import (
        subscription_plans_view,
        create_checkout_session_view,
        subscription_success_view,
        subscription_cancel_view,
        subscription_management_view,
        create_portal_session_view,
        stripe_webhook_view,
    )
except ImportError:
    pass  # Subscription views not yet available

# Import booking views
from .booking_views import (
    booking_list_view,
    create_booking_view,
    booking_detail_view,
    add_booking_line_item_view,
    remove_booking_line_item_view,
    convert_booking_view,
    cancel_booking_view,
    mark_deposit_paid_view,
)

# Import income views
from .income_views import (
    income_dashboard_view,
    income_list_view,
    record_income_view,
    income_detail_view,
)

# Import expense views
from .expense_views import (
    expense_dashboard_view,
    expense_list_view,
    add_expense_view,
    edit_expense_view,
    expense_detail_view,
    delete_expense_view,
)

# Import financial views
from .financial_views import (
    financial_overview_view,
)

# Import payroll views
from .payroll_views import (
    payroll_dashboard_view,
    payroll_list_view,
    add_payroll_payment_view,
    edit_payroll_payment_view,
    payroll_detail_view,
    delete_payroll_payment_view,
)

# Import audit views
from .audit_views import (
    audit_log_list_view,
    audit_log_detail_view,
    audit_log_for_object_view,
)

# Import notification views
from .notification_views import (
    notification_list_view,
    notification_detail_view,
    mark_notification_read_view,
    mark_all_read_view,
    notification_count_view,
    notification_preferences_view,
    recent_notifications_view,
)

# Import search views
from .search_views import (
    global_search_view,
    quick_search_view,
    save_filter_view,
    delete_filter_view,
    apply_filter_view,
)

# Import public views
from .public_views import (
    public_catalog_view,
    public_item_detail_view,
    public_booking_view,
    public_booking_confirmation_view,
    public_booking_payment_view,
    public_mobile_money_payment_view,
    public_payment_success_view,
    public_payment_cancel_view,
    public_availability_api,
    add_to_cart_view,
    remove_from_cart_view,
    update_cart_item_view,
    cart_view,
    clear_cart_view,
    get_cart_count_view,
)

# Import company settings views
from .company_settings_views import (
    company_settings_view,
)

# Import function enhancement views
from .function_enhancement_views import (
    function_dispatch_items_view,
    function_add_expense_view,
    function_delete_expense_view,
    function_record_revenue_view,
    function_add_checklist_item_view,
    function_toggle_checklist_item_view,
    function_delete_checklist_item_view,
    function_completion_view,
    function_template_list_view,
    function_template_create_view,
    function_template_detail_view,
    function_template_add_item_view,
    function_template_delete_item_view,
    function_create_from_template_view,
    function_add_signature_view,
)