from datetime import timedelta

from odoo import api, fields, models


class VehicleAvailabilityReport(models.AbstractModel):
    _name = 'report.car_rental.report_vehicle_availability'
    _description = 'Vehicle Availability Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Vehicle = self.env['fleet.vehicle']
        Contract = self.env['car_rental.contract']
        Maintenance = self.env['fleet.vehicle.log.services']

        today = fields.Date.context_today(self)
        date_from = fields.Date.to_date(data.get('date_from')) if data.get('date_from') else False
        date_to = fields.Date.to_date(data.get('date_to')) if data.get('date_to') else False
        state_filter = data.get('state') or data.get('rental_state')
        vehicle_id = data.get('vehicle_id')

        if date_from and date_to:
            check_from, check_to = (date_to, date_from) if date_to < date_from else (date_from, date_to)
        elif date_from:
            check_from = check_to = date_from
        elif date_to:
            check_from = check_to = date_to
        else:
            check_from = check_to = today

        if docids:
            vehicles = Vehicle.browse(docids).exists()
        else:
            domain = [('is_rental_vehicle', '=', True)]
            if vehicle_id:
                domain.append(('id', '=', vehicle_id))
            vehicles = Vehicle.search(domain, order='rental_ref, name')

        vehicle_ids = vehicles.ids
        running_maintenance_ids = set(
            Maintenance.search([
                ('vehicle_id', 'in', vehicle_ids),
                ('state', '=', 'running'),
            ]).mapped('vehicle_id').ids
        ) if vehicle_ids else set()

        state_selection = dict(Vehicle._fields['rental_state'].selection)
        summary = {
            'total': 0,
            'available': 0,
            'reserved': 0,
            'rented': 0,
            'maintenance': 0,
            'out_of_service': 0,
        }

        rows = []
        included_vehicles = Vehicle.browse()
        default_currency = self.env.company.currency_id

        for vehicle in vehicles:
            ongoing_contracts = Contract.search([
                ('car_id', '=', vehicle.id),
                ('state', '=', 'ongoing'),
                ('start_date', '<=', check_to),
            ]).filtered(
                lambda c: (max(c.end_date, today) if c.end_date else today) >= check_from
            )
            confirmed_contracts = Contract.search([
                ('car_id', '=', vehicle.id),
                ('state', '=', 'confirmed'),
                ('start_date', '<=', check_to),
                ('end_date', '>=', check_from),
            ])
            conflicting = ongoing_contracts | confirmed_contracts

            if vehicle.out_of_service:
                effective_state = 'out_of_service'
            elif vehicle.id in running_maintenance_ids:
                effective_state = 'maintenance'
            elif ongoing_contracts:
                effective_state = 'rented'
            elif confirmed_contracts:
                effective_state = 'reserved'
            else:
                effective_state = 'available'

            if state_filter and effective_state != state_filter:
                continue

            is_available = effective_state == 'available'
            summary['total'] += 1
            summary[effective_state] += 1
            included_vehicles |= vehicle

            rows.append({
                'vehicle': vehicle,
                'currency': vehicle.currency_id or default_currency,
                'state': effective_state,
                'state_label': state_selection.get(effective_state, effective_state),
                'is_available': is_available,
                'conflicting_contracts': conflicting,
            })

        return {
            'doc_ids': included_vehicles.ids,
            'doc_model': 'fleet.vehicle',
            'docs': included_vehicles,
            'data': data,
            'report_date': today,
            'date_from': check_from,
            'date_to': check_to,
            'state_filter': state_filter,
            'state_labels': state_selection,
            'summary': summary,
            'rows': rows,
        }


class FleetUtilizationReport(models.AbstractModel):
    _name = 'report.car_rental.report_fleet_utilization'
    _description = 'Fleet Utilization Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Vehicle = self.env['fleet.vehicle']
        Contract = self.env['car_rental.contract']

        today = fields.Date.context_today(self)
        date_from = (
            fields.Date.to_date(data['date_from'])
            if data.get('date_from')
            else today.replace(day=1)
        )
        date_to = (
            fields.Date.to_date(data['date_to'])
            if data.get('date_to')
            else today
        )
        if date_to < date_from:
            date_from, date_to = date_to, date_from

        # Inclusive day count convention (matches PRD sample assumption)
        period_days = (date_to - date_from).days + 1

        state_filter = data.get('state') or data.get('rental_state')
        vehicle_id = data.get('vehicle_id')

        if docids:
            vehicles = Vehicle.browse(docids).exists()
        else:
            domain = [('is_rental_vehicle', '=', True)]
            if state_filter:
                domain.append(('rental_state', '=', state_filter))
            if vehicle_id:
                domain.append(('id', '=', vehicle_id))
            vehicles = Vehicle.search(domain, order='rental_ref, name')

        state_selection = dict(Vehicle._fields['rental_state'].selection)
        rows = []
        total_rented_days = 0
        total_available_days = 0

        for vehicle in vehicles:
            contracts = Contract.search([
                ('car_id', '=', vehicle.id),
                ('state', 'in', ('confirmed', 'ongoing', 'returned', 'closed')),
                ('start_date', '<=', date_to),
                '|',
                ('end_date', '>=', date_from),
                '|',
                ('actual_return_date', '>=', date_from),
                ('state', '=', 'ongoing'),
            ])

            intervals = []
            matched_contracts = Contract.browse()
            for contract in contracts:
                if contract.state == 'ongoing':
                    c_end = max(contract.end_date, today) if contract.end_date else today
                else:
                    c_end = contract.actual_return_date or contract.end_date
                if not contract.start_date or not c_end:
                    continue
                overlap_start = max(contract.start_date, date_from)
                overlap_end = min(c_end, date_to)
                if overlap_end >= overlap_start:
                    matched_contracts |= contract
                    intervals.append((overlap_start, overlap_end))

            # Merge overlapping intervals so the same day is never counted twice
            rented_days = 0
            if intervals:
                intervals.sort()
                cur_start, cur_end = intervals[0]
                for start, end in intervals[1:]:
                    if start <= cur_end + timedelta(days=1):
                        cur_end = max(cur_end, end)
                    else:
                        rented_days += (cur_end - cur_start).days + 1
                        cur_start, cur_end = start, end
                rented_days += (cur_end - cur_start).days + 1

            # An out-of-service vehicle contributes 0 available days and must not add rented days
            if vehicle.out_of_service:
                available_days = 0
                rented_days = 0
                utilization_pct = 0.0
            else:
                available_days = period_days
                utilization_pct = (
                    (rented_days / available_days) * 100.0
                    if available_days > 0
                    else 0.0
                )

            total_rented_days += rented_days
            total_available_days += available_days

            rows.append({
                'vehicle': vehicle,
                'state_label': state_selection.get(vehicle.rental_state, vehicle.rental_state or '-'),
                'contract_count': len(matched_contracts),
                'rented_days': rented_days,
                'available_days': available_days,
                'utilization_pct': utilization_pct,
            })

        overall_utilization = (
            (total_rented_days / total_available_days) * 100.0
            if total_available_days > 0
            else 0.0
        )

        return {
            'doc_ids': vehicles.ids,
            'doc_model': 'fleet.vehicle',
            'docs': vehicles,
            'data': data,
            'report_date': today,
            'date_from': date_from,
            'date_to': date_to,
            'period_days': period_days,
            'rows': rows,
            'totals': {
                'vehicle_count': len(vehicles),
                'rented_days': total_rented_days,
                'available_days': total_available_days,
                'utilization_pct': overall_utilization,
            },
        }
