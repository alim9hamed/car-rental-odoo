from odoo import models, fields, api
from odoo.exceptions import ValidationError

class Maintenace(models.Model):
    _inherit = 'fleet.vehicle.log.services'

    maintenance_reference=fields.Char(string="maintenance reference",readonly=True)
    next_service_date=fields.Date(string = "next service date")
    attachment_ids=fields.Many2many('ir.attachment', string="Attachments")


    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('maintenance_reference', 'New') == 'New':
                vals['maintenance_reference'] = (
                    self.env['ir.sequence'].next_by_code(
                        'car_rental.maintenance'
                    ) or 'New'
                )

        records = super().create(vals_list)
        records.mapped('vehicle_id')._update_rental_state()
        return records

    def write(self, vals):
        vehicles = self.mapped('vehicle_id')
        result = super().write(vals)
        if {'vehicle_id', 'state'} & set(vals):
            (vehicles | self.mapped('vehicle_id'))._update_rental_state()
        return result

    def unlink(self):
        vehicles = self.mapped('vehicle_id')
        result = super().unlink()
        vehicles._update_rental_state()
        return result
    
    @api.constrains('amount')
    def _check_maintenance_cost(self):
        for record in self:
            if record.amount < 0:
                raise ValidationError( "Maintenance cost cannot be negative.")

    @api.model
    def check_vehicle_maintenance(self, vehicle):
        """Check if a vehicle has an active maintenance record."""

        maintenance = self.search([
            ('vehicle_id', '=', vehicle.id),
            ('state', '=', 'running'),
        ], limit=1)

        if maintenance:
            raise ValidationError("This vehicle is currently under maintenance.")

    @api.model
    def check_vehicle_maintenance(self, vehicle):
        maintenance = self.search([
            ('vehicle_id', '=', vehicle.id),
            ('state', '=', 'running'),
        ], limit=1)

        if maintenance:
            raise ValidationError(
                "This vehicle is currently under maintenance."
            )

    def _get_ongoing_contract(self):

        self.ensure_one()
        contract = self.env['car_rental.contract'].search([
            ('car_id', '=', self.vehicle_id.id),
            ('state', '=', 'ongoing'),
        ], limit=1)

        return contract

    def action_start_maintenance(self):

        self.ensure_one()

        contract = self._get_ongoing_contract()

        if contract:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Replace Vehicle',
                'res_model': 'car.rental.replacement.wizard',
                'view_mode': 'form',
                'target': 'new',
                'context': {
                    'default_contract_id': contract.id,
                    'default_original_vehicle_id': self.vehicle_id.id,
                    'default_maintenance_id': self.id,
                },
            }

        self.write({
            'state': 'running'
        })

        return True
  
