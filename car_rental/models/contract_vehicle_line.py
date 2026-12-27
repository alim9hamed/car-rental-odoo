from odoo import fields, models


class ContractVehicleLine(models.Model):
    _name = 'car_rental.contract.vehicle.line'
    _description = 'Contract Vehicle Allocation Line'
    _order = 'date_from desc, id desc'

    contract_id = fields.Many2one(
        'car_rental.contract', string='Contract',
        required=True, ondelete='restrict', index=True)
    vehicle_id = fields.Many2one(
        'fleet.vehicle', string='Vehicle',
        required=True, index=True)
    company_id = fields.Many2one(
        related='contract_id.company_id', store=True)
    currency_id = fields.Many2one(
        related='contract_id.currency_id', store=True)
    date_from = fields.Date(string='From', required=True, index=True)
    date_to = fields.Date(string='To', required=True, index=True)
    actual_handover_at = fields.Datetime(string='Actual Handover')
    actual_release_at = fields.Datetime(string='Actual Release')
    state = fields.Selection(
        [('reserved', 'Reserved'),
         ('active', 'Active'),
         ('released', 'Released'),
         ('cancelled', 'Cancelled')],
        string='State', default='reserved', required=True, index=True)