from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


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
    customer_id = fields.Many2one(
    related='contract_id.customer_id', string='Customer', store=True)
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


    def init(self):
        # عربية Active واحدة بس لكل عقد، مضمونة على مستوى الداتا بيز
        self.env.cr.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS car_rental_line_one_active_per_contract
            ON car_rental_contract_vehicle_line (contract_id)
            WHERE state = 'active'
        """)

    @api.constrains('contract_id', 'state')
    def _check_single_active(self):
        for line in self.filtered(lambda l: l.state == 'active'):
            if self.search_count([
                ('contract_id', '=', line.contract_id.id),
                ('state', '=', 'active'),
                ('id', '!=', line.id),
            ]):
                raise ValidationError(
                    _("A contract can have only one active vehicle."))

    def unlink(self):
        raise UserError(
            _("Allocation history cannot be deleted. Cancel it instead."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.mapped('vehicle_id')._update_rental_state()
        return lines

    def write(self, vals):
        protected = {'vehicle_id', 'contract_id', 'date_from', 'date_to', 'state'}
        if protected & set(vals) and any(
                l.state in ('released', 'cancelled') for l in self):
            raise UserError(_("Closed allocations are read-only history."))
        if {'vehicle_id', 'contract_id'} & set(vals) and any(
                l.state != 'reserved' for l in self):
            raise UserError(_(
                "Vehicle or contract cannot be changed after the allocation started."))
        vehicles = self.mapped('vehicle_id')
        result = super().write(vals)
        (vehicles | self.mapped('vehicle_id'))._update_rental_state()
        return result


    @api.constrains('vehicle_id', 'date_from', 'date_to', 'state')
    def _check_no_overlap(self):
        service = self.env['car_rental.availability']
        for line in self.filtered(lambda l: l.state in ('reserved', 'active')):
            service._check_available(
                line.vehicle_id, line.date_from, line.date_to,
                exclude_lines=line)