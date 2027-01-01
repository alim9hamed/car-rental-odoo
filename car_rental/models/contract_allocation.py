from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ContractAllocation(models.Model):
    _inherit = "car_rental.contract"

    vehicle_line_ids = fields.One2many(
        "car_rental.contract.vehicle.line",
        "contract_id",
        string="Vehicle Allocations",
        readonly=True,
    )
    has_allocation_line = fields.Boolean(compute="_compute_has_allocation_line")

    @api.depends("vehicle_line_ids.state")
    def _compute_has_allocation_line(self):
        for contract in self:
            contract.has_allocation_line = bool(
                contract.vehicle_line_ids.filtered(
                    lambda l: l.state in ("reserved", "active")
                )
            )

    def write(self, vals):
        prev_states = {c.id: c.state for c in self}
        res = super().write(vals)

        new_state = vals.get("state")
        if new_state:
            changed = self.filtered(lambda c: prev_states.get(c.id) != new_state)
            if new_state == "confirmed":
                changed._create_allocation_line()
            elif new_state == "ongoing":
                changed._activate_allocation()
            elif new_state in ("returned", "closed"):
                changed._release_allocation()
            elif new_state == "cancelled":
                changed._cancel_allocation()
        elif {"car_id", "start_date", "end_date"} & set(vals):
            self._sync_reserved_allocation()

        return res

    def _sync_reserved_allocation(self):
        """Keep the reserved allocation synced if vehicle or dates change before handover."""
        service = self.env["car_rental.availability"]
        for contract in self.filtered(lambda c: c.state in ("draft", "confirmed")):
            line = contract.vehicle_line_ids.filtered(lambda l: l.state == "reserved")[
                :1
            ]
            if not line:
                continue
            vehicles = line.vehicle_id | contract.car_id
            service._lock_vehicles(vehicles)
            line.write(
                {
                    "vehicle_id": contract.car_id.id,
                    "date_from": contract.start_date,
                    "date_to": contract.end_date,
                }
            )

    # ---- Workflow actions (also callable from UI buttons) ----

    def action_confirm(self):
        for contract in self:
            if contract.state == "confirmed":
                contract._create_allocation_line()
            else:
                contract.write({"state": "confirmed"})

    def action_start(self):
        self.write({"state": "ongoing"})

    def action_return(self):
        self.write({"state": "returned"})

    def action_cancel(self):
        self.write({"state": "cancelled"})

    def action_open_cancel_wizard(self):
        self.ensure_one()
        if self.state not in ("draft", "confirmed"):
            raise UserError(_("Only draft or confirmed contracts can be cancelled."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Cancel Contract"),
            "res_model": "rental.contract.cancel.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_contract_id": self.id},
        }

    def action_close(self):
        self.ensure_one()
        if self.state != "returned":
            raise UserError(_("Only returned contracts can be closed."))
        self.write({"state": "closed"})

    def action_open_swap_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Swap Vehicle"),
            "res_model": "car_rental.swap.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_contract_id": self.id},
        }

    # ---- Allocation helpers ----

    def _create_allocation_line(self):
        """عند Confirm: نفحص ونحجز العربية (أول allocation)."""
        service = self.env["car_rental.availability"]
        Line = self.env["car_rental.contract.vehicle.line"]
        for contract in self:
            if not contract.car_id:
                raise UserError(_("Select a vehicle first."))
            if contract.vehicle_line_ids.filtered(
                lambda l: l.state in ("reserved", "active")
            ):
                continue
            service._lock_vehicles(contract.car_id)
            service._check_available(
                contract.car_id, contract.start_date, contract.end_date
            )
            Line.create(
                {
                    "contract_id": contract.id,
                    "vehicle_id": contract.car_id.id,
                    "date_from": contract.start_date,
                    "date_to": contract.end_date,
                    "state": "reserved",
                }
            )

    def _activate_allocation(self):
        """عند Start (التسليم): نمنع لو العربية لسه عند عميل قبله."""
        service = self.env["car_rental.availability"]
        for contract in self:
            line = contract.vehicle_line_ids.filtered(lambda l: l.state == "reserved")[
                :1
            ]
            if not line:
                raise UserError(_("This contract has no reserved vehicle."))
            service._lock_vehicles(line.vehicle_id)
            service._check_handover(line.vehicle_id, line)
            line.write(
                {
                    "state": "active",
                    "actual_handover_at": fields.Datetime.now(),
                }
            )

    def _release_allocation(self):
        """عند Return: العربية رجعت."""
        for contract in self:
            contract.vehicle_line_ids.filtered(lambda l: l.state == "active").write(
                {
                    "state": "released",
                    "actual_release_at": fields.Datetime.now(),
                }
            )

    def _cancel_allocation(self):
        """عند Cancel قبل التسليم."""
        for contract in self:
            contract.vehicle_line_ids.filtered(lambda l: l.state == "reserved").write(
                {"state": "cancelled"}
            )

    # ---- Swap ----

    def action_swap_vehicle(self, new_vehicle, swap_date=None):
        self.ensure_one()
        service = self.env["car_rental.availability"]
        Line = self.env["car_rental.contract.vehicle.line"]

        old = self.vehicle_line_ids.filtered(lambda l: l.state == "active")
        if not old:
            raise UserError(_("Only a rental in progress can be swapped."))
        if new_vehicle == old.vehicle_id:
            raise UserError(_("Choose a different vehicle."))

        swap_date = swap_date or fields.Date.context_today(self)
        if swap_date < old.date_from:
            raise UserError(_("Swap date is before the allocation start."))
        new_to = max(self.end_date, swap_date)  # لو العقد متأخر نمد الفترة

        service._lock_vehicles(old.vehicle_id | new_vehicle)
        service._check_available(new_vehicle, swap_date, new_to)

        new_line = Line.create(
            {
                "contract_id": self.id,
                "vehicle_id": new_vehicle.id,
                "date_from": swap_date,
                "date_to": new_to,
                "state": "reserved",
            }
        )
        service._check_handover(new_vehicle, new_line)

        now = fields.Datetime.now()
        # لازم نقفل القديمة قبل ما نفعّل الجديدة (عربية Active واحدة بس)
        old.write({"state": "released", "actual_release_at": now, "date_to": swap_date})
        new_line.write({"state": "active", "actual_handover_at": now})
        self.car_id = new_vehicle
        self.message_post(
            body=_(
                "Vehicle swapped: %(old)s → %(new)s",
                old=old.vehicle_id.display_name,
                new=new_vehicle.display_name,
            )
        )
        return new_line
