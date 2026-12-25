from odoo import api, fields, models


class DepositSettlementReport(models.AbstractModel):
    _name = 'report.car_rental.report_deposit_settlement'
    _description = 'Deposit Refund / Application Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        """Placeholder report parser until `car.rental.deposit.settlement` exists."""
        data = data or {}
        model_name = 'car.rental.deposit.settlement'
        model_exists = model_name in self.env

        docs = self.env[model_name].browse(docids).exists() if (model_exists and docids) else []
        rows = []

        # TODO: Once `car.rental.deposit.settlement` is implemented, add filtering
        # (date_from, date_to, state, customer_id, contract_id) and populate `rows`.

        return {
            'doc_ids': docs.ids if model_exists and docids else [],
            'doc_model': model_name,
            'docs': docs,
            'data': data,
            'report_date': fields.Date.context_today(self),
            'model_exists': model_exists,
            'rows': rows,
        }
