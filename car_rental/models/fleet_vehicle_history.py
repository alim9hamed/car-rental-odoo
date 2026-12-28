from odoo import fields, models


class FleetVehicleHistory(models.Model):
    _inherit = 'fleet.vehicle'

    rental_line_ids = fields.One2many(
        'car_rental.contract.vehicle.line', 'vehicle_id',
        string='Allocation History', readonly=True)