from odoo import http
from odoo.http import request


class HomepageVehicleController(http.Controller):

    def _get_available_vehicles(self, limit=4):
        """Return active available rental vehicles."""
        Vehicle = request.env["fleet.vehicle"].sudo()
        domain = [
            ("is_rental_vehicle", "=", True),
            ("rental_state", "=", "available"),
            ("active", "=", True),
        ]
        return Vehicle.search(
            domain,
            limit=limit,
            order="name asc, id asc",
        )

    @http.route(
        "/homepage/vehicles",
        type="http",
        auth="public",
        website=True,
    )
    def homepage_vehicles(self):
        vehicles = self._get_available_vehicles(limit=4)
        return request.render(
            "car_rental.homepage_vehicle_cards",
            {"vehicles": vehicles},
        )