from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from .contract_reports import _user_can_view_finance


class PaymentRegisterReport(models.AbstractModel):
    _name = 'report.car_rental.report_payment_register'
    _description = 'Payment Register Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        if not _user_can_view_finance(self.env):
            raise AccessError(_("You do not have permission to view financial reports."))

        data = data or {}
        Payment = self.env['car_rental.payment']

        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else False
        date_to = fields.Date.to_date(data['date_to']) if data.get('date_to') else False
        if date_from and date_to and date_to < date_from:
            date_from, date_to = date_to, date_from
        state_filter = data.get('state')
        customer_id = data.get('customer_id')
        vehicle_id = data.get('vehicle_id')
        payment_type_filter = data.get('payment_type')

        if docids:
            payments = Payment.browse(docids).exists()
        else:
            domain = []
            if date_from:
                domain.append(('payment_date', '>=', date_from))
            if date_to:
                domain.append(('payment_date', '<=', date_to))
            if state_filter:
                domain.append(('state', '=', state_filter))
            if customer_id:
                domain.append(('customer_id', '=', customer_id))
            if vehicle_id:
                domain.append(('contract_id.car_id', '=', vehicle_id))
            if payment_type_filter:
                domain.append(('payment_type', '=', payment_type_filter))
            payments = Payment.search(domain, order='payment_date desc, name desc')

        state_selection = dict(Payment._fields['state'].selection)
        type_selection = dict(Payment._fields['payment_type'].selection)
        has_is_refund = 'is_refund' in Payment._fields
        has_direction = 'direction' in Payment._fields

        default_currency = self.env.company.currency_id
        rows = []
        total_receipts = 0.0
        rental_receipts = 0.0
        deposit_receipts = 0.0
        other_receipts = 0.0
        total_refunds = 0.0
        excluded_count = 0

        for payment in payments:
            is_refund = False
            if has_is_refund and payment.is_refund:
                is_refund = True
            elif has_direction and payment.direction in ('outbound', 'refund'):
                is_refund = True
            elif payment.payment_type == 'refund':
                is_refund = True

            amount = payment.amount or 0.0
            signed_amount = -amount if is_refund else amount
            is_confirmed = payment.state == 'confirmed'

            if is_confirmed:
                if is_refund:
                    total_refunds += amount
                else:
                    total_receipts += amount
                    if payment.payment_type == 'rental':
                        rental_receipts += amount
                    elif payment.payment_type == 'deposit':
                        deposit_receipts += amount
                    else:
                        other_receipts += amount
            else:
                excluded_count += 1

            method_label = (
                payment.payment_method_id.name or payment.payment_method_id.display_name
                if payment.payment_method_id
                else '-'
            )

            rows.append({
                'sort_date': payment.payment_date or fields.Date.from_string('1970-01-01'),
                'sort_ref': payment.name or '',
                'reference': payment.name or '-',
                'date': payment.payment_date or '-',
                'contract_name': payment.contract_id.name or '-',
                'customer_name': payment.customer_id.name or '-',
                'currency': payment.currency_id or default_currency,
                'category': 'refund' if is_refund else 'receipt',
                'category_label': 'Refund' if is_refund else 'Receipt',
                'is_refund': is_refund,
                'signed_amount': signed_amount,
                'type_label': type_selection.get(payment.payment_type, payment.payment_type or '-'),
                'state': payment.state,
                'state_label': state_selection.get(payment.state, payment.state or '-'),
                'method_label': method_label,
                'ext_ref': payment.reference or '-',
            })

        rows.sort(key=lambda r: (r['sort_date'], r['sort_ref']), reverse=True)

        return {
            'doc_ids': payments.ids,
            'doc_model': 'car_rental.payment',
            'docs': payments,
            'data': data,
            'report_date': fields.Date.context_today(self),
            'date_from': date_from,
            'date_to': date_to,
            'state_filter': state_filter,
            'state_labels': state_selection,
            'excluded_count': excluded_count,
            'default_currency': default_currency,
            'rows': rows,
            'totals': {
                'rental_receipts': rental_receipts,
                'deposit_receipts': deposit_receipts,
                'other_receipts': other_receipts,
                'receipts': total_receipts,
                'refunds': total_refunds,
                'net': total_receipts - total_refunds,
            },
        }
