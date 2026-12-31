from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class RentalRequest(models.Model):
    _name = "car_rental.request"
    _description = "Car Rental Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Reference",
        default="New",
        readonly=True,
        copy=False,
    )
    customer_id = fields.Many2one(
        "res.partner",
        string="Customer",
        required=True,
        tracking=True,
    )
    _PROTECTED_BOOKING_FIELDS = {
        "customer_id",
        "vehicle_id",
        "start_date",
        "end_date",
        "notes",
    }
    _WORKFLOW_FIELDS = {
        "status",
        "contract_id",
        "approved_by",
        "approved_at",
        "rejected_by",
        "rejected_at",
        "rejection_reason",
        "approval_email_sent",
        "rejection_email_sent",
    }

    vehicle_id = fields.Many2one(
        "fleet.vehicle",
        string="Requested Vehicle",
        required=True,
        domain=[("is_rental_vehicle", "=", True), ("out_of_service", "=", False)],
        tracking=True,
    )
    start_date = fields.Date(string="Rental Start", required=True, tracking=True)
    end_date = fields.Date(string="Rental End", required=True, tracking=True)
    notes = fields.Text(string="Notes")
    status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        string="Status",
        default="pending",
        required=True,
        tracking=True,
    )
    contract_id = fields.Many2one(
        "car_rental.contract",
        string="Rental Contract",
        readonly=True,
        copy=False,
    )
    approved_by = fields.Many2one(
        "res.users",
        string="Approved By",
        readonly=True,
        copy=False,
    )
    approved_at = fields.Datetime(
        string="Approved At",
        readonly=True,
        copy=False,
    )
    rejected_by = fields.Many2one(
        "res.users",
        string="Rejected By",
        readonly=True,
        copy=False,
    )
    rejected_at = fields.Datetime(
        string="Rejected At",
        readonly=True,
        copy=False,
    )
    rejection_reason = fields.Text(
        string="Rejection Reason",
        readonly=True,
        copy=False,
        tracking=True,
    )
    approval_email_sent = fields.Boolean(
        string="Approval Email Sent",
        readonly=True,
        copy=False,
    )
    rejection_email_sent = fields.Boolean(
        string="Rejection Email Sent",
        readonly=True,
        copy=False,
    )

    _sql_constraints = [
        (
            "rental_request_contract_unique",
            "UNIQUE(contract_id)",
            "A contract can only be linked to one rental request.",
        ),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("status", "pending") != "pending":
                raise UserError(_("New rental requests must start in pending status."))
            if vals.get("contract_id"):
                raise UserError(_("New rental requests cannot be linked to a contract."))
            if vals.get("name", "New") == "New":
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("car.rental.request") or "New"
                )
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get("rental_request_workflow"):
            if self._WORKFLOW_FIELDS & set(vals):
                raise UserError(
                    _(
                        "Request status and review fields can only be updated via Approve or Reject actions."
                    )
                )
            if self._PROTECTED_BOOKING_FIELDS & set(vals) and any(
                request.status != "pending" for request in self
            ):
                raise UserError(
                    _("Only pending rental requests can be modified.")
                )
        return super().write(vals)

    def unlink(self):
        if any(request.status == "approved" for request in self):
            raise UserError(_("Approved rental requests cannot be deleted."))
        return super().unlink()

    @api.constrains("start_date", "end_date")
    def _check_dates(self):
        today = fields.Date.context_today(self)
        for request in self:
            if request.start_date and request.start_date < today:
                raise ValidationError(_("Rental start date cannot be in the past."))
            if (
                request.start_date
                and request.end_date
                and request.end_date < request.start_date
            ):
                raise ValidationError(
                    _("Rental end date must be on or after the start date.")
                )

    @api.constrains("status", "rejection_reason")
    def _check_rejection_reason(self):
        for request in self:
            if (
                request.status == "rejected"
                and not (request.rejection_reason or "").strip()
            ):
                raise ValidationError(
                    _("A rejection reason is required when rejecting a rental request.")
                )

    def _check_manager(self):
        if not self.env.user.has_group("car_rental.group_rental_manager"):
            raise AccessError(
                _("Only Rental Managers can approve or reject rental requests.")
            )

    def _send_notification_email(self, template_xmlid, sent_field, label):
        self.ensure_one()
        if self[sent_field]:
            return False

        customer_email = (self.customer_id.email or "").strip()
        if not customer_email:
            self.message_post(
                body=_(
                    "%(label)s email was not sent because customer %(customer)s has no email address.",
                    label=label,
                    customer=self.customer_id.display_name,
                )
            )
            return False

        template = self.env.ref(template_xmlid, raise_if_not_found=False)
        if not template:
            self.message_post(
                body=_(
                    "%(label)s email was not sent because email template %(template)s could not be found.",
                    label=label,
                    template=template_xmlid,
                )
            )
            return False

        mail_id = template.send_mail(
            self.id,
            force_send=False,
            email_values={"email_to": customer_email},
        )
        if not mail_id:
            self.message_post(
                body=_(
                    "%(label)s email could not be queued for %(email)s.",
                    label=label,
                    email=customer_email,
                )
            )
            return False

        self.with_context(rental_request_workflow=True).write({sent_field: True})
        self.message_post(
            body=_(
                "%(label)s email queued for %(email)s.",
                label=label,
                email=customer_email,
            )
        )
        return True

    def action_open_reject_wizard(self):
        self.ensure_one()
        self._check_manager()
        if self.status != "pending":
            raise UserError(_("Only pending requests can be rejected."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Reject Rental Request"),
            "res_model": "car_rental.request.reject.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_request_id": self.id},
        }

    def action_reject(self, reason=None):
        self.ensure_one()
        self._check_manager()

        self.env.cr.execute(
            "SELECT id FROM car_rental_request WHERE id = %s FOR UPDATE",
            (self.id,),
        )
        self.invalidate_recordset()
        request = self.browse(self.id)

        if request.status != "pending":
            raise UserError(_("Only pending requests can be rejected."))
        if request.contract_id:
            raise UserError(_("A rejected request cannot have a rental contract."))

        clean_reason = (reason or "").strip()
        if not clean_reason:
            raise UserError(_("Please provide a rejection reason."))

        request.with_context(rental_request_workflow=True).write(
            {
                "status": "rejected",
                "rejection_reason": clean_reason,
                "rejected_by": self.env.user.id,
                "rejected_at": fields.Datetime.now(),
            }
        )
        request._send_notification_email(
            "car_rental.mail_template_rental_request_rejected",
            "rejection_email_sent",
            _("Rejection notification"),
        )

    def action_approve(self):
        self.ensure_one()
        self._check_manager()

        self.env.cr.execute(
            "SELECT id FROM car_rental_request WHERE id = %s FOR UPDATE",
            (self.id,),
        )
        self.invalidate_recordset()
        request = self.browse(self.id)

        if request.status == "approved":
            if request.contract_id:
                return
            raise UserError(_("This approved request has no rental contract."))
        if request.status != "pending":
            raise UserError(_("Only pending requests can be approved."))
        if request.start_date < fields.Date.context_today(request):
            raise UserError(
                _("Cannot approve a rental request whose start date is in the past.")
            )

        service = self.env["car_rental.availability"]
        service._lock_vehicles(request.vehicle_id)
        service._check_available(
            request.vehicle_id,
            request.start_date,
            request.end_date,
        )

        contract = request.contract_id.sudo()
        if not contract:
            rental_days = (request.end_date - request.start_date).days
            estimated_amount = request.vehicle_id.daily_rental_rate * rental_days
            contract = (
                self.env["car_rental.contract"]
                .sudo()
                .with_context(keep_contract_draft=True)
                .create(
                    {
                        "customer_id": request.customer_id.id,
                        "car_id": request.vehicle_id.id,
                        "start_date": request.start_date,
                        "end_date": request.end_date,
                        "notes": request.notes,
                        "remaining_amount": estimated_amount,
                        "state": "draft",
                    }
                )
            )
        elif contract.state != "draft":
            raise UserError(_("The linked rental contract is not in draft state."))

        contract._create_allocation_line()
        request.with_context(rental_request_workflow=True).write(
            {
                "status": "approved",
                "contract_id": contract.id,
                "approved_by": self.env.user.id,
                "approved_at": fields.Datetime.now(),
            }
        )
        request._send_notification_email(
            "car_rental.mail_template_rental_request_approved",
            "approval_email_sent",
            _("Approval confirmation"),
        )
