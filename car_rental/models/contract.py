from odoo import models, fields


class CarRentalContract(models.Model):
    _name = 'car.rental.contract'
    _description = 'Car Rental Contract'

    customer_id = fields.Many2one(
        'res.partner',
        string='Customer'
    )
    car_id = fields.Many2one(
        'fleet.vehicle',
        string='Vehicle'
    )