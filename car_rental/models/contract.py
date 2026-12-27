from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class Contract(models.Model):
    _name = "car.rental.contract"
    _description = "Car Contract & Agreement"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(string="Reference", default="New", readonly=True, copy=False)
    company_id = fields.Many2one(
        "res.company", string="Company", default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(
        "res.currency", string="Currency", related="company_id.currency_id"
    )
    customer_id = fields.Many2one("res.partner", string="Customer", traking=True)
    driver_id = fields.Many2one("res.partner", string="Driver", traking=True)
    vehicle_id = fields.Many2one("fleet.vehicle", string="Vehicle")
    original_vehicle_id = fields.Many2one("fleet.vehicle", string="Car")
    start_date = fields.Date(string="Rental Start", required=True, traking=True)
    end_date = fields.Date(string="Rental End", required=True, traking=True)
    actual_return_date = fields.Date(string="Return Date", readonly=True)
    extra_charges = fields.Integer(string="Extra Charges")
    price = fields.Integer(string="Price", traking=True)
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

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("car.rental.contract") or "New"
                )
            if vals.get("state", "draft") == "draft":
                vals.update(
                    state="confirmed",
                    confirmed_by=self.env.user.id,
                    confirmed_at=fields.Datetime.now(),
                )
        return super().create(vals_list)

    @api.constrains("vehicle_id", "start_date", "end_date", "state")
    def _check_vehicle_availability(self):
        for record in self:
            if record.start_date > record.end_date:
                raise UserError("Rental start date must be before rental end date.")

            if not record.vehicle_id or record.state != "confirmed":
                continue

            overlapping_rentals = self.search_count(
                [
                    ("id", "!=", record.id),
                    ("vehicle_id", "=", record.vehicle_id.id),
                    ("state", "in", ["confirmed", "ongoing"]),
                    ("start_date", "<=", record.end_date),
                    ("end_date", ">=", record.start_date),
                ]
            )

            if overlapping_rentals:
                raise UserError(
                    "This vehicle is already reserved during the requested period!"
                )

        @api.model_create_multi
        def create(self, vals_list):
            for vals in vals_list:
                vals.update(
                    {
                        "state": "confirmed",
                        "confirmed_by": self.env.user.id,
                        "confirmed_at": fields.Datetime.now(),
                    }
                )

            contracts = super().create(vals_list)
            return contracts

    def write(self, vals):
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
            vals.update(
                {
                    "closed_by": self.env.user.id,
                    "closed_at": fields.Datetime.now(),
                }
            )
        if vals.get("state") == "cancelled":
            for record in self:
                if record.start_date and record.start_date <= fields.Date.today():
                    raise UserError(
                        "You cannot cancel a contract on or after its start date."
                    )
            vals.update(
                {
                    "cancelled_by": self.env.user.id,
                    "cancelled_at": fields.Datetime.now(),
                }
            )

        return super().write(vals)

    @api.constrains("start_date", "end_date")
    def _check_contract_dates(self):
        for record in self:
            if record.start_date and record.start_date < fields.Date.today():
                raise UserError("Rental Start Date cannot be in the past.")

            if record.end_date and record.end_date < fields.Date.today():
                raise UserError("Rental End Date cannot be in the past.")

            if record.start_date and record.end_date:
                if record.end_date < record.start_date:
                    raise UserError("Rental End Date must be after Rental Start Date.")

    @api.model
    def _cron_start_due_contracts(self):
        contracts = self.search(
            [
                ("state", "=", "confirmed"),
                ("start_date", "<=", fields.Date.today()),
            ]
        )

        contracts.write(
            {
                "state": "ongoing",
            }
        )

    @api.model
    def _cron_review_end_date(self):

        contracts = self.search(
            [
                ("state", "=", "ongoing"),
                ("end_date", "<=", fields.Date.today()),
            ]
        )

        contracts.write(
            {
                "state": "returned",
                "actual_return_date": fields.Date.today(),
            }
        )

    def action_confirm_cancel(self):
        self.ensure_one()
        for rec in self:
            if rec.state == "ongoing":
                raise UserError("You cannot cancel an ongoing contract.")

            if rec.start_date and rec.start_date <= fields.Date.today():
                raise UserError(
                    "You cannot cancel a contract on or after its start date."
                )
            rec.write(
                {
                    "state": "cancelled",
                    "cancellation_reason": self.cancellation_reason,
                    "cancelled_by": self.env.user.id,
                    "cancelled_at": fields.Datetime.now(),
                }
            )

    @api.constrains("state", "cancellation_reason")
    def _check_cancellation_reason(self):
        for record in self:
            if record.state == "cancelled" and not record.cancellation_reason:
                raise ValidationError("Please provide a cancellation reason.")

    def action_open_cancel_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Cancel Contract",
            "res_model": "rental.contract.cancel.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_contract_id": self.id},
        }

    def action_open_return_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Return Contract",
            "res_model": "rental.contract.return.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_contract_id": self.id},
        }
