# rentals/urls.py
from django.urls import path
from django.contrib.sitemaps.views import sitemap
from django.http import HttpResponse
from .sitemaps import PublicCatalogSitemap, PublicItemSitemap, PublicBookingSitemap
from .views.public_views import (
    landing_page_view,
    contact_view,
    terms_view,
    privacy_view,
    public_mobile_money_payment_view,
)
from .views.help_views import (
    help_center_view,
    help_category_view,
    help_article_view,
    faq_list_view,
    help_search_view,
)
from .views.setup_views import (
    setup_checklist_view,
    mark_task_complete_view,
    setup_task_detail_view,
)
from .views.tutorial_views import (
    get_tutorial_step,
    mark_step_complete,
    skip_tutorial,
    restart_tutorial,
)
from .views.admin_views import (
    admin_dashboard_view,
    subscription_list_view,
    subscription_detail_view,
    revenue_report_view,
    manage_plans_view,
    manage_users_view,
    edit_user_view,
    deactivate_user_view,
    activate_user_view,
)
from .views.status_views import (
    status_page_view,
    incident_history_view,
    maintenance_history_view,
)
from .views.system_admin_views import (
    system_dashboard_view,
    manage_components_view,
    manage_incidents_view,
    manage_maintenance_view,
    system_metrics_view,
)
from .views.auth_views import SignUpView
from .views.subscription_views import (
    subscription_plans_view,
    create_checkout_session_view,
    subscription_success_view,
    subscription_cancel_view,
    subscription_management_view,
    create_portal_session_view,
    stripe_webhook_view,
)
from .views.company_settings_views import (
    company_settings_view,
)
from .views import (
    # Core Views
    home_dashboard_view,
    create_company_view,
    select_plan_view,
    import_customers_view,
    manage_roles_view,
    edit_role_permissions_view,
    delete_role_view,
    manage_users_view, 
    edit_user_roles_view,
    manage_company_users_view,
    add_company_user_view,
    user_profile_view,
    verify_email,
    resend_verification,
    
    # Function Views
    function_list_view,
    function_detail_view,
    function_create_view,
    function_edit_view,
    function_add_assignment_view,
    function_report_issue_view,
    function_add_item_view,
    function_remove_item_view,
    function_return_item_view,
    function_bulk_return_view,
    
    # Function Enhancement Views
    function_dispatch_items_view,
    function_add_expense_view,
    function_delete_expense_view,
    function_record_revenue_view,
    function_add_checklist_item_view,
    function_toggle_checklist_item_view,
    function_delete_checklist_item_view,
    function_completion_view,
    function_add_signature_view,
    function_template_list_view,
    function_template_create_view,
    function_template_detail_view,
    function_template_add_item_view,
    function_template_delete_item_view,
    function_create_from_template_view,

    # Rental Order Views (New System)
    rental_order_list_view,
    create_rental_order_view,
    add_items_to_order_view,
    generate_order_invoice_pdf,
    return_order_items_view,
    finalize_order_view,
    cancel_order_view,
    edit_order_item_quantity_view,
    remove_order_item_view,
    
    # Booking Views
    booking_list_view,
    create_booking_view,
    booking_detail_view,
    add_booking_line_item_view,
    remove_booking_line_item_view,
    convert_booking_view,
    cancel_booking_view,
    mark_deposit_paid_view,
    
    # Invoice Management Views
    invoice_list_view,
    invoice_detail_view,
    view_invoice_pdf,
    invoice_print_view,
    
    # Income Management Views
    income_dashboard_view,
    income_list_view,
    record_income_view,
    income_detail_view,
    
    # Expense Management Views
    expense_dashboard_view,
    expense_list_view,
    add_expense_view,
    edit_expense_view,
    expense_detail_view,
    delete_expense_view,
    
    # Payroll Management Views
    payroll_dashboard_view,
    payroll_list_view,
    add_payroll_payment_view,
    edit_payroll_payment_view,
    payroll_detail_view,
    delete_payroll_payment_view,
    
    # Financial Overview
    financial_overview_view,
    
    # Audit Log Views
    audit_log_list_view,
    audit_log_detail_view,
    audit_log_for_object_view,
    
    # Notification Views
    notification_list_view,
    notification_detail_view,
    mark_notification_read_view,
    mark_all_read_view,
    notification_count_view,
    notification_preferences_view,
    recent_notifications_view,
    
    # Search Views
    global_search_view,
    quick_search_view,
    save_filter_view,
    delete_filter_view,
    apply_filter_view,
    
    # Public Views
    public_catalog_view,
    public_item_detail_view,
    public_booking_view,
    public_booking_confirmation_view,
    public_booking_payment_view,
    public_payment_success_view,
    public_payment_cancel_view,
    public_availability_api,
    add_to_cart_view,
    remove_from_cart_view,
    update_cart_item_view,
    cart_view,
    clear_cart_view,
    get_cart_count_view,

    # Item (Inventory) Views
    item_list_view,
    add_item_view,
    edit_item_view,
    delete_item_view,
    add_item_stock_view,
    import_items_view,
    export_items_view,

    # Serialized Asset Views
    serialized_asset_list_view,
    add_asset_view,
    edit_asset_view,
    serialized_asset_detail_view,
    dispatch_asset_view,       # Handles both customer/site dispatch internally
    return_asset_view,         # Handles return logic
    mark_asset_available_view,
    bulk_dispatch_view,
    bulk_site_return_view,
    import_assets_view,
    generate_dispatch_invoice_pdf,
   

    # Consumable Views
    consumable_list_view,
    issue_consumable_view,
    add_stock_view,
    add_consumable_view,
    edit_consumable_view,
    delete_consumable_view,
    import_consumables_view,

    # Customer Views
    customer_list_view,
    export_customers_view,
    add_customer_view,
    edit_customer_view,
    delete_customer_view,
    customer_detail_view,

    # Employee Views
    employee_list_view,
    add_employee_view,
    edit_employee_view,
    delete_employee_view,
    import_employees_view,
    assign_employee_site_view,

    # Alert & Reconciliation Views
    alerts_list_view,
    resolve_alert_view,
    reconciliation_list_view,
    reconcile_issue_view,
    reconcile_dispatch_view,

    # Site Views
    site_list_view,
    add_site_view,
    edit_site_view,
    delete_site_view,

    # Report Views
    site_report_view,
    reporting_dashboard_view,

    # Legacy / API Views (Keep if still needed, comment out/remove otherwise)
    # transaction_detail_view, # Legacy detail
    # process_return_view, # Legacy return form
    # item_return_view, # Legacy return API
    # get_transaction_cost_view, # Legacy cost API
    # generate_invoice_pdf, # Legacy invoice API
    # bulk_return_view, # Legacy bulk customer return
)

# Define URL patterns
urlpatterns = [
    # Public Pages
    path('', landing_page_view, name='landing-page'),
    path('contact/', contact_view, name='contact'),
    path('terms/', terms_view, name='terms'),
    path('privacy/', privacy_view, name='privacy'),

    # Help Center
    path('help/', help_center_view, name='help-center'),
    path('help/search/', help_search_view, name='help-search'),
    path('help/faq/', faq_list_view, name='faq-list'),
    path('help/<slug:category_slug>/', help_category_view, name='help-category'),
    path('help/<slug:category_slug>/<slug:article_slug>/', help_article_view, name='help-article'),

    # Setup Checklist
    path('setup/', setup_checklist_view, name='setup-checklist'),
    path('setup/task/<int:task_id>/', setup_task_detail_view, name='setup-task-detail'),
    path('setup/task/<int:task_id>/complete/', mark_task_complete_view, name='mark-task-complete'),

    # Tutorial
    path('tutorial/step/', get_tutorial_step, name='get-tutorial-step'),
    path('tutorial/step/<int:step_id>/complete/', mark_step_complete, name='mark-tutorial-step-complete'),
    path('tutorial/skip/', skip_tutorial, name='skip-tutorial'),
    path('tutorial/restart/', restart_tutorial, name='restart-tutorial'),

    # Admin - Users
    path('admin/users/', manage_users_view, name='manage-users'),
    path('admin/users/<int:user_id>/edit/', edit_user_view, name='edit-user'),
    path('admin/users/<int:user_id>/deactivate/', deactivate_user_view, name='deactivate-user'),
    path('admin/users/<int:user_id>/activate/', activate_user_view, name='activate-user'),

    # Admin - Subscriptions
    path('admin/dashboard/', admin_dashboard_view, name='admin-dashboard'),
    path('admin/subscriptions/', subscription_list_view, name='subscription-list'),
    path('admin/subscriptions/<int:subscription_id>/', subscription_detail_view, name='subscription-detail'),
    path('admin/revenue/', revenue_report_view, name='revenue-report'),
    path('admin/plans/', manage_plans_view, name='manage-plans'),

    # Admin - System Management
    path('admin/system/', system_dashboard_view, name='system-dashboard'),
    path('admin/system/components/', manage_components_view, name='manage-components'),
    path('admin/system/incidents/', manage_incidents_view, name='manage-incidents'),
    path('admin/system/maintenance/', manage_maintenance_view, name='manage-maintenance'),
    path('admin/system/metrics/', system_metrics_view, name='system-metrics'),

    # System Status
    path('status/', status_page_view, name='system-status'),
    path('status/incidents/', incident_history_view, name='incident-history'),
    path('status/maintenance/', maintenance_history_view, name='maintenance-history'),

    # Authentication
    path('accounts/signup/', SignUpView.as_view(), name='signup'),
    path('verify-email/<str:token>/', verify_email, name='verify-email'),
    path('resend-verification/', resend_verification, name='resend-verification'),
    path('company/create/', create_company_view, name='create-company'),
    path('dashboard/', home_dashboard_view, name='home-dashboard'),
    path('company/select-plan/', select_plan_view, name='select-plan'),
    path('profile/', user_profile_view, name='user-profile'),
    path('company/settings/', company_settings_view, name='company-settings'),
   

    # Rental Orders (New System)
    path('orders/', rental_order_list_view, name='order-list'),
    path('orders/create/', create_rental_order_view, name='create-rental-order'),
    path('orders/<str:order_id>/add-items/', add_items_to_order_view, name='add-items-to-order'),
    path('orders/<str:order_id>/invoice/', generate_order_invoice_pdf, name='order-invoice'),
    path('orders/<str:order_id>/finalize/', finalize_order_view, name='finalize-order'),
    path('orders/<str:order_id>/cancel/', cancel_order_view, name='cancel-order'),
    path('orders/<str:order_id>/return/', return_order_items_view, name='return-order-items'),
    path('orders/<str:order_id>/items/<int:item_id>/edit-quantity/', edit_order_item_quantity_view, name='edit-order-item-quantity'),
    path('orders/<str:order_id>/items/<int:item_id>/remove/', remove_order_item_view, name='remove-order-item'),
    
    # Booking Views
    path('bookings/', booking_list_view, name='booking-list'),
    path('bookings/create/', create_booking_view, name='create-booking'),
    path('bookings/<int:booking_id>/', booking_detail_view, name='booking-detail'),
    path('bookings/<int:booking_id>/add-item/', add_booking_line_item_view, name='add-booking-line-item'),
    path('bookings/<int:booking_id>/remove-item/<int:line_item_id>/', remove_booking_line_item_view, name='remove-booking-line-item'),
    path('bookings/<int:booking_id>/convert/', convert_booking_view, name='convert-booking'),
    path('bookings/<int:booking_id>/cancel/', cancel_booking_view, name='cancel-booking'),
    path('bookings/<int:booking_id>/mark-deposit-paid/', mark_deposit_paid_view, name='mark-deposit-paid'),
    
    # Invoice Management
    path('invoices/', invoice_list_view, name='invoice-list'),
    path('invoices/<int:invoice_id>/', invoice_detail_view, name='invoice-detail'),
    path('invoices/<int:invoice_id>/pdf/', view_invoice_pdf, name='view-invoice-pdf'),
    path('invoices/<int:invoice_id>/print/', invoice_print_view, name='invoice-print'),

    # Income Management
    path('income/', income_dashboard_view, name='income-dashboard'),
    path('income/list/', income_list_view, name='income-list'),
    path('income/record/', record_income_view, name='record-income'),
    path('income/<int:income_id>/', income_detail_view, name='income-detail'),

    # Expense Management
    path('expenses/', expense_dashboard_view, name='expense-dashboard'),
    path('expenses/list/', expense_list_view, name='expense-list'),
    path('expenses/add/', add_expense_view, name='add-expense'),
    path('expenses/<int:expense_id>/', expense_detail_view, name='expense-detail'),
    path('expenses/<int:expense_id>/edit/', edit_expense_view, name='edit-expense'),
    path('expenses/<int:expense_id>/delete/', delete_expense_view, name='delete-expense'),

    # Payroll
    path('payroll/', payroll_dashboard_view, name='payroll-dashboard'),
    path('payroll/list/', payroll_list_view, name='payroll-list'),
    path('payroll/add/', add_payroll_payment_view, name='add-payroll-payment'),
    path('payroll/<int:payment_id>/', payroll_detail_view, name='payroll-detail'),
    path('payroll/<int:payment_id>/edit/', edit_payroll_payment_view, name='edit-payroll-payment'),
    path('payroll/<int:payment_id>/delete/', delete_payroll_payment_view, name='delete-payroll-payment'),

    # Financial Overview (Income vs Expenses - Profit/Loss)
    path('financial/', financial_overview_view, name='financial-overview'),

    # Item (Inventory)
    path('items/', item_list_view, name='item-list'),
    path('items/add/', add_item_view, name='add-item'),
    path('items/<int:item_id>/edit/', edit_item_view, name='edit-item'),
    path('items/<int:item_id>/delete/', delete_item_view, name='delete-item'),
    path('items/<int:item_id>/add-stock/', add_item_stock_view, name='add-item-stock'),
    path('items/import/', import_items_view, name='import-items'),
    path('items/export/', export_items_view, name='export-items'),

    # Serialized Assets
    path('assets/', serialized_asset_list_view, name='asset-list'),
    path('assets/add/', add_asset_view, name='add-asset'),
    path('assets/<int:asset_id>/edit/', edit_asset_view, name='edit-asset'),
    path('assets/<int:asset_id>/', serialized_asset_detail_view, name='asset-detail'),
    path('assets/<int:asset_id>/dispatch/', dispatch_asset_view, name='asset-dispatch'), # Single view handles both types
    path('assets/<int:asset_id>/return/', return_asset_view, name='asset-return'),
    path('assets/<int:asset_id>/available/', mark_asset_available_view, name='asset-available'),
    path('dispatch/bulk/', bulk_dispatch_view, name='bulk-dispatch'), # Single view handles both types
    path('return/site/bulk/', bulk_site_return_view, name='bulk-site-return'),
    path('assets/import/', import_assets_view, name='import-assets'),
    path('dispatch/invoice/', generate_dispatch_invoice_pdf, name='generate-dispatch-invoice'),
 
    # Consumables
    path('consumables/', consumable_list_view, name='consumable-list'),
    path('consumables/issue/', issue_consumable_view, name='issue-consumable'),
    path('consumables/<int:consumable_id>/add-stock/', add_stock_view, name='add-stock'), # Note: Different from item add-stock url
    path('consumables/add/', add_consumable_view, name='add-consumable'),
    path('consumables/<int:consumable_id>/edit/', edit_consumable_view, name='edit-consumable'),
    path('consumables/<int:consumable_id>/delete/', delete_consumable_view, name='delete-consumable'),
    path('consumables/import/', import_consumables_view, name='import-consumables'),

    # Customers
    path('customers/', customer_list_view, name='customer-list'),
    path('customers/export/', export_customers_view, name='export-customers'),
    path('customers/import/', import_customers_view, name='import-customers'),
    path('customers/add/', add_customer_view, name='add-customer'),
    path('customers/<int:customer_id>/edit/', edit_customer_view, name='edit-customer'),
    path('customers/<int:customer_id>/delete/', delete_customer_view, name='delete-customer'),
    path('customer/<int:customer_id>/', customer_detail_view, name='customer-detail'), # Keep singular for detail view

    # Employees
    path('employees/', employee_list_view, name='employee-list'),
    path('employees/add/', add_employee_view, name='add-employee'),
    path('employees/<int:employee_id>/edit/', edit_employee_view, name='edit-employee'),
    path('employees/<int:employee_id>/delete/', delete_employee_view, name='delete-employee'),
    path('employees/import/', import_employees_view, name='import-employees'),
    path('employees/assign-site/', assign_employee_site_view, name='assign-employee-site'),

    # Alerts & Reconciliations
    path('alerts/', alerts_list_view, name='alerts-list'),
    path('alerts/<int:alert_id>/resolve/', resolve_alert_view, name='resolve-alert'),
    path('reconciliations/', reconciliation_list_view, name='reconciliation-list'),
    path('reconcile/', reconcile_issue_view, name='reconcile-issue'), # POST action, maybe better under customer/order?
    path('reconcile-dispatch/', reconcile_dispatch_view, name='reconcile-dispatch'), # POST action for serialized asset dispatch reconciliation

    # Sites
    path('sites/', site_list_view, name='site-list'),
    path('sites/add/', add_site_view, name='add-site'),
    path('sites/<int:site_id>/edit/', edit_site_view, name='edit-site'),
    path('sites/<int:site_id>/delete/', delete_site_view, name='delete-site'),

    # Functions
    path('functions/', function_list_view, name='function-list'),
    path('functions/create/', function_create_view, name='function-create'),
    path('functions/<int:function_id>/', function_detail_view, name='function-detail'),
    path('functions/<int:function_id>/edit/', function_edit_view, name='function-edit'),
    path('functions/<int:function_id>/assignments/add/', function_add_assignment_view, name='function-add-assignment'),
    path('functions/<int:function_id>/issues/report/', function_report_issue_view, name='function-report-issue'),
    path('functions/<int:function_id>/add-item/', function_add_item_view, name='function-add-item'),
    path('functions/<int:function_id>/remove-item/<int:assignment_id>/', function_remove_item_view, name='function-remove-item'),
    path('functions/<int:function_id>/return-item/<int:assignment_id>/', function_return_item_view, name='function-return-item'),
    path('functions/<int:function_id>/bulk-return/', function_bulk_return_view, name='function-bulk-return'),
    
    # Function Enhancement URLs
    path('functions/<int:function_id>/dispatch/', function_dispatch_items_view, name='function-dispatch-items'),
    path('functions/<int:function_id>/expenses/add/', function_add_expense_view, name='function-add-expense'),
    path('functions/<int:function_id>/expenses/<int:expense_id>/delete/', function_delete_expense_view, name='function-delete-expense'),
    path('functions/<int:function_id>/revenue/record/', function_record_revenue_view, name='function-record-revenue'),
    path('functions/<int:function_id>/checklist/add/', function_add_checklist_item_view, name='function-add-checklist-item'),
    path('functions/<int:function_id>/checklist/<int:checklist_id>/toggle/', function_toggle_checklist_item_view, name='function-toggle-checklist-item'),
    path('functions/<int:function_id>/checklist/<int:checklist_id>/delete/', function_delete_checklist_item_view, name='function-delete-checklist-item'),
    path('functions/<int:function_id>/completion/', function_completion_view, name='function-completion'),
    path('functions/<int:function_id>/signature/add/', function_add_signature_view, name='function-add-signature'),
    
    # Function Templates
    path('functions/templates/', function_template_list_view, name='function-template-list'),
    path('functions/templates/create/', function_template_create_view, name='function-template-create'),
    path('functions/templates/<int:template_id>/', function_template_detail_view, name='function-template-detail'),
    path('functions/templates/<int:template_id>/add-item/', function_template_add_item_view, name='function-template-add-item'),
    path('functions/templates/<int:template_id>/delete-item/<int:item_id>/', function_template_delete_item_view, name='function-template-delete-item'),
    path('functions/templates/<int:template_id>/create-function/', function_create_from_template_view, name='function-create-from-template'),

    # Reports
    path('reports/site-activity/', site_report_view, name='site-report'),
    path('reports/', reporting_dashboard_view, name='reporting-dashboard'),
    
    # Audit Logs
    path('audit-logs/', audit_log_list_view, name='audit-log-list'),
    path('audit-logs/<int:audit_log_id>/', audit_log_detail_view, name='audit-log-detail'),
    path('audit-logs/object/<str:model_name>/<int:object_id>/', audit_log_for_object_view, name='audit-log-for-object'),
    
    # Notifications
    path('notifications/', notification_list_view, name='notification-list'),
    path('notifications/<int:notification_id>/', notification_detail_view, name='notification-detail'),
    path('notifications/<int:notification_id>/mark-read/', mark_notification_read_view, name='mark-notification-read'),
    path('notifications/mark-all-read/', mark_all_read_view, name='mark-all-read'),
    path('notifications/count/', notification_count_view, name='notification-count'),
    path('notifications/recent/', recent_notifications_view, name='recent-notifications'),
    path('settings/notifications/', notification_preferences_view, name='notification-preferences'),
    
    # Global Search
    path('search/', global_search_view, name='global-search'),
    path('api/search/quick/', quick_search_view, name='quick-search'),
    path('api/filters/save/', save_filter_view, name='save-filter'),
    path('api/filters/<int:filter_id>/delete/', delete_filter_view, name='delete-filter'),
    path('filters/<int:filter_id>/apply/', apply_filter_view, name='apply-filter'),
    
    # Public Booking Pages (no authentication required)
    path('public/<slug:company_slug>/', public_catalog_view, name='public-catalog'),
    path('public/<slug:company_slug>/item/<int:item_id>/', public_item_detail_view, name='public-item-detail'),
    path('public/<slug:company_slug>/book/', public_booking_view, name='public-booking'),
    path('public/<slug:company_slug>/booking/<int:booking_id>/confirm/', public_booking_confirmation_view, name='public-booking-confirmation'),
    path('public/<slug:company_slug>/booking/<int:booking_id>/payment/', public_booking_payment_view, name='public-booking-payment'),
    path('public/<slug:company_slug>/booking/payment/', public_booking_payment_view, name='public-booking-payment-no-id'),
    path('public/<slug:company_slug>/booking/<int:booking_id>/mobile-money/', public_mobile_money_payment_view, name='public-mobile-money-payment'),
    path('public/<slug:company_slug>/booking/payment/success/', public_payment_success_view, name='public-payment-success'),
    path('public/<slug:company_slug>/booking/payment/cancel/', public_payment_cancel_view, name='public-payment-cancel'),
    path('public/<slug:company_slug>/api/availability/', public_availability_api, name='public-availability-api'),
    
    # Cart URLs
    path('public/<slug:company_slug>/cart/', cart_view, name='public-cart'),
    path('public/<slug:company_slug>/cart/add/', add_to_cart_view, name='public-cart-add'),
    path('public/<slug:company_slug>/cart/remove/', remove_from_cart_view, name='public-cart-remove'),
    path('public/<slug:company_slug>/cart/update/', update_cart_item_view, name='public-cart-update'),
    path('public/<slug:company_slug>/cart/clear/', clear_cart_view, name='public-cart-clear'),
    path('public/<slug:company_slug>/cart/count/', get_cart_count_view, name='public-cart-count'),
    
    # SEO: Sitemap and robots.txt
    path('sitemap.xml', sitemap, {
        'sitemaps': {
            'catalog': PublicCatalogSitemap,
            'items': PublicItemSitemap,
            'booking': PublicBookingSitemap,
        }
    }, name='django.contrib.sitemaps.views.sitemap'),
    path('robots.txt', lambda request: HttpResponse(
        "User-agent: *\n"
        "Allow: /public/\n"
        "Disallow: /admin/\n"
        "Disallow: /accounts/\n"
        "Disallow: /api/\n"
        "Sitemap: {scheme}://{host}/sitemap.xml\n".format(
            scheme=request.scheme,
            host=request.get_host()
        ),
        content_type="text/plain"
    ), name='robots.txt'),

     #Users and Roles
     path('settings/roles/', manage_roles_view, name='manage-roles'),
     path('settings/roles/<int:group_id>/edit/', edit_role_permissions_view, name='edit-role-permissions'),
     path('settings/roles/<int:role_id>/delete/', delete_role_view, name='delete-role'),
     path('settings/users/', manage_users_view, name='manage-users'),
     path('settings/users/<int:user_id>/roles/', edit_user_roles_view, name='edit-user-roles'),
     path('company/users/', manage_company_users_view, name='manage-company-users'),
     path('company/users/add/', add_company_user_view, name='add-company-user'),

    # Subscription Routes
    path('subscription/plans/', subscription_plans_view, name='subscription-plans'),
    path('subscription/create-checkout/<int:plan_id>/', create_checkout_session_view, name='create-checkout-session'),
    path('subscription/success/', subscription_success_view, name='subscription-success'),
    path('subscription/cancel/', subscription_cancel_view, name='subscription-cancel'),
    path('subscription/manage/', subscription_management_view, name='subscription-management'),
    path('subscription/create-portal-session/', create_portal_session_view, name='create-portal-session'),
    path('webhook/stripe/', stripe_webhook_view, name='stripe-webhook'),

    # Legacy / API Routes (Keep if needed, ensure views are imported if uncommented)
    # path('transaction/<int:transaction_id>/', transaction_detail_view, name='transaction-detail'),
    # path('transaction/<int:transaction_id>/return/', process_return_view, name='process-return'),
    # path('api/transactions/<int:transaction_id>/return/', item_return_view, name='item-return-api'), # Renamed for clarity
    # path('api/transactions/<int:transaction_id>/costs/', get_transaction_cost_view, name='transaction-costs-api'), # Renamed
    # path('api/transactions/<int:transaction_id>/invoice/', generate_invoice_pdf, name='transaction-invoice-api'), # Renamed
    # path('return/bulk/', bulk_return_view, name='bulk-customer-return'), # Renamed for clarity
]