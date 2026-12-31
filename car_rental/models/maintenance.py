from odoo import models, fields, api
from odoo.exceptions import AccessError, UserError, ValidationError

class Maintenace(models.Model):
    _inherit = 'fleet.vehicle.log.services'

    maintenance_reference=fields.Char(string="maintenance reference",readonly=True)
    agent_id = fields.Many2one(
        'res.users',
        string='Rental Agent',
        related='vehicle_id.agent_id',
        store=True,
        readonly=True,
        index=True,
    )
    next_service_date=fields.Date(string = "next service date")
    attachment_ids=fields.Many2many('ir.attachment', string="Attachments")
    technician_id = fields.Many2one('res.users', string='Technician')
    technician_notified_at = fields.Datetime(string='Technician Notified On', readonly=True, copy=False)


    @api.model_create_multi
    def create(self, vals_list):
        is_manager = self.env.user.has_group(
            'car_rental.group_maintenance_manager'
        )
        for vals in vals_list:
            if not is_manager:
                vehicle = self.env['fleet.vehicle'].browse(
                    vals.get('vehicle_id')
                ).exists()
                if (
                    vehicle
                    and vehicle.is_rental_vehicle
                    and vehicle.agent_id.id != self.env.uid
                ):
                    raise AccessError(
                        'You can only create maintenance for your own rental vehicles.'
                    )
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
        if 'technician_id' in vals:
            vals = dict(vals, technician_notified_at=False)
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


    @api.model
    def _cron_notify_technicians(self):
        new_requests = self.search([
            ('technician_id', '!=', False),
            ('technician_notified_at', '=', False),
            ('state', 'in', ('new', 'running')),
        ])
        for technician in new_requests.technician_id:
            requests = new_requests.filtered(
                lambda r: r.technician_id == technician)
            log = self.env['car_rental.maintenance.notification'].create({
                'technician_id': technician.id,
                'channel': technician.maintenance_channel or 'email',
                'request_ids': [(6, 0, requests.ids)],
            })
            requests.write({'technician_notified_at': fields.Datetime.now()})
            log._send()
            self.env.cr.commit()



    def _get_technician_url(self):
        self.ensure_one()
        return f'{self.get_base_url()}/my/maintenance/{self.id}'
