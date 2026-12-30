
from odoo import api, fields, models
from odoo.exceptions import AccessError


class ResPartner(models.Model):
    _inherit = 'res.partner'

    is_rental_customer = fields.Boolean(
        string='Rental Customer',
        default=False
    )
    agent_id = fields.Many2one(
        'res.users',
        string='Rental Agent',
        index=True,
    )

    rental_contract_ids = fields.One2many(
        'car_rental.contract',
        'customer_id',
        string='Rental Contracts'
    )

    rental_document_ids = fields.One2many(
        'car_rental.document',
        'partner_id',
        string='Rental Documents'
    )

    @api.model_create_multi
    def create(self, vals_list):
        is_manager = self.env.user.has_group('car_rental.group_tenant_manager')
        for vals in vals_list:
            if not is_manager:
                vals['agent_id'] = self.env.uid
        return super().create(vals_list)

    def write(self, vals):
        is_manager = self.env.user.has_group('car_rental.group_tenant_manager')
        if not is_manager and 'agent_id' in vals:
            raise AccessError('Only a Tenant Manager can reassign a rental agent.')
        if not is_manager and vals.get('is_rental_customer'):
            vals = dict(vals, agent_id=self.env.uid)
        return super().write(vals)
