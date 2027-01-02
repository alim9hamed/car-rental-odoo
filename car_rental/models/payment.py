from odoo import models, fields, api
from odoo.exceptions import AccessError, UserError, ValidationError


class Payment(models.Model):
    _name = 'car_rental.payment'
    _description = 'Car Rental Payment'
    _order = 'payment_date desc'

    name = fields.Char(
        string='Payment Reference',
        required=True,
        copy=False,
        readonly=True,

        default='New'
    )

    contract_id = fields.Many2one(
        'car_rental.contract',
        string='Contract',
        required=True,
        ondelete='restrict'
    )
    agent_id = fields.Many2one(
        'res.users',
        string='Manager',
        related='contract_id.agent_id',
        store=True,
        index=True,
    )

    payment_date = fields.Date(
        string='Payment Date',
        required=True,
        default=fields.Date.context_today
    )

    amount = fields.Monetary(
        string='Amount',
        currency_field='currency_id',
        required=True
    )
    customer_id = fields.Many2one(
    'res.partner',
    string='Customer',
    related='contract_id.customer_id',
    store=True,
    readonly=True
)
    company_id = fields.Many2one(
    'res.company',
    string='Company',
    related='contract_id.company_id',
    store=True,
    readonly=True
)   
    currency_id = fields.Many2one(
        'res.currency',
        related='contract_id.currency_id',
        store=True,
        readonly=True
    )

    payment_type = fields.Selection(
        [
            ('rental', 'Rental Payment'),
            ('deposit', 'Security Deposit'),
            ('other', 'Other'),
        ],
        string='Payment Type',
        required=True,
        default='rental'
    )

    payment_method_id = fields.Many2one(
    'car_rental.payment.method',
    string='Payment Method',
    required=True,
    ondelete='restrict'
    )

    reference = fields.Char(
        string='External Reference',

    )
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('cancelled', 'Cancelled'),
            
        ],
        string='Status',
        default='draft',
        copy=False,
        required=True
    )
    notes = fields.Text(
        string='Notes'
    )

    confirmed_by = fields.Many2one(
        'res.users',
        string='Confirmed By',
        readonly=True,
        copy=False
    )

    confirmed_at = fields.Datetime(
        string='Confirmed At',
        readonly=True,
        copy=False
    )

    cancelled_by = fields.Many2one(
        'res.users',
        string='Cancelled By',
        copy=False,
            readonly=True,

    )

    cancelled_at = fields.Datetime(
        string='Cancelled At',
        readonly=True,
        copy=False
    )

    cancellation_reason = fields.Text(
        string='Cancellation Reason',
        copy=False
    )


    @api.model_create_multi
    def create(self, vals_list):
        is_manager = self.env.user.has_group('car_rental.group_payment_manager')
        for vals in vals_list:
            if not is_manager:
                contract = self.env['car_rental.contract'].browse(
                    vals.get('contract_id')
                ).exists()
                if not contract or contract.agent_id.id != self.env.uid:
                    raise AccessError(
                        'You can only create payments for your own contracts.'
                    )
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(
                        'car.rental.payment'
                    ) or 'New'
                )

        return super().create(vals_list)

    def write(self, vals):
        if (
            'contract_id' in vals
            and not self.env.user.has_group('car_rental.group_payment_manager')
        ):
            contract = self.env['car_rental.contract'].browse(
                vals['contract_id']
            ).exists()
            if not contract or contract.agent_id.id != self.env.uid:
                raise AccessError(
                    'You can only assign payments to your own contracts.'
                )
        return super().write(vals)

    @api.constrains('amount')
    def _check_amount(self):
        for payment in self:
            if payment.amount <= 0:
                raise ValidationError(
                    'Payment amount must be greater than zero.'
                )

    @api.constrains('state', 'amount', 'contract_id', 'payment_type')
    def _check_confirmed_payment_total(self):
        for payment in self.filtered(lambda p: p.state == 'confirmed'):
            confirmed_payments = payment.contract_id.payment_ids.filtered(
                lambda p: p.state == 'confirmed'
            )
            if payment.payment_type == 'deposit':
                deposit_total = payment.contract_id.refundable_security_deposit or 0.0
                confirmed_deposit = sum(
                    confirmed_payments.filtered(
                        lambda p: p.payment_type == 'deposit'
                    ).mapped('amount')
                )
                if confirmed_deposit > deposit_total:
                    raise ValidationError(
                        'Confirmed deposit payments cannot exceed the refundable security deposit.'
                    )
            else:
                contract_total = (
                    payment.contract_id.final_amount
                    or payment.contract_id.amount
                )
                confirmed_rental = sum(
                    confirmed_payments.filtered(
                        lambda p: p.payment_type != 'deposit'
                    ).mapped('amount')
                )
                if confirmed_rental > contract_total:
                    raise ValidationError(
                        'Confirmed payments cannot exceed the contract total.'
                    )

    def action_confirm(self):
     for payment in self:
        if payment.state != 'draft':
            raise UserError(
                'Only draft payments can be confirmed.'
            )

        if payment.payment_type == 'deposit':
            if payment.amount > payment.contract_id.remaining_deposit:
                raise UserError(
                    'This deposit payment exceeds the remaining security deposit.'
                )
        elif payment.amount > payment.contract_id.remaining_amount:
            raise UserError(
                'This payment exceeds the remaining contract amount.'
            )

        payment.write({
            'state': 'confirmed',
            'confirmed_by': self.env.user.id,
            'confirmed_at': fields.Datetime.now(),
        })

     return True


    def unlink(self):
     for payment in self:
        if payment.state != 'draft':
            raise UserError(
                'You cannot delete a confirmed payment. Cancel it instead.'
            )

     return super().unlink()
    
    def action_cancel(self):
        for payment in self:
            if payment.state not in ('draft', 'confirmed'):
                raise UserError(
                    'Only draft or confirmed payments can be cancelled.'
                )

            if not payment.cancellation_reason:
                raise UserError(
                    'Please provide a cancellation reason.'
                )

            payment.write({
                'state': 'cancelled',
                'cancelled_by': self.env.user.id,
                'cancelled_at': fields.Datetime.now(),
            })

        return True