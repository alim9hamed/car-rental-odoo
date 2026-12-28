from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError

FINANCIAL_GROUPS = (
    'car_rental.group_agent',
    'car_rental.group_rental_cashier',
    'car_rental.group_rental_manager',
    'car_rental.group_rental_admin',
    'base.group_system',
)


def _user_can_view_finance(env):
    return any(env.user.has_group(group) for group in FINANCIAL_GROUPS)


class RentalContractsReport(models.AbstractModel):
    _name = 'report.car_rental.report_rental_contracts'
    _description = 'Rental Contracts Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Contract = self.env['car_rental.contract']

        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else False
        date_to = fields.Date.to_date(data['date_to']) if data.get('date_to') else False
        if date_from and date_to and date_to < date_from:
            date_from, date_to = date_to, date_from
        state_filter = data.get('state')
        customer_id = data.get('customer_id')
        vehicle_id = data.get('vehicle_id')

        if docids:
            contracts = Contract.browse(docids).exists()
        else:
            domain = []
            if date_from:
                domain.append(('end_date', '>=', date_from))
            if date_to:
                domain.append(('start_date', '<=', date_to))
            if state_filter:
                domain.append(('state', '=', state_filter))
            if customer_id:
                domain.append(('customer_id', '=', customer_id))
            if vehicle_id:
                domain.append(('car_id', '=', vehicle_id))
            contracts = Contract.search(domain, order='start_date desc, name desc')

        state_selection = dict(Contract._fields['state'].selection)
        can_view_finance = _user_can_view_finance(self.env)
        default_currency = self.env.company.currency_id
        Payment = self.env['car_rental.payment']
        Settlement = self.env['car_rental.deposit.settlement']
        has_final = 'final_amount' in Contract._fields
        has_paid = 'paid_amount' in Contract._fields

        rows = []
        for contract in contracts:
            final_amount = None
            remaining_amount = None
            if can_view_finance:
                final_amount = (
                    (contract.final_amount or 0.0)
                    if has_final
                    else ((contract.price or 0.0) + (contract.extra_charges or 0.0))
                )
                if has_paid:
                    paid_amount = contract.paid_amount or 0.0
                else:
                    paid_amount = sum(Payment.search([
                        ('contract_id', '=', contract.id),
                        ('state', '=', 'confirmed'),
                        ('payment_type', '!=', 'deposit'),
                    ]).mapped('amount'))
                approved_settlements = Settlement.search([
                    ('contract_id', '=', contract.id),
                    ('bucket', '=', 'deposit'),
                    ('state', '=', 'approved'),
                ])
                applied_rental = sum(approved_settlements.filtered(
                    lambda s: s.transaction_type == 'apply' and s.deduction_id.deduction_type == 'rental_balance'
                ).mapped('amount'))
                reversed_rental = sum(approved_settlements.filtered(
                    lambda s: (
                        s.transaction_type == 'reversal'
                        and s.reversal_of_id.transaction_type == 'apply'
                        and s.reversal_of_id.deduction_id.deduction_type == 'rental_balance'
                    )
                ).mapped('amount'))
                remaining_amount = final_amount - paid_amount - (applied_rental - reversed_rental)
            rows.append({
                'contract': contract,
                'currency': contract.currency_id or default_currency,
                'state_label': state_selection.get(contract.state, contract.state or '-'),
                'final_amount': final_amount,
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
            'state_filter': state_filter,
            'state_labels': state_selection,
            'can_view_finance': can_view_finance,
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
        if date_to < date_from:
            date_from, date_to = date_to, date_from
        customer_id = data.get('customer_id')
        vehicle_id = data.get('vehicle_id')

        if docids:
            contracts = Contract.browse(docids).exists().filtered(
                lambda c: c.state == 'ongoing' and c.end_date and date_from <= c.end_date <= date_to
            )
        else:
            domain = [
                ('end_date', '>=', date_from),
                ('end_date', '<=', date_to),
                ('state', '=', 'ongoing'),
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
        if date_from and date_to and date_to < date_from:
            date_from, date_to = date_to, date_from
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
        if not _user_can_view_finance(self.env):
            raise AccessError(_("You do not have permission to view financial reports."))

        data = data or {}
        Contract = self.env['car_rental.contract']
        Payment = self.env['car_rental.payment']
        Settlement = self.env['car_rental.deposit.settlement']

        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else False
        date_to = fields.Date.to_date(data['date_to']) if data.get('date_to') else False
        if date_from and date_to and date_to < date_from:
            date_from, date_to = date_to, date_from
        state_filter = data.get('state')
        customer_id = data.get('customer_id')
        vehicle_id = data.get('vehicle_id')
        only_outstanding = data.get('only_outstanding', True)

        if docids:
            contracts = Contract.browse(docids).exists().filtered(
                lambda c: c.state not in ('draft', 'cancelled')
            )
        else:
            domain = [('state', 'not in', ('draft', 'cancelled'))]
            if date_from:
                domain.append(('end_date', '>=', date_from))
            if date_to:
                domain.append(('start_date', '<=', date_to))
            if state_filter:
                domain.append(('state', '=', state_filter))
            if customer_id:
                domain.append(('customer_id', '=', customer_id))
            if vehicle_id:
                domain.append(('car_id', '=', vehicle_id))
            contracts = Contract.search(domain, order='start_date desc, name desc')

        state_selection = dict(Contract._fields['state'].selection)
        default_currency = self.env.company.currency_id
        has_final = 'final_amount' in Contract._fields
        has_paid = 'paid_amount' in Contract._fields

        included_contracts = Contract.browse()
        rows = []
        total_final = 0.0
        total_paid = 0.0
        total_deposit_held = 0.0
        total_remaining = 0.0

        for contract in contracts:
            confirmed_payments = Payment.search([
                ('contract_id', '=', contract.id),
                ('state', '=', 'confirmed'),
            ])
            final_amount = (
                (contract.final_amount or 0.0)
                if has_final
                else ((contract.price or 0.0) + (contract.extra_charges or 0.0))
            )
            paid_amount = (
                (contract.paid_amount or 0.0)
                if has_paid
                else sum(confirmed_payments.filtered(lambda p: p.payment_type != 'deposit').mapped('amount'))
            )

            deposit_received = sum(
                confirmed_payments.filtered(lambda p: p.payment_type == 'deposit').mapped('amount')
            )
            approved_settlements = Settlement.search([
                ('contract_id', '=', contract.id),
                ('bucket', '=', 'deposit'),
                ('state', '=', 'approved'),
            ])
            deposit_spent = sum(
                approved_settlements.filtered(lambda m: m.transaction_type in ('apply', 'refund')).mapped('amount')
            )
            deposit_restored = sum(
                approved_settlements.filtered(lambda m: m.transaction_type == 'reversal').mapped('amount')
            )
            deposit_held = deposit_received - deposit_spent + deposit_restored

            applied_rental = sum(approved_settlements.filtered(
                lambda s: s.transaction_type == 'apply' and s.deduction_id.deduction_type == 'rental_balance'
            ).mapped('amount'))
            reversed_rental = sum(approved_settlements.filtered(
                lambda s: (
                    s.transaction_type == 'reversal'
                    and s.reversal_of_id.transaction_type == 'apply'
                    and s.reversal_of_id.deduction_id.deduction_type == 'rental_balance'
                )
            ).mapped('amount'))
            remaining_amount = final_amount - paid_amount - (applied_rental - reversed_rental)

            if only_outstanding and remaining_amount <= 0:
                continue

            included_contracts |= contract
            total_final += final_amount
            total_paid += paid_amount
            total_deposit_held += deposit_held
            total_remaining += remaining_amount

            rows.append({
                'contract': contract,
                'currency': contract.currency_id or default_currency,
                'state_label': state_selection.get(contract.state, contract.state or '-'),
                'final_amount': final_amount,
                'paid_amount': paid_amount,
                'deposit_held': deposit_held,
                'remaining_amount': remaining_amount,
            })

        return {
            'doc_ids': included_contracts.ids,
            'doc_model': 'car_rental.contract',
            'docs': included_contracts,
            'data': data,
            'report_date': fields.Date.context_today(self),
            'date_from': date_from,
            'date_to': date_to,
            'default_currency': default_currency,
            'rows': rows,
            'totals': {
                'final_amount': total_final,
                'paid_amount': total_paid,
                'deposit_held': total_deposit_held,
                'remaining_amount': total_remaining,
            },
        }
