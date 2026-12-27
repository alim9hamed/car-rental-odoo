from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class DepositDeductions(models.Model):
    _name = "car_rental.deposit.deduction"
    _description = "Car Deposit Deductions"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    contract_id = fields.Many2one(
        "car_rental.contract",
        string="Contract",
        required=True,
        ondelete="restrict",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="contract_id.company_id",
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        related="contract_id.currency_id",
        store=True,
        readonly=True,
    )
    deduction_type = fields.Selection(
        [
            ("rental_balance", "Rental Balance"),
            ("late_fee", "Late Fee"),
            ("damage", "Damage"),
            ("traffic_fine", "Traffic Fine"),
            ("other", "Other"),
        ],
        string="Deduction Type",
        required=True,
        default="other",
    )
    charge_reference = fields.Char(string="Charge Reference")
    amount = fields.Monetary(required=True)
    description = fields.Char(string="Reason")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending", "Pending Approval"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        string="State",
        required=True,
        default="draft",
        copy=False,
    )
    requested_by = fields.Many2one("res.users", readonly=True, copy=False)
    requested_at = fields.Datetime(readonly=True, copy=False)
    approved_by = fields.Many2one("res.users", readonly=True, copy=False)
    approval_date = fields.Datetime(readonly=True, copy=False)
    rejected_by = fields.Many2one("res.users", readonly=True, copy=False)
    rejected_at = fields.Datetime(readonly=True, copy=False)
    rejection_reason = fields.Text(copy=False)
    settlement_ids = fields.One2many(
        "car_rental.deposit.settlement",
        inverse_name="deduction_id",
        string="Settlements",
    )
# Block creating a deduction in any state other than Draft, 
# with preset audit fields (request, approval, rejection).
    @api.model_create_multi
    def create(self, vals_list):
        audit_fields = {
            "requested_by",
            "requested_at",
            "approved_by",
            "approval_date",
            "rejected_by",
            "rejected_at",
            "rejection_reason",
        }
        for vals in vals_list:
            if vals.get("state", "draft") != "draft" or audit_fields.intersection(vals):
                raise UserError(_("Deduction requests must be created in Draft."))
        return super().create(vals_list)
    
# Prevent manual state/audit changes, allow only Rental Managers
# to enter a rejection reason on pending requests, 
# and lock the deduction details once approved.
    def write(self, vals):
        protected_fields = {
            "state",
            "requested_by",
            "requested_at",
            "approved_by",
            "approval_date",
            "rejected_by",
            "rejected_at",
        }
        if protected_fields.intersection(vals):
            raise UserError(_("Use the deduction workflow actions to change its state."))

        if "rejection_reason" in vals:
            self._check_manager_access(
                _("Only a Rental Manager can enter a rejection reason.")
            )
            if self.filtered(lambda deduction: deduction.state != "pending"):
                raise UserError(_("A rejection reason can only be entered for a pending deduction."))

        approved_fields = {
            "contract_id",
            "deduction_type",
            "charge_reference",
            "amount",
            "description",
        }
        if self.filtered(lambda deduction: deduction.state == "approved") and approved_fields.intersection(vals):
            raise UserError(_("Approved deductions cannot be edited."))
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda deduction: deduction.state != "draft"):
            raise UserError(_("Submitted deductions cannot be deleted; their audit history must be retained."))
        return super().unlink()

    @api.constrains("amount")
    def _check_positive_amount(self):
        for deduction in self:
            if deduction.amount <= 0:
                raise ValidationError(_("The deduction amount must be greater than zero."))

    def _check_manager_access(self, message):
        if not self.env.user.has_group("car_rental.group_rental_manager"):
            raise AccessError(message)

    def _write_workflow_values(self, values):
        self.ensure_one()
        return super(DepositDeductions, self).write(values)

    def action_submit_for_approval(self):
        for deduction in self:
            if deduction.state not in ("draft", "rejected"):
                raise UserError(_("Only Draft or Rejected deductions can be submitted."))

            deduction._write_workflow_values(
                {
                    "state": "pending",
                    "requested_by": self.env.user.id,
                    "requested_at": fields.Datetime.now(),
                    "rejected_by": False,
                    "rejected_at": False,
                    "rejection_reason": False,
                }
            )
        return True

    def action_approve(self):
        self._check_manager_access(
            _("Only a Rental Manager can approve deductions.")
        )

        for deduction in self:
            if deduction.state != "pending":
                raise UserError(_("Only pending deductions can be approved."))
            if deduction.amount <= 0:
                raise ValidationError(
                    _("A deduction must have an amount greater than zero.")
                )

            deduction._write_workflow_values(
                {
                    "state": "approved",
                    "approved_by": self.env.user.id,
                    "approval_date": fields.Datetime.now(),
                }
            )
        return True

    def action_reject(self):
        self._check_manager_access(
            _("Only a Rental Manager can reject deductions.")
        )

        for deduction in self:
            if deduction.state != "pending":
                raise UserError(_("Only pending deductions can be rejected."))

            deduction._write_workflow_values(
                {
                    "state": "rejected",
                    "rejected_by": self.env.user.id,
                    "rejected_at": fields.Datetime.now(),
                }
            )
        return True
