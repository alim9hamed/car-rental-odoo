from collections import defaultdict

from odoo import api, fields, models


class MaintenanceHistoryReport(models.AbstractModel):
    _name = 'report.car_rental.report_maintenance_history'
    _description = 'Maintenance History Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Service = self.env['fleet.vehicle.log.services']

        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else False
        date_to = fields.Date.to_date(data['date_to']) if data.get('date_to') else False
        state_filter = data.get('state')
        vehicle_id = data.get('vehicle_id')

        if docids:
            services = Service.browse(docids).exists()
        else:
            domain = []
            if date_from:
                domain.append(('date', '>=', date_from))
            if date_to:
                domain.append(('date', '<=', date_to))
            if state_filter:
                domain.append(('state', '=', state_filter))
            if vehicle_id:
                domain.append(('vehicle_id', '=', vehicle_id))
            services = Service.search(domain, order='date desc, id desc')

        state_selection = dict(Service._fields['state'].selection)
        has_next_service_date = 'next_service_date' in Service._fields
        default_currency = self.env.company.currency_id

        rows = []
        total_cost = 0.0
        cancelled_count = 0
        for service in services:
            amount = service.amount or 0.0
            if service.state == 'cancelled':
                cancelled_count += 1
            else:
                total_cost += amount
            rows.append({
                'service': service,
                'currency': service.currency_id or default_currency,
                'state_label': state_selection.get(service.state, service.state or '-'),
                'next_service_date': service.next_service_date if has_next_service_date else False,
            })

        return {
            'doc_ids': services.ids,
            'doc_model': 'fleet.vehicle.log.services',
            'docs': services,
            'data': data,
            'report_date': fields.Date.context_today(self),
            'date_from': date_from,
            'date_to': date_to,
            'state_filter': state_filter,
            'state_labels': state_selection,
            'has_next_service_date': has_next_service_date,
            'default_currency': default_currency,
            'total_cost': total_cost,
            'cancelled_count': cancelled_count,
            'rows': rows,
        }


class MaintenanceCostByVehicleReport(models.AbstractModel):
    _name = 'report.car_rental.report_maintenance_cost_by_vehicle'
    _description = 'Maintenance Cost by Vehicle Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Service = self.env['fleet.vehicle.log.services']

        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else False
        date_to = fields.Date.to_date(data['date_to']) if data.get('date_to') else False
        state_filter = data.get('state')
        vehicle_id = data.get('vehicle_id')

        if docids:
            services = Service.browse(docids).exists()
        else:
            domain = [('state', '!=', 'cancelled')] if not state_filter else [('state', '=', state_filter)]
            if date_from:
                domain.append(('date', '>=', date_from))
            if date_to:
                domain.append(('date', '<=', date_to))
            if vehicle_id:
                domain.append(('vehicle_id', '=', vehicle_id))
            services = Service.search(domain, order='date desc')

        default_currency = self.env.company.currency_id
        grouped = defaultdict(lambda: {
            'vehicle': None,
            'currency': default_currency,
            'service_count': 0,
            'total_cost': 0.0,
            'last_service_date': False,
        })

        for service in services:
            vehicle = service.vehicle_id
            entry = grouped[vehicle.id]
            entry['vehicle'] = vehicle
            entry['currency'] = service.currency_id or vehicle.currency_id or default_currency
            entry['service_count'] += 1
            entry['total_cost'] += service.amount or 0.0
            if service.date and (not entry['last_service_date'] or service.date > entry['last_service_date']):
                entry['last_service_date'] = service.date

        rows = []
        grand_total = 0.0
        total_services = 0
        for entry in sorted(grouped.values(), key=lambda x: x['total_cost'], reverse=True):
            count = entry['service_count']
            total = entry['total_cost']
            entry['avg_cost'] = total / count if count else 0.0
            grand_total += total
            total_services += count
            rows.append(entry)

        state_selection = dict(Service._fields['state'].selection)

        return {
            'doc_ids': services.ids,
            'doc_model': 'fleet.vehicle.log.services',
            'docs': services,
            'data': data,
            'report_date': fields.Date.context_today(self),
            'date_from': date_from,
            'date_to': date_to,
            'state_filter': state_filter,
            'state_labels': state_selection,
            'default_currency': default_currency,
            'total_services': total_services,
            'grand_total': grand_total,
            'rows': rows,
        }
