from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from .contract_reports import _user_can_view_finance


class DepositSettlementReport(models.AbstractModel):
    _name = 'report.car_rental.report_deposit_settlement'
    _description = 'Deposit Refund / Application Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        if not _user_can_view_finance(self.env):
            raise AccessError(_("You do not have permission to view financial reports."))

        data = data or {}
        Settlement = self.env['car_rental.deposit.settlement']
        Payment = self.env['car_rental.payment']
        Deduction = self.env['car_rental.deposit.deduction']

        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else False
        date_to = fields.Date.to_date(data['date_to']) if data.get('date_to') else False
        if date_from and date_to and date_to < date_from:
            date_from, date_to = date_to, date_from
        state_filter = data.get('state')
        transaction_type_filter = data.get('transaction_type')
        customer_id = data.get('customer_id')
        contract_id = data.get('contract_id')

        if docids:
            settlements = Settlement.browse(docids).exists()
        else:
            domain = [('bucket', '=', 'deposit')]
            if date_from:
                domain.append(('date', '>=', date_from))
            if date_to:
                domain.append(('date', '<=', date_to))
            if state_filter:
                domain.append(('state', '=', state_filter))
            if transaction_type_filter:
                domain.append(('transaction_type', '=', transaction_type_filter))
            if customer_id:
                domain.append(('contract_id.customer_id', '=', customer_id))
            if contract_id:
                domain.append(('contract_id', '=', contract_id))
            settlements = Settlement.search(domain, order='date desc, id desc')

        type_selection = dict(Settlement._fields['transaction_type'].selection)
        bucket_selection = dict(Settlement._fields['bucket'].selection)
        state_selection = dict(Settlement._fields['state'].selection)
        deduction_type_selection = dict(Deduction._fields['deduction_type'].selection)
        default_currency = self.env.company.currency_id

        rows = []
        movement_applied = 0.0
        movement_refunded = 0.0
        movement_reversed = 0.0

        for settlement in settlements:
            amount = settlement.amount or 0.0
            tx_type = settlement.transaction_type

            if settlement.state == 'approved':
                if tx_type == 'apply':
                    movement_applied += amount
                elif tx_type == 'refund':
                    movement_refunded += amount
                elif tx_type == 'reversal':
                    movement_reversed += amount

            signed_amount = amount if tx_type == 'reversal' else -amount

            link_label = '-'
            if tx_type == 'apply' and settlement.deduction_id:
                ded = settlement.deduction_id
                ded_type_label = deduction_type_selection.get(ded.deduction_type, ded.deduction_type or '-')
                link_label = f"{ded_type_label}" + (f" ({ded.charge_reference})" if ded.charge_reference else "")
            elif tx_type == 'reversal' and settlement.reversal_of_id:
                orig = settlement.reversal_of_id
                orig_type_label = type_selection.get(orig.transaction_type, orig.transaction_type or '-')
                link_label = f"Rev. {orig_type_label}" + (f" ({orig.reference})" if orig.reference else f" (#{orig.id})")

            rows.append({
                'settlement': settlement,
                'currency': settlement.currency_id or default_currency,
                'type_label': type_selection.get(tx_type, tx_type or '-'),
                'bucket_label': bucket_selection.get(settlement.bucket, settlement.bucket or '-'),
                'state_label': state_selection.get(settlement.state, settlement.state or '-'),
                'link_label': link_label,
                'signed_amount': signed_amount,
            })

        # Per-contract deposit balance summary (uses all approved movements on each contract
        # so the available balance always matches the model validation logic).
        contracts = settlements.mapped('contract_id').sorted(key=lambda c: c.name or '')
        if not contracts and contract_id:
            contracts = self.env['car_rental.contract'].browse(contract_id).exists()

        contract_summaries = []
        total_deposit_received = 0.0
        total_approved_deductions = 0.0
        total_contract_applied = 0.0
        total_contract_refunded = 0.0
        total_contract_reversed = 0.0
        total_available = 0.0

        for contract in contracts:
            deposit_received = sum(Payment.search([
                ('contract_id', '=', contract.id),
                ('payment_type', '=', 'deposit'),
                ('state', '=', 'confirmed'),
            ]).mapped('amount'))

            approved_deductions = sum(Deduction.search([
                ('contract_id', '=', contract.id),
                ('state', '=', 'approved'),
            ]).mapped('amount'))

            approved_movements = Settlement.search([
                ('contract_id', '=', contract.id),
                ('bucket', '=', 'deposit'),
                ('state', '=', 'approved'),
            ])
            applied = sum(approved_movements.filtered(lambda m: m.transaction_type == 'apply').mapped('amount'))
            refunded = sum(approved_movements.filtered(lambda m: m.transaction_type == 'refund').mapped('amount'))
            reversed_amt = sum(approved_movements.filtered(lambda m: m.transaction_type == 'reversal').mapped('amount'))
            available = deposit_received - applied - refunded + reversed_amt

            total_deposit_received += deposit_received
            total_approved_deductions += approved_deductions
            total_contract_applied += applied
            total_contract_refunded += refunded
            total_contract_reversed += reversed_amt
            total_available += available

            contract_summaries.append({
                'contract': contract,
                'currency': contract.currency_id or default_currency,
                'deposit_received': deposit_received,
                'approved_deductions': approved_deductions,
                'applied': applied,
                'refunded': refunded,
                'reversed': reversed_amt,
                'available': available,
            })

        return {
            'doc_ids': settlements.ids,
            'doc_model': 'car_rental.deposit.settlement',
            'docs': settlements,
            'data': data,
            'report_date': fields.Date.context_today(self),
            'date_from': date_from,
            'date_to': date_to,
            'state_filter': state_filter,
            'state_labels': state_selection,
            'transaction_type_filter': transaction_type_filter,
            'type_labels': type_selection,
            'default_currency': default_currency,
            'rows': rows,
            'contract_summaries': contract_summaries,
            'totals': {
                'movement_applied': movement_applied,
                'movement_refunded': movement_refunded,
                'movement_reversed': movement_reversed,
                'net_movement': movement_applied + movement_refunded - movement_reversed,
                'deposit_received': total_deposit_received,
                'approved_deductions': total_approved_deductions,
                'contract_applied': total_contract_applied,
                'contract_refunded': total_contract_refunded,
                'contract_reversed': total_contract_reversed,
                'available': total_available,
            },
        }
