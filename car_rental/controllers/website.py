from datetime import date

from odoo import http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request


class CarRentalWebsite(http.Controller):

    @http.route("/vehicles", type="http", auth="public", website=True)
    def vehicle_listing(self, page=1, **kwargs):

        Vehicle = request.env["fleet.vehicle"].sudo()

        domain = [
            ("is_rental_vehicle", "=", True),
            ("rental_state", "=", "available"),
            ("active", "=", True),
        ]

        # Count matching vehicles
        total = Vehicle.search_count(domain)

        # Pagination configuration
        step = 9

        pager = request.website.pager(
            url="/vehicles",
            total=total,
            page=page,
            step=step,
        )

        # Fetch only the current page
        vehicles = Vehicle.search(
            domain,
            limit=step,
            offset=pager["offset"],
            order="name asc, id asc",
        )

        return request.render(
            "car_rental.vehicle_listing_template",
            {
                "vehicles": vehicles,
                "pager": pager,
            },
        )

    @http.route("/vehicles/<int:vehicle_id>", type="http", auth="public", website=True)
    def vehicle_details(self, vehicle_id, **kwargs):

        vehicle = (
            request.env["fleet.vehicle"]
            .sudo()
            .search(
                [
                    ("id", "=", vehicle_id),
                    ("is_rental_vehicle", "=", True),
                    ("active", "=", True),
                ],
                limit=1,
            )
        )

        if not vehicle:
            return request.not_found()

        return request.render(
            "car_rental.vehicle_details_template",
            {
                "vehicle": vehicle,
            },
        )

    @http.route(
        "/rental-request",
        type="http",
        auth="public",
        website=True,
        methods=["GET", "POST"],
    )
    def rental_request(self, vehicle_id=None, **kwargs):
        Vehicle = request.env["fleet.vehicle"].sudo()
        available_vehicles = Vehicle.search(
            [
                ("is_rental_vehicle", "=", True),
                ("rental_state", "=", "available"),
                ("active", "=", True),
            ],
            order="name asc",
        )

        selected_vehicle = available_vehicles.filtered(
            lambda vehicle: str(vehicle.id) == str(vehicle_id)
        )[:1]

        if request.httprequest.method == "GET":
            return request.render(
                "car_rental.rental_request_template",
                {
                    "available_vehicles": available_vehicles,
                    "selected_vehicle": selected_vehicle,
                    "form_data": {},
                    "error": kwargs.get("error"),
                    "success": False,
                },
            )

        form_data = {
            "name": request.params.get("name", "").strip(),
            "email": request.params.get("email", "").strip(),
            "phone": request.params.get("phone", "").strip(),
            "start_date": request.params.get("start_date", "").strip(),
            "end_date": request.params.get("end_date", "").strip(),
            "notes": request.params.get("notes", "").strip(),
            "vehicle_id": request.params.get("vehicle_id", "").strip(),
        }
        selected_vehicle = available_vehicles.filtered(
            lambda vehicle: str(vehicle.id) == form_data["vehicle_id"]
        )[:1]

        try:
            start_date = date.fromisoformat(form_data["start_date"])
            end_date = date.fromisoformat(form_data["end_date"])
        except ValueError:
            return request.render(
                "car_rental.rental_request_template",
                {
                    "available_vehicles": available_vehicles,
                    "selected_vehicle": selected_vehicle,
                    "form_data": form_data,
                    "error": "Please enter valid rental dates.",
                    "success": False,
                },
            )

        if not all(
            (
                form_data["name"],
                form_data["email"],
                form_data["start_date"],
                form_data["end_date"],
            )
        ):
            error = "Name, email, start date, and end date are required."
        elif start_date < date.today():
            error = "Rental start date cannot be in the past."
        elif end_date < start_date:
            error = "Rental end date must be on or after the start date."
        elif not selected_vehicle:
            error = "Please choose an available vehicle."
        else:
            error = None

        if error:
            return request.render(
                "car_rental.rental_request_template",
                {
                    "available_vehicles": available_vehicles,
                    "selected_vehicle": selected_vehicle,
                    "form_data": form_data,
                    "error": error,
                    "success": False,
                },
            )

        Partner = request.env["res.partner"].sudo()
        partner = Partner.search([("email", "=ilike", form_data["email"])], limit=1)
        if not partner:
            partner = Partner.create(
                {
                    "name": form_data["name"],
                    "email": form_data["email"],
                    "phone": form_data["phone"],
                    "is_rental_customer": True,
                }
            )

        try:
            rental_request = (
                request.env["car_rental.request"]
                .sudo()
                .create(
                    {
                        "customer_id": partner.id,
                        "vehicle_id": selected_vehicle.id,
                        "start_date": start_date,
                        "end_date": end_date,
                        "notes": form_data["notes"],
                        "status": "pending",
                    }
                )
            )
        except (ValidationError, UserError) as exc:
            return request.render(
                "car_rental.rental_request_template",
                {
                    "available_vehicles": available_vehicles,
                    "selected_vehicle": selected_vehicle,
                    "form_data": form_data,
                    "error": (
                        exc.args[0]
                        if exc.args
                        else "The rental request could not be created."
                    ),
                    "success": False,
                },
            )

        return request.render(
            "car_rental.rental_request_template",
            {
                "available_vehicles": available_vehicles,
                "selected_vehicle": selected_vehicle,
                "form_data": {},
                "request_ref": rental_request.name,
                "success": True,
            },
        )
