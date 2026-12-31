from odoo import _, fields, models
from odoo.exceptions import UserError


class RentalRequestRejectWizard(models.TransientModel):
    _name = "car_rental.request.reject.wizard"
    _description = "Reject Rental Request"

    request_id = fields.Many2one(
        "car_rental.request",
        string="Rental Request",
        required=True,
        readonly=True,
    )
    rejection_reason = fields.Text(
        string="Rejection Reason",
        required=True,
    )

    def action_confirm(self):
        self.ensure_one()
        reason = (self.rejection_reason or "").strip()
        if not reason:
            raise UserError(_("Please provide a rejection reason."))
        self.request_id.action_reject(reason=reason)
        return {"type": "ir.actions.act_window_close"}
