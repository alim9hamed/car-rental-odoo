{
    "name": "Car Rental Managment",
    "summary": "Manage car rentals, contracts, maintenance, and payments",
    "description": """
        Car Rental Management System

        This module provides a complete solution for managing car rental
        operations within Odoo.

        Key Features:
        - Manage vehicles and their information.
        - Manage customers and customer documents.
        - Create and manage rental contracts.
        - Allocate vehicles to rental contracts.
        - Track vehicle availability and rental history.
        - Manage vehicle maintenance and service records.
        - Handle rental payments and payment methods.
        - Manage security groups and access permissions.
        - Support vehicle replacement during rental operations.

        The module helps streamline rental workflows, improve vehicle
        tracking, and simplify the management of customers, contracts,
        payments, and maintenance activities.
    """,
    "author": "ARABIA",
    # 'website': "https://www.yourcompany.com",
    # Categories can be used to filter modules in modules listing
    # Check https://github.com/odoo/odoo/blob/15.0/odoo/addons/base/data/ir_module_category_data.xml
    # for the full list
    "category": "Services",
    "version": "17.0.1.0.0",
    # any module necessary for this one to work correctly
    "depends": ["base", "contacts", "fleet", "mail", "website", "base_automation"],
    # always loaded
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/car_sequence.xml",
        "data/contract_sequence.xml",
        "data/payment_sequence.xml",
        "data/maintenance_sequence.xml",
        "data/rental_request_sequence.xml",
        "data/rental_request_mail_templates.xml",
        "data/vehicle_state_cron.xml",
        "data/paperformat.xml",
        "views/contract_views.xml",
        "views/contract_allocation_views.xml",
        "views/payment_method_views.xml",
        "views/payment_views.xml",
        "views/car_views.xml",
        "views/vehicle_history_views.xml",
        "wizard/swap_wizard.xml",
        "wizard/cancillation_wizard.xml",
        "wizard/retrun_wizard.xml",
        "views/res_partner_views.xml",
        "views/maintenance_views.xml",
        "views/portal_templates.xml",
        "views/maintenance_portal_templates.xml",
        "views/contract_portal_templates.xml",
        "views/payment_portal_templates.xml",
        "views/management_portal_templates.xml",
        "wizard/replacement_wizard.xml",
        "wizard/reject_request_wizard.xml",
        "views/menu.xml",
        "views/customer_document_views.xml",
        "views/rental_request_views.xml",
        "views/website/vehicle_listing_templates.xml",
        "views/website/vehicle_detail_templates.xml",
        "views/website/rental_request_templates.xml",
        "views/website/navbar_templates.xml",
        "views/website/homepage_templates.xml",
        "views/website/footer_templates.xml",
        "reports/vehicle_reports_template.xml",
        "reports/contract_reports_template.xml",
        "reports/customer_reports_template.xml",
        "reports/maintenance_reports_template.xml",
        "reports/payment_reports_template.xml",
        "reports/report_actions.xml",
    ],
    # only loaded in demonstration mode
    "demo": [
        "demo/demo.xml",
    ],
    "installable": True,
    "application": True,
}
