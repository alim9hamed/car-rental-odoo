from odoo import api, fields, models


class PaymentRegisterReport(models.AbstractModel):
    _name = 'report.car_rental.report_payment_register'
    _description = 'Payment Register Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Payment = self.env['car_rental.payment']

        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else False
        date_to = fields.Date.to_date(data['date_to']) if data.get('date_to') else False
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
        has_refund_type = 'refund' in type_selection
        # TODO: Update once refund field / car.rental.deposit.settlement model is finalized.
        has_refund_field = has_is_refund or has_direction or has_refund_type

        default_currency = self.env.company.currency_id
        rows = []
        total_receipts = 0.0
        total_refunds = 0.0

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
            if is_refund:
                total_refunds += amount
            else:
                total_receipts += amount

            # Safe display_name because car_rental.payment.method currently has no name field
            method_label = payment.payment_method_id.display_name if payment.payment_method_id else '-'

            rows.append({
                'payment': payment,
                'currency': payment.currency_id or default_currency,
                'is_refund': is_refund,
                'signed_amount': signed_amount,
                'type_label': type_selection.get(payment.payment_type, payment.payment_type or '-'),
                'state_label': state_selection.get(payment.state, payment.state or '-'),
                'method_label': method_label,
            })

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
            'has_refund_field': has_refund_field,
            'default_currency': default_currency,
            'rows': rows,
            'totals': {
                'receipts': total_receipts,
                'refunds': total_refunds,
                'net': total_receipts - total_refunds,
            },
        }
