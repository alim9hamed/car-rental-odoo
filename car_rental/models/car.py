from odoo import models, fields, api
from odoo.exceptions import AccessError, ValidationError


class Car(models.Model):
    _inherit = "fleet.vehicle"

    license_plate = fields.Char(copy=False, required=True)

    rental_ref = fields.Char(string="Reference", readonly=True, copy=False)
    agent_id = fields.Many2one(
        "res.users",
        string="Rental Agent",
        index=True,
    )
    is_rental_vehicle = fields.Boolean(string="Rental Vehicle")
    daily_rental_rate = fields.Monetary(string="Daily Rate")
    out_of_service = fields.Boolean(string="Out of Service")
    rental_state = fields.Selection(
        [
            ("available", "Available"),
            ("reserved", "Reserved"),
            ("rented", "Rented"),
            ("maintenance", "Maintenance"),
            ("out_of_service", "Out of Service"),
        ],
        string="Rental Status",
        default="available",
        readonly=True,
    )
    is_available = fields.Boolean(compute="_compute_is_available", store=True)
    contract_ids = fields.One2many(
        "car_rental.contract",
        "car_id",
        string="Rental History",
    )

    @api.model_create_multi
    def create(self, vals_list):
        is_manager = self.env.user.has_group("car_rental.group_vehicle_manager")
        for vals in vals_list:
            if not is_manager:
                vals["agent_id"] = self.env.uid
            if not vals.get("rental_ref"):
                vals["rental_ref"] = self.env["ir.sequence"].next_by_code(
                    "car.rental.car"
                )
        records = super().create(vals_list)
        records._update_rental_state()
        return records

    @api.depends("out_of_service", "rental_state")
    def _compute_is_available(self):
        for car in self:
            car.is_available = (
                not car.out_of_service and car.rental_state == "available"
            )

    def write(self, vals):
        if "agent_id" in vals and not self.env.user.has_group(
            "car_rental.group_vehicle_manager"
        ):
            raise AccessError("Only a Vehicle Manager can reassign a rental agent.")
        result = super().write(vals)
        if "out_of_service" in vals:
            self._update_rental_state()
        return result

    @api.model
    def _cron_update_rental_states(self):
        """Daily scheduled action (and upgrade hook) to refresh rental_state for all vehicles."""
        self.sudo().search([])._update_rental_state()

    def _update_rental_state(self):
        """Single source of truth for fleet.vehicle.rental_state.

        Priority:
          1. out_of_service flag -> out_of_service
          2. maintenance record in running -> maintenance
          3. any ongoing contract (even if overdue) -> rented
          4. confirmed contract where start_date <= today <= end_date -> reserved
          5. otherwise -> available
        """
        vehicles = self.sudo()
        if not vehicles:
            return

        today = fields.Date.context_today(self)
        vehicle_ids = vehicles.ids
        Contract = self.env["car_rental.contract"].sudo()

        maintenance_ids = set(
            self.env["fleet.vehicle.log.services"]
            .sudo()
            .search(
                [
                    ("vehicle_id", "in", vehicle_ids),
                    ("state", "=", "running"),
                ]
            )
            .mapped("vehicle_id")
            .ids
        )
        rented_ids = set(
            Contract.search(
                [
                    ("car_id", "in", vehicle_ids),
                    ("state", "=", "ongoing"),
                ]
            )
            .mapped("car_id")
            .ids
        )
        reserved_ids = set(
            Contract.search(
                [
                    ("car_id", "in", vehicle_ids),
                    ("state", "=", "confirmed"),
                    ("start_date", "<=", today),
                    ("end_date", ">=", today),
                ]
            )
            .mapped("car_id")
            .ids
        )

        to_update = {
            "out_of_service": [],
            "maintenance": [],
            "rented": [],
            "reserved": [],
            "available": [],
        }
        for vehicle in vehicles:
            if vehicle.out_of_service:
                target_state = "out_of_service"
            elif vehicle.id in maintenance_ids:
                target_state = "maintenance"
            elif vehicle.id in rented_ids:
                target_state = "rented"
            elif vehicle.id in reserved_ids:
                target_state = "reserved"
            else:
                target_state = "available"

            if vehicle.rental_state != target_state:
                to_update[target_state].append(vehicle.id)

        for state, ids in to_update.items():
            if ids:
                vehicles.browse(ids).write({"rental_state": state})

    # Keep letters and numbers only: "abc-123" -> "ABC123"
    def _normalize(self, value):
        return "".join(c for c in value or "" if c.isalnum()).upper()

    @api.constrains("license_plate", "is_rental_vehicle")
    def _check_license_plate(self):
        for car in self:
            plate = self._normalize(car.license_plate)
            if car.is_rental_vehicle and not plate:
                raise ValidationError("Plate number is required for rental vehicles.")
            if not plate:
                continue
            others = self.with_context(active_test=False).search([("id", "!=", car.id)])
            for other in others:
                if self._normalize(other.license_plate) == plate:
                    raise ValidationError("This plate number already exists.")

    @api.constrains("vin_sn")
    def _check_vin(self):
        for car in self:
            vin = self._normalize(car.vin_sn)
            if not vin:
                continue
            others = self.with_context(active_test=False).search([("id", "!=", car.id)])
            for other in others:
                if self._normalize(other.vin_sn) == vin:
                    raise ValidationError("This VIN already exists.")

    @api.constrains("daily_rental_rate")
    def _check_daily_rental_rate(self):
        for car in self:
            if car.daily_rental_rate < 0:
                raise ValidationError("Daily rate cannot be below zero.")
