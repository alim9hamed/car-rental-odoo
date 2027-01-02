from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class Contract(models.Model):
    _name = "car_rental.contract"
    _description = "Car Contract & Agreement"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(string="Reference", default="New", readonly=True, copy=False)
    company_id = fields.Many2one(
        "res.company", string="Company", default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(
        "res.currency", string="Currency", related="company_id.currency_id"
    )
    customer_id = fields.Many2one("res.partner", string="Customer")
    agent_id = fields.Many2one(
        "res.users",
        string="Manager",
        index=True,
    )
    car_id = fields.Many2one(
        "fleet.vehicle",
        string="Vehicle",
        domain=[("rental_state", "=", "available")],
    )

    original_vehicle_id = fields.Many2one(
        "fleet.vehicle",
        string="Car",
        domain=[("rental_state", "=", "available")],
    )
    start_date = fields.Date(string="Start Date", required=True, tracking=True)
    end_date = fields.Date(string="End Date", required=True, tracking=True)
    period = fields.Integer(string="Rental Period (Days)", compute="_compute_period")

    actual_return_date = fields.Date(string="Return Date", readonly=True)
    extra_charges = fields.Integer(string="Extra Charges")
    amount = fields.Monetary(
        string="Amount",
        currency_field="currency_id",
        readonly=True,
        compute="_compute_total_rental_amount",
        store=True,  # add this
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("confirmed", "Confirmed"),
            ("ongoing", "Ongoing"),
            ("returned", "Returned"),
            ("closed", "Closed"),
            ("cancelled", "Cancell"),
        ],
        string="Contract State",
        default="draft",
        tracking=True,
    )
    remaining_amount = fields.Monetary(
        string="Remaining Amount",
        currency_field="currency_id",
        compute="_compute_paid_and_remaining_amount",
        store=True,
        readonly=True,
    )
    notes = fields.Text(string="Notes")
    return_notes = fields.Text(string="Notes on the state of return")
    confirmed_by = fields.Many2one(
        "res.users", string="Which employee Confirmed", readonly=True
    )
    confirmed_at = fields.Datetime(string="Date of Conformation", readonly=True)
    started_by = fields.Many2one("res.users", string="Car handed Over")
    started_at = fields.Datetime(string="When the car is handed")
    closed_by = fields.Many2one("res.users", string="Closed by", readonly=True)
    closed_at = fields.Datetime(string="time of closing", readonly=True)
    cancellation_reason = fields.Text(string="Why the rental contract was canceld")
    cancelled_by = fields.Many2one("res.users", string="Contract canceld by")
    cancelled_at = fields.Datetime(string="Date of Cancelation")
    daily_rental_rate = fields.Monetary(
        string="Daily Rate", related="car_id.daily_rental_rate", readonly=True
    )
    Discount = fields.Integer(string="Discount")
    refundable_security_deposit = fields.Integer(string="Refundable Security Deposit")
    remaining_deposit = fields.Monetary(
        string="Remaining Deposit",
        currency_field="currency_id",
        compute="_compute_paid_and_remaining_amount",
        store=True,
        readonly=True,
    )
    final_amount = fields.Monetary(
        string="Final Amount",
        currency_field="currency_id",
        compute="_compute_final_amount",
        store=True,
        readonly=True,
    )
    paid_amount = fields.Monetary(
        string="Paid Amount",
        currency_field="currency_id",
        compute="_compute_paid_and_remaining_amount",
        store=True,
        readonly=True,
    )
    payment_ids = fields.One2many(
        "car_rental.payment",
        "contract_id",
        string="Payments",
        readonly=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        is_manager = self.env.user.has_group("car_rental.group_contract_manager")
        for vals in vals_list:
            if not is_manager:
                vals["agent_id"] = self.env.uid
            if vals.get("name", "New") == "New":
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("car.rental.contract") or "New"
                )
            if (
                not self.env.context.get("keep_contract_draft")
                and vals.get("state", "draft") == "draft"
            ):
                vals.update(
                    state="confirmed",
                    confirmed_by=self.env.user.id,
                    confirmed_at=fields.Datetime.now(),
                )
        return super().create(vals_list)

    @api.depends("car_id.daily_rental_rate", "period")
    def _compute_total_rental_amount(self):
        for record in self:
            record.amount = record.car_id.daily_rental_rate * record.period

    @api.depends("amount", "extra_charges", "Discount")
    def _compute_final_amount(self):
        for record in self:
            record.final_amount = max(
                (record.amount or 0.0)
                + (record.extra_charges or 0.0)
                - (record.Discount or 0.0),
                0.0,
            )

    @api.depends("start_date", "end_date")
    def _compute_period(self):
        for record in self:
            if record.start_date and record.end_date:
                record.period = (record.end_date - record.start_date).days
            else:
                record.period = 0

    @api.depends(
        "payment_ids.amount",
        "payment_ids.state",
        "payment_ids.payment_type",
        "final_amount",
        "amount",
        "refundable_security_deposit",
    )
    def _compute_paid_and_remaining_amount(self):
        for record in self:
            confirmed_payments = record.payment_ids.filtered(
                lambda payment: payment.state == "confirmed"
            )
            rental_payments = confirmed_payments.filtered(
                lambda payment: payment.payment_type != "deposit"
            )
            deposit_payments = confirmed_payments.filtered(
                lambda payment: payment.payment_type == "deposit"
            )
            record.paid_amount = sum(rental_payments.mapped("amount"))
            contract_total = record.final_amount or record.amount
            record.remaining_amount = max(contract_total - record.paid_amount, 0.0)
            record.remaining_deposit = max(
                (record.refundable_security_deposit or 0.0)
                - sum(deposit_payments.mapped("amount")),
                0.0,
            )

    @api.constrains("car_id", "start_date", "end_date", "state")
    def _check_vehicle_availability(self):
        for record in self:
            if record.start_date > record.end_date:
                raise ValidationError("Rental start date must be before end date.")

            if not record.car_id or record.state == "cancelled":
                continue

            overlapping_rentals = self.search_count(
                [
                    ("id", "!=", record.id),
                    ("car_id", "=", record.car_id.id),
                    ("state", "!=", "cancelled"),
                    ("start_date", "<=", record.end_date),
                    ("end_date", ">=", record.start_date),
                ]
            )

            if overlapping_rentals:
                raise ValidationError(
                    "This vehicle is already reserved during the requested period!"
                )

    def write(self, vals):
        if "agent_id" in vals and not self.env.user.has_group(
            "car_rental.group_contract_manager"
        ):
            raise AccessError("Only a Contract Manager can reassign a rental agent.")
        if vals.get("state") == "returned":
            for record in self:
                if record.state != "returned" and not record.actual_return_date:
                    record.actual_return_date = fields.Date.today()
        if vals.get("state") == "returned":
            for record in self:
                if record.state != "returned":
                    vals.update(
                        {
                            "actual_return_date": fields.Date.today(),
                        }
                    )
        if vals.get("state") == "closed":
            vals = dict(
                vals,
                closed_by=self.env.user.id,
                closed_at=fields.Datetime.now(),
            )
        if vals.get("state") == "cancelled":
            vals = dict(
                vals,
                cancelled_by=self.env.user.id,
                cancelled_at=fields.Datetime.now(),
            )
        to_confirm = (
            self.filtered(lambda c: c.state != "confirmed")
            if vals.get("state") == "confirmed"
            else self.browse()
        )
        res = super().write(vals)
        if to_confirm:
            super(Contract, to_confirm).write(
                {
                    "confirmed_by": self.env.user.id,
                    "confirmed_at": fields.Datetime.now(),
                }
            )
        return res

    def action_open_cancel_wizard(self):
        self.ensure_one()
        if self.state not in ("draft", "confirmed"):
            raise UserError("Only draft or confirmed contracts can be cancelled.")
        return {
            "type": "ir.actions.act_window",
            "name": "Cancel Contract",
            "res_model": "rental.contract.cancel.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_contract_id": self.id},
        }

    def action_close(self):
        self.ensure_one()
        if self.state != "returned":
            raise UserError("Only returned contracts can be closed.")
        self.write({"state": "closed"})

    @api.constrains("start_date", "end_date")
    def _check_contract_dates(self):
        for record in self:
            if record.start_date and record.start_date < fields.Date.today():
                raise ValidationError("Rental Start Date cannot be in the past.")

            if record.end_date and record.end_date < fields.Date.today():
                raise ValidationError("Rental End Date cannot be in the past.")

            if record.start_date and record.end_date:
                if record.end_date < record.start_date:
                    raise ValidationError(
                        "Rental End Date must be after Rental Start Date."
                    )
