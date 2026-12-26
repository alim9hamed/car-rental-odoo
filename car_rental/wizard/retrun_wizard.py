from odoo import api, fields, models
from odoo.exceptions import ValidationError


class RentalContractReturnWizard(models.TransientModel):
    _name = "rental.contract.return.wizard"
    _description = "Return Rental Contract"

    contract_id = fields.Many2one(
        "car.rental.contract", string="Contract", required=True, readonly=True
    )
    actual_return_date = fields.Date(required=True, default=fields.Date.context_today)
    return_notes = fields.Text()
    extra_charges = fields.Float()

    @api.constrains("extra_charges")
    def _check_extra_charges(self):
        for wizard in self:
            if wizard.extra_charges < 0:
                raise ValidationError("Extra charges cannot be negative.")

    def action_confirm(self):
        self.ensure_one()
        self.contract_id.write({
            "actual_return_date": self.actual_return_date,
            "return_notes": self.return_notes,
            "extra_charges": self.extra_charges,
            "state": "returned",
        })
        return {"type": "ir.actions.act_window_close"}