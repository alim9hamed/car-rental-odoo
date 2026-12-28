from odoo import fields, models


class SwapVehicleWizard(models.TransientModel):
    _name = 'car_rental.swap.wizard'
    _description = 'Swap Contract Vehicle Wizard'

    contract_id = fields.Many2one(
        'car_rental.contract', string='Contract',
        required=True, readonly=True)
    current_vehicle_id = fields.Many2one(
        related='contract_id.car_id', string='Current Vehicle', readonly=True)
    new_vehicle_id = fields.Many2one(
        'fleet.vehicle', string='New Vehicle', required=True,
        domain="[('id', '!=', current_vehicle_id), ('out_of_service', '=', False)]")
    swap_date = fields.Date(
        string='Swap Date', required=True,
        default=fields.Date.context_today)

    def action_swap(self):
        self.ensure_one()
        self.contract_id.action_swap_vehicle(
            self.new_vehicle_id, swap_date=self.swap_date)
        return {'type': 'ir.actions.act_window_close'}
