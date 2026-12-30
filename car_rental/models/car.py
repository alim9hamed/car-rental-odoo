from odoo import models, fields, api
from odoo.exceptions import AccessError, ValidationError

class Car(models.Model):
    _inherit = 'fleet.vehicle'

    license_plate = fields.Char(copy=False,required=True)

    rental_ref = fields.Char(string='Reference', readonly=True, copy=False)
    agent_id = fields.Many2one(
        'res.users',
        string='Rental Agent',
        index=True,
    )
    is_rental_vehicle = fields.Boolean(string='Rental Vehicle')
    daily_rental_rate = fields.Monetary(string='Daily Rate')
    out_of_service = fields.Boolean(string='Out of Service')
    rental_state = fields.Selection([
        ('available', 'Available'),
        ('reserved', 'Reserved'),
        ('rented', 'Rented'),
        ('maintenance', 'Maintenance'),
        ('out_of_service', 'Out of Service'),
    ], string='Rental Status', default='available', readonly=True)
    is_available = fields.Boolean(compute='_compute_is_available', store=True)
    contract_ids = fields.One2many(
        'car_rental.contract',
        'car_id',
        string='Rental History',
    )

    @api.model_create_multi
    def create(self, vals_list):
        is_manager = self.env.user.has_group('car_rental.group_vehicle_manager')
        for vals in vals_list:
            if not is_manager:
                vals['agent_id'] = self.env.uid
            if not vals.get('rental_ref'):
                vals['rental_ref'] = self.env['ir.sequence'].next_by_code('car.rental.car')
        return super().create(vals_list)

    @api.depends('out_of_service', 'rental_state')
    def _compute_is_available(self):
        for car in self:
            car.is_available = not car.out_of_service and car.rental_state == 'available'

    def write(self, vals):
        if (
            'agent_id' in vals
            and not self.env.user.has_group('car_rental.group_vehicle_manager')
        ):
            raise AccessError('Only a Vehicle Manager can reassign a rental agent.')
        result = super().write(vals)
        if 'out_of_service' in vals:
            self._update_rental_state()
        return result

    def _update_rental_state(self):
        vehicles = self.sudo()
        if not vehicles:
            return

        vehicle_ids = vehicles.ids
        allocations = self.env['car_rental.contract.vehicle.line'].sudo().search([
            ('vehicle_id', 'in', vehicle_ids),
            ('state', 'in', ('reserved', 'active')),
        ])
        reserved_ids = set(
            allocations.filtered(lambda line: line.state == 'reserved')
            .mapped('vehicle_id').ids
        )
        rented_ids = set(
            allocations.filtered(lambda line: line.state == 'active')
            .mapped('vehicle_id').ids
        )
        maintenance_ids = set(
            self.env['fleet.vehicle.log.services'].sudo().search([
                ('vehicle_id', 'in', vehicle_ids),
                ('state', '=', 'running'),
            ]).mapped('vehicle_id').ids
        )

        states = {
            'out_of_service': vehicles.filtered('out_of_service'),
            'maintenance': vehicles.filtered(
                lambda vehicle: vehicle.id in maintenance_ids
            ),
            'rented': vehicles.filtered(lambda vehicle: vehicle.id in rented_ids),
            'reserved': vehicles.filtered(
                lambda vehicle: vehicle.id in reserved_ids
            ),
        }
        handled_ids = set()
        for state, records in states.items():
            records = records - vehicles.browse(handled_ids)
            if records:
                records.write({'rental_state': state})
                handled_ids.update(records.ids)

        available = vehicles - vehicles.browse(handled_ids)
        if available:
            available.write({'rental_state': 'available'})

    # Keep letters and numbers only: "abc-123" -> "ABC123"
    def _normalize(self, value):
        return ''.join(c for c in value or '' if c.isalnum()).upper()

    @api.constrains('license_plate', 'is_rental_vehicle')
    def _check_license_plate(self):
        for car in self:
            plate = self._normalize(car.license_plate)
            if car.is_rental_vehicle and not plate:
                raise ValidationError('Plate number is required for rental vehicles.')
            if not plate:
                continue
            others = self.with_context(active_test=False).search([('id', '!=', car.id)])
            for other in others:
                if self._normalize(other.license_plate) == plate:
                    raise ValidationError('This plate number already exists.')

    @api.constrains('vin_sn')
    def _check_vin(self):
        for car in self:
            vin = self._normalize(car.vin_sn)
            if not vin:
                continue
            others = self.with_context(active_test=False).search([('id', '!=', car.id)])
            for other in others:
                if self._normalize(other.vin_sn) == vin:
                    raise ValidationError('This VIN already exists.')

    @api.constrains('daily_rental_rate')
    def _check_daily_rental_rate(self):
        for car in self:
            if car.daily_rental_rate < 0:
                raise ValidationError('Daily rate cannot be below zero.')