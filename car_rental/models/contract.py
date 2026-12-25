from odoo import api, fields, models
from odoo.exceptions import ValidationError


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
    driver_id = fields.Many2one("res.partner", string="Driver")
    car_id = fields.Many2one("fleet.vehicle", string="Vehicle")
    original_vehicle_id = fields.Many2one("fleet.vehicle", string="Car")
    start_date = fields.Date(string="Rental Start", required=True)
    end_date = fields.Date(string="Rental End", required=True)
    actual_return_date = fields.Date(string="Return Date")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("confirmed", "Confirmed"),
            ("ongoing", "Ongoing"),
            ("returned", "Returned"),
            ("closed", "Closed"),
            ("cancelled", "Cancelled"),
        ],
        string="Contract State",
        default="draft",
        tracking=True,
    )
    remaining_amount= fields.Monetary(
        string='Remaining Amount',
        currency_field='currency_id',
        required=True
    )
    notes = fields.Text(string="Notes")
    return_notes = fields.Text(string="Notes on the state of return")
    confirmed_by = fields.Many2one("res.users", string="Which employee Confirmed")
    confirmed_at = fields.Datetime(string="Date of Conformation")
    started_by = fields.Many2one("res.users", string="Car handed Over")
    started_at = fields.Datetime(string="When the car is handed")
    closed_by = fields.Many2one("res.users", string="Closed by")
    closed_at = fields.Datetime(string="time of closing")
    cancellation_reason = fields.Text(string="Why the rental contract was canceld")
    cancelled_by = fields.Many2one("res.users", string="Contract canceld by")
    cancelled_at = fields.Datetime(string="Date of Cancelation")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("car.rental.contract")
                    or "New"
                )
        return super().create(vals_list)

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