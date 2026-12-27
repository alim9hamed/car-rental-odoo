from odoo import fields, models
from odoo.exceptions import UserError


class RentalContractCancelWizard(models.TransientModel):
    _name = "rental.contract.cancel.wizard"
    _description = "Cancel Rental Contract"

    contract_id = fields.Many2one("car.rental.contract", required=True, readonly=True)
    cancellation_reason = fields.Text(string="Cancellation Reason", required=True)

    def action_confirm(self):
        self.ensure_one()
        reason = (self.cancellation_reason or "").strip()
        if not reason:
            raise UserError("Please provide a cancellation reason.")
        # Write both together so the constraint passes
        self.contract_id.write(
            {
                "state": "cancelled",
                "cancellation_reason": reason,
            }
        )
        return {"type": "ir.actions.act_window_close"}
