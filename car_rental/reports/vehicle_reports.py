from odoo import api, fields, models


class VehicleAvailabilityReport(models.AbstractModel):
    _name = 'report.car_rental.report_vehicle_availability'
    _description = 'Vehicle Availability Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Vehicle = self.env['fleet.vehicle']
        Contract = self.env['car_rental.contract']

        date_from = fields.Date.to_date(data.get('date_from')) if data.get('date_from') else False
        date_to = fields.Date.to_date(data.get('date_to')) if data.get('date_to') else False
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
        summary = {
            'total': len(vehicles),
            'available': 0,
            'reserved': 0,
            'rented': 0,
            'maintenance': 0,
            'out_of_service': 0,
        }

        rows = []
        default_currency = self.env.company.currency_id
        for vehicle in vehicles:
            state = vehicle.rental_state or 'available'
            if state in summary:
                summary[state] += 1

            conflicting = Contract.browse()
            period_available = vehicle.is_available
            if date_from and date_to:
                conflicting = Contract.search([
                    ('car_id', '=', vehicle.id),
                    ('state', 'in', ('confirmed', 'ongoing')),
                    ('start_date', '<=', date_to),
                    ('end_date', '>=', date_from),
                ])
                period_available = (
                    not vehicle.out_of_service
                    and state not in ('maintenance', 'out_of_service')
                    and not conflicting
                )

            rows.append({
                'vehicle': vehicle,
                'currency': vehicle.currency_id or default_currency,
                'state_label': state_selection.get(state, state),
                'is_available': vehicle.is_available,
                'period_available': period_available,
                'conflicting_contracts': conflicting,
            })

        return {
            'doc_ids': vehicles.ids,
            'doc_model': 'fleet.vehicle',
            'docs': vehicles,
            'data': data,
            'report_date': fields.Date.context_today(self),
            'date_from': date_from,
            'date_to': date_to,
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
        # TODO: Confirm approved Fleet Utilization formula (including out-of-service /
        # maintenance day exclusion and inclusive vs exclusive day count) before final delivery.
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
                ('end_date', '>=', date_from),
            ])

            rented_days = 0
            for contract in contracts:
                c_end = contract.actual_return_date or contract.end_date
                overlap_start = max(contract.start_date, date_from)
                overlap_end = min(c_end, date_to) if c_end else date_to
                if overlap_end >= overlap_start:
                    rented_days += (overlap_end - overlap_start).days + 1

            # Provisional: cap rented_days at period_days if contracts overlap
            rented_days = min(rented_days, period_days)
            available_days = 0 if vehicle.out_of_service else period_days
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
                'contract_count': len(contracts),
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
