{
    "name": "Car Rental Managment",
    "summary": "Manage car rentals, contracts, maintenance, and payments",
    "description": """
        Long description of module's purpose
    """,
    "author": "My Company",
    "website": "https://www.yourcompany.com",
    # Categories can be used to filter modules in modules listing
    # Check https://github.com/odoo/odoo/blob/15.0/odoo/addons/base/data/ir_module_category_data.xml
    # for the full list
    "category": "Services",
    "version": "17.0.1.0.0",
    # any module necessary for this one to work correctly
    "depends": ["base", "contacts", "mail"],
    # always loaded
    "data": [
        # 'security/ir.model.access.csv',
        "security/ir.model.access.csv",
        # "data/car_sequence.xml",
        "data/contract_sequence.xml",
        "data/payment_sequence.xml",
        # "data/maintenance_sequence.xml",
        # "views/res_partner_views.xml",
        # "views/car_views.xml",
        "views/contract_views.xml",
        "wizard/cancillation_wizard.xml",
        "wizard/retrun_wizard.xml",
        # "views/maintenance_views.xml",
        # "views/payment_views.xml",
        # "views/payment_method_views.xml",
        "views/menu.xml",
        # "reports/contract_report.xml",
        # 'views/templates.xml',
    ],
    # only loaded in demonstration mode
    "demo": [
        "demo/demo.xml",
    ],
    "installable": True,
    "application": True,
}
