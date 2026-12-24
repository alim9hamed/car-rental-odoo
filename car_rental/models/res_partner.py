
from odoo import models, fields


class ResPartner(models.Model):
    _inherit = 'res.partner'

    is_rental_customer = fields.Boolean(
        string='Rental Customer',
        default=False
    )

    rental_contract_ids = fields.One2many(
        'car.rental.contract',
        'customer_id',
        string='Rental Contracts'
    )

    rental_document_ids = fields.One2many(
        'car_rental.customer.document',
        'partner_id',
        string='Rental Documents'
    )
