from odoo import models, fields
class  CarRentalCustomerDocument(models.Model):
    _name='car.rental.customer.document'
    _description = 'Car Rental Customer Document'

    partner_id = fields.Many2one(
        'res.partner',
        string='Customer'
    )
