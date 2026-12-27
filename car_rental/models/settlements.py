from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class DepositSettlement(models.Model):
    _name = "car_rental.deposit.settlement"
    _description = "Car Deposit Settlement"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    contract_id = fields.Many2one(
        "car_rental.contract",
        string="Contract",
        required=True,
        ondelete="restrict",
    )
    company_id = fields.Many2one(
        "res.company",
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
    transaction_type = fields.Selection(
        [
            ("apply", "Apply"),
            ("refund", "Refund"),
            ("reversal", "Reversal"),
        ],
        required=True,
        default="apply",
    )
    bucket = fields.Selection(
        [("deposit", "Deposit"), ("rental", "Rental")],
        required=True,
        default="deposit",
    )
    amount = fields.Monetary(required=True)
    deduction_id = fields.Many2one(
        "car_rental.deposit.deduction",
        string="Deduction",
        ondelete="restrict",
    )
    reversal_of_id = fields.Many2one(
        "car_rental.deposit.settlement",
        string="Reversal Of",
        ondelete="restrict",
    )
    reversal_ids = fields.One2many(
        "car_rental.deposit.settlement",
        "reversal_of_id",
        string="Reversals",
    )
    payment_id = fields.Many2one(
        "car_rental.payment",
        string="Deposit Payment",
        ondelete="restrict",
    )
    date = fields.Date(string="Settlement Date", default=fields.Date.context_today)
    reference = fields.Char(string="Reference")
    reason = fields.Char(string="Reason for the movement")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending", "Pending Approval"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="draft",
        copy=False,
    )
    requested_by = fields.Many2one("res.users", readonly=True, copy=False)
    requested_at = fields.Datetime(readonly=True, copy=False)
    user_id = fields.Many2one(
        "res.users",
        string="Approved By",
        readonly=True,
        copy=False,
    )
    confirmed_at = fields.Datetime(readonly=True, copy=False)
    rejected_by = fields.Many2one("res.users", readonly=True, copy=False)
    rejected_at = fields.Datetime(readonly=True, copy=False)
    rejection_reason = fields.Text(copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        audit_fields = {
            "requested_by",
            "requested_at",
            "user_id",
            "confirmed_at",
            "rejected_by",
            "rejected_at",
            "rejection_reason",
        }
        for vals in vals_list:
            if vals.get("state", "draft") != "draft" or audit_fields.intersection(vals):
                raise UserError(_("Settlement movements must be created in Draft."))
        return super().create(vals_list)

    def write(self, vals):
        audit_fields = {
            "state",
            "requested_by",
            "requested_at",
            "user_id",
            "confirmed_at",
            "rejected_by",
            "rejected_at",
        }
        if audit_fields.intersection(vals):
            raise UserError(_("Use the settlement workflow actions to change its state."))

        if "rejection_reason" in vals:
            if not self._has_approval_rights():
                raise AccessError(_("Only a Rental Manager can reject settlements."))
            if self.filtered(lambda settlement: settlement.state != "pending"):
                raise UserError(_("A rejection reason can only be entered for a pending settlement."))

        transaction_fields = {
            "contract_id",
            "transaction_type",
            "bucket",
            "amount",
            "deduction_id",
            "reversal_of_id",
            "payment_id",
            "date",
            "reference",
            "reason",
        }
        if (
            self.filtered(lambda settlement: settlement.state != "draft")
            and transaction_fields.intersection(vals)
        ):
            raise UserError(_("Submitted settlement movements cannot be edited."))
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda settlement: settlement.state != "draft"):
            raise UserError(_("Submitted settlement movements cannot be deleted."))
        return super().unlink()

    def _has_approval_rights(self):
        return self.env.user.has_group("car_rental.group_rental_manager")

    def _check_manager_access(self, message):
        if not self._has_approval_rights():
            raise AccessError(message)

    def _write_workflow_values(self, values):
        self.ensure_one()
        return super(DepositSettlement, self).write(values)

    def action_submit_for_approval(self):
        for settlement in self:
            if settlement.state != "draft":
                raise UserError(_("Only draft movements can be submitted."))
            settlement._write_workflow_values(
                {
                    "state": "pending",
                    "requested_by": self.env.user.id,
                    "requested_at": fields.Datetime.now(),
                }
            )
        return True

    def action_approve(self):
        self._check_manager_access(
            _("Only a Rental Manager can approve settlements.")
        )
        for settlement in self:
            if settlement.state != "pending":
                raise UserError(_("Only pending movements can be approved."))
            settlement._write_workflow_values(
                {
                    "state": "approved",
                    "user_id": self.env.user.id,
                    "confirmed_at": fields.Datetime.now(),
                }
            )
        return True

    def action_reject(self):
        self._check_manager_access(
            _("Only a Rental Manager can reject settlements.")
        )
        for settlement in self:
            if settlement.state != "pending":
                raise UserError(_("Only pending movements can be rejected."))
            settlement._write_workflow_values(
                {
                    "state": "rejected",
                    "rejected_by": self.env.user.id,
                    "rejected_at": fields.Datetime.now(),
                }
            )
        return True

    @api.constrains(
        "amount",
        "contract_id",
        "transaction_type",
        "bucket",
        "state",
        "deduction_id",
        "reversal_of_id",
        "payment_id",
    )
    def _check_deposit_movement(self):
        self._check_reversal_link()
        self._check_movement_details()

        approved_movements = self.filtered(
            lambda settlement: settlement.state == "approved"
        )
        if approved_movements:
            contract_ids = sorted(approved_movements.mapped("contract_id").ids)
            self.env.cr.execute(
                "SELECT id FROM car_rental_contract WHERE id = ANY(%s) ORDER BY id FOR UPDATE",
                [contract_ids],
            )

        self._check_unique_reversal()
        Settlement = self.env["car_rental.deposit.settlement"]
        Payment = self.env["car_rental.payment"]
        for settlement in approved_movements:
            if settlement.transaction_type == "reversal":
                settlement._check_reversal(Settlement)
            else:
                settlement._check_available_balance(Settlement, Payment)

    @api.constrains("transaction_type", "reversal_of_id")
    def _check_reversal_link(self):
        for settlement in self:
            if (
                settlement.transaction_type == "reversal"
                and not settlement.reversal_of_id
            ):
                raise ValidationError(_("Select the movement to reverse."))
            if (
                settlement.transaction_type != "reversal"
                and settlement.reversal_of_id
            ):
                raise ValidationError(
                    _("Only a reversal can have a Reversal Of movement.")
                )

    @api.onchange("transaction_type")
    def _onchange_transaction_type(self):
        if self.transaction_type != "reversal":
            self.reversal_of_id = False

    def _check_movement_details(self):
        for settlement in self:
            if settlement.amount <= 0:
                raise ValidationError(_("The movement amount must be greater than zero."))
            if settlement.bucket != "deposit":
                raise ValidationError(_("Only deposit movements are supported here."))
            if settlement.transaction_type == "apply":
                if not settlement.deduction_id:
                    raise ValidationError(_("An application must reference an approved deduction."))
                if settlement.deduction_id.contract_id != settlement.contract_id:
                    raise ValidationError(
                        _("The deduction and movement must belong to the same contract.")
                    )
                if settlement.deduction_id.state != "approved":
                    raise ValidationError(_("An unapproved deduction cannot be applied."))
            elif settlement.transaction_type == "refund":
                if settlement.deduction_id:
                    raise ValidationError(_("A refund must not be recorded as a deduction."))
            elif settlement.transaction_type == "reversal":
                if settlement.deduction_id:
                    raise ValidationError(
                        _("A reversal uses Reversal Of; do not link it as a new deduction.")
                    )

            if settlement.payment_id:
                if settlement.payment_id.contract_id != settlement.contract_id:
                    raise ValidationError(
                        _("The payment and movement must belong to the same contract.")
                    )
                if (
                    settlement.payment_id.state != "confirmed"
                    or settlement.payment_id.payment_type != "deposit"
                ):
                    raise ValidationError(
                        _("A linked deposit payment must be confirmed and have type Security Deposit.")
                    )

    def _check_available_balance(self, Settlement, Payment):
        previous = Settlement.search(
            [
                ("contract_id", "=", self.contract_id.id),
                ("bucket", "=", "deposit"),
                ("state", "=", "approved"),
                ("id", "!=", self.id),
            ]
        )
        received = sum(
            Payment.search(
                [
                    ("contract_id", "=", self.contract_id.id),
                    ("payment_type", "=", "deposit"),
                    ("state", "=", "confirmed"),
                ]
            ).mapped("amount")
        )
        spent = sum(
            previous.filtered(
                lambda movement: movement.transaction_type in ("apply", "refund")
            ).mapped("amount")
        )
        restored = sum(
            previous.filtered(
                lambda movement: movement.transaction_type == "reversal"
            ).mapped("amount")
        )
        available = received - spent + restored

        if self.currency_id.compare_amounts(self.amount, available) > 0:
            raise ValidationError(
                _("The movement exceeds the available deposit balance.")
            )

        if self.transaction_type == "apply":
            self._check_application_limit(Settlement)

    def _check_application_limit(self, Settlement):
        prior_applications = Settlement.search(
            [
                ("deduction_id", "=", self.deduction_id.id),
                ("bucket", "=", "deposit"),
                ("transaction_type", "=", "apply"),
                ("state", "=", "approved"),
                ("id", "!=", self.id),
            ]
        )
        reversed_applications = Settlement.search(
            [
                ("reversal_of_id.transaction_type", "=", "apply"),
                ("reversal_of_id.deduction_id", "=", self.deduction_id.id),
                ("state", "=", "approved"),
                ("id", "!=", self.id),
            ]
        )
        net_applied = (
            sum(prior_applications.mapped("amount"))
            - sum(reversed_applications.mapped("amount"))
            + self.amount
        )
        if self.currency_id.compare_amounts(
            net_applied, self.deduction_id.amount
        ) > 0:
            raise ValidationError(
                _("The application exceeds the approved deduction amount.")
            )

    def _check_unique_reversal(self):
        reversals = self.filtered(lambda movement: movement.reversal_of_id)
        for reversal in reversals:
            self.env.cr.execute(
                "SELECT id FROM car_rental_deposit_settlement WHERE id = %s FOR UPDATE",
                [reversal.reversal_of_id.id],
            )
            duplicate = self.search_count(
                [
                    ("reversal_of_id", "=", reversal.reversal_of_id.id),
                    ("state", "!=", "rejected"),
                    ("id", "!=", reversal.id),
                ]
            )
            if duplicate:
                raise ValidationError(_("This movement has already been reversed."))

    def _check_reversal(self, Settlement):
        self.ensure_one()
        original = self.reversal_of_id
        if (
            original.state != "approved"
            or original.bucket != "deposit"
            or original.transaction_type == "reversal"
        ):
            raise ValidationError(
                _("Only an approved application or refund can be reversed.")
            )
        if original.contract_id != self.contract_id:
            raise ValidationError(
                _("The original movement and reversal must belong to the same contract.")
            )
        if self.currency_id.compare_amounts(self.amount, original.amount) != 0:
            raise ValidationError(_("A reversal must exactly offset its original movement."))

        previous_reversals = Settlement.search(
            [
                ("reversal_of_id", "=", original.id),
                ("state", "=", "approved"),
                ("id", "!=", self.id),
            ]
        )
        if previous_reversals:
            raise ValidationError(_("This movement has already been reversed."))
