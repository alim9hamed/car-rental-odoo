
from odoo import models, fields,api
from odoo.exceptions import ValidationError
import logging

_logger = logging.getLogger(__name__)


class VehicleReplacementWizard(models.TransientModel):
    _name = 'car.rental.replacement.wizard'
    _description = 'Vehicle Replacement Wizard'

    contract_id = fields.Many2one(
        'car_rental.contract',
        required=True,
        readonly=True
    )

    maintenance_id = fields.Many2one(
        'fleet.vehicle.log.services',
        required=True,
        readonly=True
    )

    original_vehicle_id = fields.Many2one(
        'fleet.vehicle',
        required=True,
        readonly=True
    )

    replacement_vehicle_id = fields.Many2one(
        'fleet.vehicle',
        string='Replacement Vehicle',
       
    )

    manager_id = fields.Many2one(
        'res.users',
        string='Manager'
    )

    available_vehicle_ids = fields.Many2many(
    'fleet.vehicle',
    compute='_compute_available_vehicle_ids'
)

    @api.depends('contract_id', 'original_vehicle_id')
    def _compute_available_vehicle_ids(self):
        for wizard in self:
            wizard.available_vehicle_ids = wizard.get_available_vehicles()

    def get_available_vehicles(self):
        self.ensure_one()

        # Get conflicting contracts
        contracts = self.env['car_rental.contract'].search([
            ('id', '!=', self.contract_id.id),
            ('state', 'in', ['confirmed', 'ongoing']),
            ('start_date', '<=', self.contract_id.end_date),
            ('end_date', '>=', self.contract_id.start_date),
        ])

        unavailable_vehicle_ids = []

        for contract in contracts:
            unavailable_vehicle_ids.append(contract.car_id.id)

        # Get vehicles under maintenance
        maintenances = self.env['fleet.vehicle.log.services'].search([
            ('state', '=', 'running')
        ])

        for maintenance in maintenances:
            unavailable_vehicle_ids.append(
                maintenance.vehicle_id.id
            )

        # Get available vehicles
        available_vehicles = self.env['fleet.vehicle'].search([
            ('id', '!=', self.original_vehicle_id.id),
            ('id', 'not in', unavailable_vehicle_ids),
        ])

        return available_vehicles

    def action_confirm_replacement(self):
        self.ensure_one()

        available_vehicles = self.get_available_vehicles()

        if self.replacement_vehicle_id not in available_vehicles:
            raise ValidationError(
                "This replacement vehicle is not available."
            )

        if self.contract_id.state != 'ongoing':
            raise ValidationError(
                "The contract is no longer ongoing."
            )

        # Replace the original vehicle
        self.contract_id.write({
            'car_id': self.replacement_vehicle_id.id
        })

        # Start maintenance on the original vehicle
        self.maintenance_id.write({
            'state': 'running'
        })

        return {'type': 'ir.actions.act_window_close'}

    def action_escalate_to_manager(self):

        if not self.manager_id:
            raise ValidationError(
                "Please select a manager."
            )

        activity_type = self.env.ref(
            'mail.mail_activity_data_todo'
        )

        model = self.env['ir.model']._get(
            'car_rental.contract'
        )

        self.env['mail.activity'].create({
            'res_model_id': model.id,
            'res_id': self.contract_id.id,
            'activity_type_id': activity_type.id,
            'user_id': self.manager_id.id,
            'summary': 'Vehicle Replacement Required',
            'note': 'No replacement vehicle is available.',
            'date_deadline': fields.Date.today(),
        })

        return {'type': 'ir.actions.act_window_close'}
