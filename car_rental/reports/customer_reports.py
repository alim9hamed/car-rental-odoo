from odoo import api, fields, models


class CustomerRentalHistoryReport(models.AbstractModel):
    _name = 'report.car_rental.report_customer_rental_history'
    _description = 'Customer Rental History Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Partner = self.env['res.partner']
        Contract = self.env['car_rental.contract']

        date_from = fields.Date.to_date(data['date_from']) if data.get('date_from') else False
        date_to = fields.Date.to_date(data['date_to']) if data.get('date_to') else False
        if date_from and date_to and date_to < date_from:
            date_from, date_to = date_to, date_from
        state_filter = data.get('state')
        vehicle_id = data.get('vehicle_id')
        customer_id = data.get('customer_id')
        has_filters = bool(date_from or date_to or state_filter or vehicle_id)

        if docids:
            customers = Partner.browse(docids).exists()
        elif customer_id:
            customers = Partner.browse(customer_id).exists()
        else:
            contract_partner_ids = Contract.search([]).mapped('customer_id').ids
            customers = Partner.search([
                '|',
                ('is_rental_customer', '=', True),
                ('id', 'in', contract_partner_ids),
            ], order='name asc')

        state_selection = dict(Contract._fields['state'].selection)
        included_customers = Partner.browse()
        rows = []
        for customer in customers:
            domain = [('customer_id', '=', customer.id)]
            if date_from:
                domain.append(('end_date', '>=', date_from))
            if date_to:
                domain.append(('start_date', '<=', date_to))
            if state_filter:
                domain.append(('state', '=', state_filter))
            if vehicle_id:
                domain.append(('car_id', '=', vehicle_id))

            contracts = Contract.search(domain, order='start_date desc, name desc')
            if has_filters and not contracts:
                continue

            contract_rows = [
                {
                    'contract': contract,
                    'state_label': state_selection.get(contract.state, contract.state or '-'),
                }
                for contract in contracts
            ]
            included_customers |= customer
            rows.append({
                'customer': customer,
                'contracts': contract_rows,
            })

        return {
            'doc_ids': included_customers.ids,
            'doc_model': 'res.partner',
            'docs': included_customers,
            'data': data,
            'report_date': fields.Date.context_today(self),
            'date_from': date_from,
            'date_to': date_to,
            'state_filter': state_filter,
            'state_labels': state_selection,
            'rows': rows,
        }
