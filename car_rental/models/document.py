from odoo import models, fields
class  Document(models.Model):
    _name='car_rental.customer.document'
    _description = 'Car Rental Customer Document'

    partner_id = fields.Many2one(
        'res.partner',
        string='Customer'
    )
