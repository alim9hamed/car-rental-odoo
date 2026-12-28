from odoo import _, api, models
from odoo.exceptions import UserError, ValidationError
# Draft مش موجود هنا: الحجز بيتعمل له line عند التأكيد بس
ACTIVE_LINE_STATES = ('reserved', 'active')


class Availability(models.AbstractModel):
    _name = 'car_rental.availability'
    _description = 'Vehicle Availability Service'

    @api.model
    def _check_available(self, vehicle, date_from, date_to, exclude_lines=None):
        if not date_from or not date_to or date_to < date_from:
            raise ValidationError(_("End date must be on or after start date."))

        if vehicle.out_of_service or vehicle.rental_state == 'out_of_service':
            raise ValidationError(_("%s is out of service.", vehicle.display_name))

        self.env['fleet.vehicle.log.services'].sudo().check_vehicle_maintenance(vehicle)

        domain = [
            ('vehicle_id', '=', vehicle.id),
            ('state', 'in', ACTIVE_LINE_STATES),
            ('date_from', '<=', date_to),    # inclusive
            ('date_to', '>=', date_from),    # inclusive
        ]
        if exclude_lines:
            domain.append(('id', 'not in', exclude_lines.ids))

        # sudo: لازم نشوف كل الحجوزات حتى لو المستخدم مالوش صلاحية عليها
        conflict = self.env['car_rental.contract.vehicle.line'].sudo().search(
            domain, limit=1)
        if conflict:
            raise ValidationError(_(
                "%(vehicle)s is already booked by %(contract)s from %(d1)s to %(d2)s.",
                vehicle=vehicle.display_name,
                contract=conflict.contract_id.display_name,
                d1=conflict.date_from,
                d2=conflict.date_to,
            ))
        return True


    @api.model
    def _lock_vehicles(self, vehicles):
        """Lock the vehicles before inspection and booking, to ensure that two people don't book the same vehicle at the exact same moment."""
        if not vehicles:
            return
        ids = tuple(sorted(vehicles.ids))   # نفس الترتيب دايمًا لتجنب deadlock
        cr = self.env.cr
        cr.execute(
            "SELECT id FROM fleet_vehicle WHERE id IN %s ORDER BY id FOR NO KEY UPDATE",
            (ids,),
        )
        # UPDATE حقيقي: بيخلي العملية المتزامنة تفشل وOdoo يعيدها فتشوف الحجز الأول
        cr.execute(
            "UPDATE fleet_vehicle SET write_date = write_date WHERE id IN %s",
            (ids,),
        )

    @api.model
    def _check_handover(self, vehicle, line):
        """Prevent the handover if the previous customer has not yet returned the vehicle."""
        previous = self.env['car_rental.contract.vehicle.line'].sudo().search([
            ('vehicle_id', '=', vehicle.id),
            ('state', '=', 'active'),
            ('id', '!=', line.id),
        ], limit=1)
        if previous:
            raise UserError(_(
                "%(vehicle)s has not been returned from %(contract)s yet. "
                "Return or Swap it first.",
                vehicle=vehicle.display_name,
                contract=previous.contract_id.display_name,
            ))
        return True

    # @api.constrains('vehicle_id', 'date_from', 'date_to', 'state')
    # def _check_no_overlap(self):
    #     service = self.env['car_rental.availability']
    #     for line in self.filtered(lambda l: l.state in ('reserved', 'active')):
    #         service._check_available(
    #             line.vehicle_id, line.date_from, line.date_to,
    #             exclude_lines=line)