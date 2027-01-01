import base64
from odoo import api, models
from odoo.tools import file_open


class ResCompany(models.Model):
    _inherit = 'res.company'

    @api.model
    def _set_report_branding(self):
        # Replace "car_rental" with your module's folder name
        with file_open('car_rental/static/img/company_logo.png', 'rb') as f:
            logo = base64.b64encode(f.read())
        self.env.ref('base.main_company').write({
            'name': 'ARABIA',
            'logo': logo,
            'company_details': '<span style="display: none;">.</span>'
        })
