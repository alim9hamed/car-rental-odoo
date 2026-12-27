from odoo import models, fields


class PaymentMethod(models.Model):
    _name = 'car_rental.payment.method'
    _description = 'Car Rental Payment Method'
    _order = 'name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
