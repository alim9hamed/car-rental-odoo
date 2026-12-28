{
    'name': "Car Rental Managment",

    'summary': "Manage car rentals, contracts, maintenance, and payments",

    'description': """
        Long description of module's purpose
    """,

    'author': "ARABIA",
    # 'website': "https://www.yourcompany.com",

    # Categories can be used to filter modules in modules listing
    # Check https://github.com/odoo/odoo/blob/15.0/odoo/addons/base/data/ir_module_category_data.xml
    # for the full list
    'category': 'Services',
    'version': '17.0.1.0.0',

    # any module necessary for this one to work correctly
    'depends': ['base','contacts','fleet','mail'],

    # always loaded
    'data': [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/car_sequence.xml",
        "data/contract_sequence.xml",
        'data/payment_sequence.xml',
        "data/maintenance_sequence.xml",
        "data/vehicle_state_cron.xml",
        "views/contract_views.xml",
        "views/contract_allocation_views.xml",
        "views/payment_method_views.xml",
        "views/payment_views.xml",
        "views/deposit_deduction_views.xml",
        "views/deposit_settlement_views.xml",
        "views/car_views.xml",
        "views/vehicle_history_views.xml",
        "wizard/swap_wizard.xml",
        "views/res_partner_views.xml",
        "views/customer_document_views.xml",
        "views/maintenance_views.xml",
        "views/menu.xml",
        # "views/payment_views.xml",
        # "views/payment_method_views.xml",
        "reports/vehicle_reports_template.xml",
        "reports/contract_reports_template.xml",
        "reports/customer_reports_template.xml",
        "reports/maintenance_reports_template.xml",
        "reports/payment_reports_template.xml",
        "reports/deposit_reports_template.xml",
        "reports/report_actions.xml",
        # 'views/templates.xml',
    ],
    # only loaded in demonstration mode
    'demo': [
        'demo/demo.xml',
    ],
    "installable": True,
    "application": True,
}

