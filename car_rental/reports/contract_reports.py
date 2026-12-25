from datetime import timedelta

from odoo import api, fields, models


class RentalContractsReport(models.AbstractModel):
    _name = 'report.car_rental.report_rental_contracts'
    _description = 'Rental Contracts Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Contract = self.env['car_rental.contract']

        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else False
        date_to = fields.Date.to_date(data['date_to']) if data.get('date_to') else False
        state_filter = data.get('state')
        customer_id = data.get('customer_id')
        vehicle_id = data.get('vehicle_id')

        if docids:
            contracts = Contract.browse(docids).exists()
        else:
            domain = []
            if date_from:
                domain.append(('start_date', '>=', date_from))
            if date_to:
                domain.append(('end_date', '<=', date_to))
            if state_filter:
                domain.append(('state', '=', state_filter))
            if customer_id:
                domain.append(('customer_id', '=', customer_id))
            if vehicle_id:
                domain.append(('car_id', '=', vehicle_id))
            contracts = Contract.search(domain, order='start_date desc, name desc')

        state_selection = dict(Contract._fields['state'].selection)
        # TODO: Once contract finance fields are added to car_rental.contract, these read automatically.
        has_final = 'final_amount' in Contract._fields
        has_remaining = 'remaining_amount' in Contract._fields
        has_finance_fields = has_final or has_remaining

        default_currency = self.env.company.currency_id
        rows = []
        for contract in contracts:
            rows.append({
                'contract': contract,
                'currency': contract.currency_id or default_currency,
                'state_label': state_selection.get(contract.state, contract.state or '-'),
                'final_amount': contract.final_amount if has_final else None,
                'remaining_amount': contract.remaining_amount if has_remaining else None,
            })

        return {
            'doc_ids': contracts.ids,
            'doc_model': 'car_rental.contract',
            'docs': contracts,
            'data': data,
            'report_date': fields.Date.context_today(self),
            'date_from': date_from,
            'date_to': date_to,
            'state_filter': state_filter,
            'state_labels': state_selection,
            'has_finance_fields': has_finance_fields,
            'rows': rows,
        }


class UpcomingReturnsReport(models.AbstractModel):
    _name = 'report.car_rental.report_upcoming_returns'
    _description = 'Upcoming Returns Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Contract = self.env['car_rental.contract']

        today = fields.Date.context_today(self)
        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else today
        date_to = (
            fields.Date.to_date(data['date_to'])
            if data.get('date_to')
            else today + timedelta(days=7)
        )
        state_filter = data.get('state')
        customer_id = data.get('customer_id')
        vehicle_id = data.get('vehicle_id')

        if docids:
            contracts = Contract.browse(docids).exists().filtered(
                lambda c: c.state == 'ongoing' and c.end_date and date_from <= c.end_date <= date_to
            )
            if not contracts:
                # Fallback to explicitly selected records if user selected specific contracts
                contracts = Contract.browse(docids).exists()
        else:
            domain = [
                ('end_date', '>=', date_from),
                ('end_date', '<=', date_to),
                ('state', '=', state_filter if state_filter else 'ongoing'),
            ]
            if customer_id:
                domain.append(('customer_id', '=', customer_id))
            if vehicle_id:
                domain.append(('car_id', '=', vehicle_id))
            contracts = Contract.search(domain, order='end_date asc, name asc')

        state_selection = dict(Contract._fields['state'].selection)
        rows = []
        for contract in contracts:
            days_remaining = (contract.end_date - today).days if contract.end_date else 0
            rows.append({
                'contract': contract,
                'state_label': state_selection.get(contract.state, contract.state or '-'),
                'days_remaining': days_remaining,
            })

        return {
            'doc_ids': contracts.ids,
            'doc_model': 'car_rental.contract',
            'docs': contracts,
            'data': data,
            'report_date': today,
            'date_from': date_from,
            'date_to': date_to,
            'rows': rows,
        }


class OverdueRentalsReport(models.AbstractModel):
    _name = 'report.car_rental.report_overdue_rentals'
    _description = 'Overdue Rentals Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Contract = self.env['car_rental.contract']

        today = fields.Date.context_today(self)
        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else False
        date_to = fields.Date.to_date(data['date_to']) if data.get('date_to') else False
        customer_id = data.get('customer_id')
        vehicle_id = data.get('vehicle_id')

        if docids:
            contracts = Contract.browse(docids).exists().filtered(
                lambda c: c.state == 'ongoing' and c.end_date and c.end_date < today and not c.actual_return_date
            )
        else:
            domain = [
                ('state', '=', 'ongoing'),
                ('end_date', '<', today),
                ('actual_return_date', '=', False),
            ]
            if date_from:
                domain.append(('end_date', '>=', date_from))
            if date_to:
                domain.append(('end_date', '<=', date_to))
            if customer_id:
                domain.append(('customer_id', '=', customer_id))
            if vehicle_id:
                domain.append(('car_id', '=', vehicle_id))
            contracts = Contract.search(domain, order='end_date asc, name asc')

        state_selection = dict(Contract._fields['state'].selection)
        rows = []
        for contract in contracts:
            days_overdue = (today - contract.end_date).days if contract.end_date else 0
            rows.append({
                'contract': contract,
                'state_label': state_selection.get(contract.state, contract.state or '-'),
                'days_overdue': max(days_overdue, 0),
            })

        return {
            'doc_ids': contracts.ids,
            'doc_model': 'car_rental.contract',
            'docs': contracts,
            'data': data,
            'report_date': today,
            'date_from': date_from,
            'date_to': date_to,
            'rows': rows,
        }


class OutstandingBalancesReport(models.AbstractModel):
    _name = 'report.car_rental.report_outstanding_balances'
    _description = 'Outstanding Balances Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Contract = self.env['car_rental.contract']
        Payment = self.env['car_rental.payment']

        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else False
        date_to = fields.Date.to_date(data['date_to']) if data.get('date_to') else False
        state_filter = data.get('state')
        customer_id = data.get('customer_id')
        vehicle_id = data.get('vehicle_id')

        if docids:
            contracts = Contract.browse(docids).exists()
        else:
            domain = [('state', '!=', 'cancelled')]
            if date_from:
                domain.append(('start_date', '>=', date_from))
            if date_to:
                domain.append(('end_date', '<=', date_to))
            if state_filter:
                domain.append(('state', '=', state_filter))
            if customer_id:
                domain.append(('customer_id', '=', customer_id))
            if vehicle_id:
                domain.append(('car_id', '=', vehicle_id))
            contracts = Contract.search(domain, order='start_date desc, name desc')

        # TODO: Once contract_finance fields (final_amount, paid_amount, remaining_amount)
        # are added to car_rental.contract, these read directly from the contract records.
        has_final = 'final_amount' in Contract._fields
        has_paid = 'paid_amount' in Contract._fields
        has_remaining = 'remaining_amount' in Contract._fields
        has_contract_finance_fields = has_final and has_paid and has_remaining

        state_selection = dict(Contract._fields['state'].selection)
        default_currency = self.env.company.currency_id

        rows = []
        total_final = 0.0
        total_paid = 0.0
        total_remaining = 0.0

        for contract in contracts:
            final_amount = contract.final_amount if has_final else None
            if has_paid:
                paid_amount = contract.paid_amount
            else:
                confirmed_payments = Payment.search([
                    ('contract_id', '=', contract.id),
                    ('state', '=', 'confirmed'),
                ])
                paid_amount = sum(confirmed_payments.mapped('amount'))
            remaining_amount = contract.remaining_amount if has_remaining else None

            if has_remaining and not docids and data.get('only_outstanding', True):
                if (remaining_amount or 0.0) <= 0:
                    continue

            if final_amount is not None:
                total_final += final_amount
            total_paid += paid_amount or 0.0
            if remaining_amount is not None:
                total_remaining += remaining_amount

            rows.append({
                'contract': contract,
                'currency': contract.currency_id or default_currency,
                'state_label': state_selection.get(contract.state, contract.state or '-'),
                'final_amount': final_amount,
                'paid_amount': paid_amount,
                'remaining_amount': remaining_amount,
            })

        return {
            'doc_ids': contracts.ids,
            'doc_model': 'car_rental.contract',
            'docs': contracts,
            'data': data,
            'report_date': fields.Date.context_today(self),
            'date_from': date_from,
            'date_to': date_to,
            'has_final_amount': has_final,
            'has_remaining_amount': has_remaining,
            'has_contract_finance_fields': has_contract_finance_fields,
            'default_currency': default_currency,
            'rows': rows,
            'totals': {
                'final_amount': total_final,
                'paid_amount': total_paid,
                'remaining_amount': total_remaining,
            },
        }
