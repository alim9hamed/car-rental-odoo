from odoo import http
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