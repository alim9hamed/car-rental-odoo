from datetime import date

from odoo import fields, http
from odoo.exceptions import ValidationError
from odoo.http import request


class CarRentalAPI(http.Controller):
    @http.route('/api/vehicles/list', type='json', auth='public', methods=['POST'], csrf=False)
    def list_vehicles(self, **kwargs):
        domain = [
            ('is_rental_vehicle', '=', True),
            ('is_available', '=', True),
        ]

        min_price = float(kwargs.get('min_price') or 0)
        max_price = float(kwargs.get('max_price') or 0)
        if min_price > 0:
            domain.append(('daily_rental_rate', '>=', min_price))
        if max_price > 0:
            domain.append(('daily_rental_rate', '<=', max_price))

        vehicles = request.env['fleet.vehicle'].sudo().search(
            domain, order='daily_rental_rate desc'
        )

        data = [{
            'id': vehicle.id,
            'name': vehicle.name,
            'brand': vehicle.model_id.brand_id.name,
            'model': vehicle.model_id.name,
            'model_year': vehicle.model_year,
            'color': vehicle.color,
            'seats': vehicle.seats,
            'doors': vehicle.doors,
            'transmission': vehicle.transmission,
            'fuel_type': vehicle.fuel_type,
            'daily_rental_rate': vehicle.daily_rental_rate,
            'currency': vehicle.currency_id.name,
            'currency_symbol': vehicle.currency_id.symbol,
        } for vehicle in vehicles]

        return {'status': 'success', 'count': len(data), 'data': data}

    @http.route('/api/rental/book', type='json', auth='public', methods=['POST'], csrf=False)
    def book_rental(self, **kwargs):
        required_fields = [
            'customer_name', 'email', 'phone', 'vehicle_id', 'start_date', 'end_date',
        ]
        missing_fields = [field for field in required_fields if not kwargs.get(field)]
        if missing_fields:
            return {
                'status': 'error',
                'message': 'Missing required fields: %s' % ', '.join(missing_fields),
            }
        customer_fields = ('customer_name', 'email', 'phone')
        if not all(
            isinstance(kwargs[field], str) and kwargs[field].strip()
            for field in customer_fields
        ):
            return {'status': 'error', 'message': 'Customer details must be non-empty text.'}
        if isinstance(kwargs['vehicle_id'], bool):
            return {'status': 'error', 'message': 'vehicle_id must be an integer.'}

        try:
            vehicle_id = int(kwargs['vehicle_id'])
            start_date = date.fromisoformat(kwargs['start_date'])
            end_date = date.fromisoformat(kwargs['end_date'])
        except (TypeError, ValueError):
            return {
                'status': 'error',
                'message': 'vehicle_id must be an integer and dates must use YYYY-MM-DD format.',
            }
        if vehicle_id <= 0:
            return {'status': 'error', 'message': 'vehicle_id must be a positive integer.'}
        if start_date < fields.Date.context_today(request.env.user):
            return {'status': 'error', 'message': 'Rental start date cannot be in the past.'}
        if end_date < start_date:
            return {
                'status': 'error',
                'message': 'End date must be on or after start date.',
            }

        vehicle = request.env['fleet.vehicle'].sudo().browse(vehicle_id).exists()
        if not vehicle or not vehicle.is_rental_vehicle:
            return {'status': 'error', 'message': 'The selected rental vehicle was not found.'}

        availability = request.env['car_rental.availability'].sudo()
        try:
            availability._lock_vehicles(vehicle)
            availability._check_available(vehicle, start_date, end_date)
        except ValidationError:
            return {
                'status': 'error',
                'message': 'Vehicle is not available for these dates.',
            }

        partner_model = request.env['res.partner'].sudo()
        email = kwargs['email'].strip().lower()
        customer = partner_model.search([('email', '=', email)], limit=1)
        if not customer:
            customer = partner_model.create({
                'name': kwargs['customer_name'].strip(),
                'email': email,
                'phone': kwargs['phone'].strip(),
                'is_rental_customer': True,
            })

        contract = request.env['car_rental.contract'].sudo().create({
            'customer_id': customer.id,
            'car_id': vehicle.id,
            'start_date': start_date,
            'end_date': end_date,
            'remaining_amount': vehicle.daily_rental_rate * (end_date - start_date).days,
        })
        contract.action_confirm()

        return {
            'status': 'success',
            'booking_reference': contract.name,
            'state': contract.state,
        }
