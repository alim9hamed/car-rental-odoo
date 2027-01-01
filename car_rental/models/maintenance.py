from odoo import models, fields, api
from odoo.exceptions import AccessError, UserError, ValidationError

class Maintenace(models.Model):
    _inherit = 'fleet.vehicle.log.services'

    maintenance_reference=fields.Char(string="maintenance reference",readonly=True)
    agent_id = fields.Many2one(
        'res.users',
        string='Manager',
        related='vehicle_id.agent_id',
        store=True,
        index=True,
    )
    technician_id = fields.Many2one(
        'res.users',
        string='Technician',
        index=True,
    )
    next_service_date=fields.Date(string = "next service date")
    completion_date = fields.Date(string="Completion Date")
    payment_method_id = fields.Many2one(
        'car_rental.payment.method',
        string='Payment Method',
    )
    payment_state = fields.Selection(
        [
            ('pending', 'Pending'),
            ('paid', 'Paid'),
            ('cancelled', 'Cancelled'),
        ],
        string='Payment Status',
        default='pending',
    )
    attachment_ids=fields.Many2many('ir.attachment', string="Attachments")


    @api.model_create_multi
    def create(self, vals_list):
        is_manager = self.env.user.has_group(
            'car_rental.group_maintenance_manager'
        )
        for vals in vals_list:
            vehicle = self.env['fleet.vehicle'].browse(
                vals.get('vehicle_id')
            ).exists()
            if not is_manager:
                if (
                    vehicle
                    and vehicle.is_rental_vehicle
                    and vehicle.agent_id.id != self.env.uid
                ):
                    raise AccessError(
                        'You can only create maintenance for your own rental vehicles.'
                    )
            if vals.get('state') == 'done' and not vals.get('completion_date'):
                vals['completion_date'] = fields.Date.context_today(self)
            if not vals.get('payment_state'):
                if vals.get('state') == 'cancelled':
                    vals['payment_state'] = 'cancelled'
                elif vals.get('state') == 'done':
                    vals['payment_state'] = 'paid'
                else:
                    vals['payment_state'] = 'pending'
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
        if (
            'vehicle_id' in vals
            and not self.env.user.has_group(
                'car_rental.group_maintenance_manager'
            )
        ):
            vehicle = self.env['fleet.vehicle'].browse(
                vals['vehicle_id']
            ).exists()
            if (
                vehicle
                and vehicle.is_rental_vehicle
                and vehicle.agent_id.id != self.env.uid
            ):
                raise AccessError(
                    'You can only assign maintenance to your own rental vehicles.'
                )
        write_vals = dict(vals)
        if write_vals.get('state') == 'done' and 'completion_date' not in write_vals:
            write_vals['completion_date'] = fields.Date.context_today(self)
        if write_vals.get('state') == 'cancelled' and 'payment_state' not in write_vals:
            write_vals['payment_state'] = 'cancelled'
        vehicles = self.mapped('vehicle_id')
        result = super().write(write_vals)
        if {'vehicle_id', 'state'} & set(write_vals):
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
        if self.state != 'new':
            raise UserError("Only new maintenance records can be started.")

        contract = self._get_ongoing_contract()

        if contract:
            if not self.env.user.has_group(
                'car_rental.group_replacement_wizard_manager'
            ):
                raise UserError(
                    "Only a Rental Manager can replace a vehicle on an ongoing contract."
                )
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

    def action_done_maintenance(self):
        self.ensure_one()
        if self.state != 'running':
            raise UserError("Only running maintenance records can be completed.")
        self.write({
            'state': 'done',
            'completion_date': fields.Date.context_today(self),
            'payment_state': 'paid',
        })
        return True

    def action_cancel_maintenance(self):
        self.ensure_one()
        if self.state not in ('new', 'running'):
            raise UserError("Only new or running maintenance records can be cancelled.")
        self.write({
            'state': 'cancelled',
            'payment_state': 'cancelled',
        })
        return True
  
