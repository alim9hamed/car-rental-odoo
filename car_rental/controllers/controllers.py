# -*- coding: utf-8 -*-
from collections import defaultdict
from markupsafe import Markup

from odoo import fields, http
from odoo.addons.portal.controllers.portal import (  # type: ignore[import-not-found]
    CustomerPortal,
    pager as portal_pager,
)
from odoo.http import request


ACTIVE_CONTRACT_STATES = ('confirmed', 'ongoing')
MAINTENANCE_STATES = ('new', 'running', 'done', 'cancelled')
PAYMENT_STATES = ('draft', 'confirmed', 'cancelled')
MAINTENANCE_PAYMENT_STATES = ('pending', 'paid', 'cancelled')


class CarRentalPortal(CustomerPortal):
    """Portal controller for Maintenance Technicians and Rental Management Dashboard."""

    _items_per_page = 20

    # ------------------------------------------------------------------
    # Data & Financial Helpers
    # ------------------------------------------------------------------

    def _get_contract_financials(self, contract, payments=None):
        """Compute contract total, confirmed paid amount, and remaining balance."""
        if payments is None:
            payments = request.env['car_rental.payment'].sudo().search(
                [('contract_id', '=', contract.id)],
                order='payment_date desc, id desc',
            )
        contract_total = float(contract.final_amount or contract.amount or 0.0)
        confirmed_payments = payments.filtered(lambda p: p.state == 'confirmed')
        if confirmed_payments:
            total_paid = sum(confirmed_payments.mapped('amount'))
        else:
            total_paid = float(contract.paid_amount or 0.0)
        if contract_total:
            remaining_balance = max(contract_total - total_paid, 0.0)
        else:
            remaining_balance = float(contract.remaining_amount or 0.0)
        return {
            'contract_total': contract_total,
            'total_paid': total_paid,
            'remaining_balance': remaining_balance,
        }

    def _get_active_tenants_data(self, search=None):
        """Return currently active tenants (partners with active contracts) and their contracts."""
        Contract = request.env['car_rental.contract'].sudo()
        active_contracts = Contract.search(
            [('state', 'in', ACTIVE_CONTRACT_STATES)],
            order='start_date desc, id desc',
        )

        contracts_by_partner = defaultdict(lambda: Contract.browse())
        for contract in active_contracts:
            if contract.customer_id and contract.customer_id.active:
                contracts_by_partner[contract.customer_id.id] |= contract

        partner_ids = list(contracts_by_partner.keys())
        if not partner_ids:
            return []

        partner_domain = [('id', 'in', partner_ids), ('active', '=', True)]
        if search:
            partner_domain += [
                '|', '|', '|',
                ('name', 'ilike', search),
                ('email', 'ilike', search),
                ('phone', 'ilike', search),
                ('mobile', 'ilike', search),
            ]
        partners = request.env['res.partner'].sudo().search(partner_domain, order='name asc')
        return [
            {
                'tenant': partner,
                'contracts': contracts_by_partner[partner.id],
                'ongoing_count': len(contracts_by_partner[partner.id].filtered(lambda c: c.state == 'ongoing')),
                'confirmed_count': len(contracts_by_partner[partner.id].filtered(lambda c: c.state == 'confirmed')),
            }
            for partner in partners
        ]

    # ------------------------------------------------------------------
    # Portal Home & Layout Counters
    # ------------------------------------------------------------------

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        user = request.env.user

        if 'maintenance_task_count' in counters:
            values['maintenance_task_count'] = request.env[
                'fleet.vehicle.log.services'
            ].sudo().search_count([('technician_id', '=', user.id)])

        if 'mgmt_contract_count' in counters:
            values['mgmt_contract_count'] = request.env[
                'car_rental.contract'
            ].sudo().search_count([('state', 'in', ACTIVE_CONTRACT_STATES)])

        return values

    def _prepare_portal_layout_values(self):
        values = super()._prepare_portal_layout_values()
        user = request.env.user
        values.update({
            'maintenance_task_count': request.env[
                'fleet.vehicle.log.services'
            ].sudo().search_count([('technician_id', '=', user.id)]),
        })
        return values

    # ------------------------------------------------------------------
    # Maintenance Technician Portal (User Stories 1 & 2)
    # ------------------------------------------------------------------

    @http.route(
        ['/my/maintenance', '/my/maintenance/page/<int:page>'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_my_maintenance(self, page=1, state=None, search=None, **kw):
        """Display maintenance requests assigned to the logged-in technician."""
        user = request.env.user
        values = self._prepare_portal_layout_values()
        Service = request.env['fleet.vehicle.log.services'].sudo()

        domain = [('technician_id', '=', user.id)]
        if state in MAINTENANCE_STATES:
            domain.append(('state', '=', state))
        else:
            state = 'all'

        if search:
            domain += [
                '|', '|', '|',
                ('maintenance_reference', 'ilike', search),
                ('description', 'ilike', search),
                ('vehicle_id.name', 'ilike', search),
                ('vehicle_id.license_plate', 'ilike', search),
            ]

        total = Service.search_count(domain)
        pager = portal_pager(
            url='/my/maintenance',
            url_args={'state': state, 'search': search or ''},
            total=total,
            page=page,
            step=self._items_per_page,
        )
        maintenance_requests = Service.search(
            domain,
            order='create_date desc, id desc',
            limit=self._items_per_page,
            offset=pager['offset'],
        )

        values.update({
            'maintenance_requests': maintenance_requests,
            'pager': pager,
            'state_filter': state,
            'search': search or '',
            'page_name': 'car_rental_technician_maintenance',
            'state_labels': dict(Service._fields['state'].selection),
        })
        return request.render('car_rental.portal_my_maintenance_requests', values)

    @http.route(
        ['/my/maintenance/<int:maintenance_id>'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_my_maintenance_detail(self, maintenance_id, **kw):
        """Display a single assigned maintenance request with status/notes update form."""
        user = request.env.user
        Service = request.env['fleet.vehicle.log.services'].sudo()
        req = Service.browse(maintenance_id)
        if not req.exists() or req.technician_id.id != user.id:
            return request.redirect('/my/maintenance')

        values = self._prepare_portal_layout_values()
        messages = req.message_ids.filtered(
            lambda m: m.message_type in ('comment', 'notification') and m.body
        )[:10]
        values.update({
            'req': req,
            'messages': messages,
            'state_labels': dict(Service._fields['state'].selection),
            'saved': kw.get('saved'),
            'error_msg': kw.get('error'),
            'page_name': 'car_rental_technician_maintenance_detail',
        })
        return request.render('car_rental.portal_my_maintenance_detail', values)

    @http.route(
        ['/my/maintenance/<int:maintenance_id>/update'],
        type='http',
        auth='user',
        methods=['POST'],
        website=True,
    )
    def portal_my_maintenance_update(self, maintenance_id, **post):
        """Update maintenance status, notes, and completion details from technician portal."""
        user = request.env.user
        Service = request.env['fleet.vehicle.log.services'].sudo()
        req = Service.browse(maintenance_id)
        if not req.exists() or req.technician_id.id != user.id:
            return request.redirect('/my/maintenance')

        new_state = post.get('state')
        if new_state not in MAINTENANCE_STATES:
            return request.redirect(
                f'/my/maintenance/{maintenance_id}?error=Invalid+maintenance+status.'
            )

        notes = (post.get('notes') or '').strip()
        vals = {
            'state': new_state,
            'notes': notes,
        }

        completion_date_str = (post.get('completion_date') or '').strip()
        if completion_date_str:
            try:
                vals['completion_date'] = fields.Date.to_date(completion_date_str)
            except Exception:
                return request.redirect(
                    f'/my/maintenance/{maintenance_id}?error=Invalid+completion+date.'
                )
        elif new_state == 'done' and not req.completion_date:
            vals['completion_date'] = fields.Date.context_today(req)

        next_service_str = (post.get('next_service_date') or '').strip()
        if next_service_str:
            try:
                vals['next_service_date'] = fields.Date.to_date(next_service_str)
            except Exception:
                return request.redirect(
                    f'/my/maintenance/{maintenance_id}?error=Invalid+next+service+date.'
                )

        amount_str = (post.get('amount') or '').strip()
        if amount_str:
            try:
                amount_val = float(amount_str)
                if amount_val < 0:
                    return request.redirect(
                        f'/my/maintenance/{maintenance_id}?error=Maintenance+cost+cannot+be+negative.'
                    )
                vals['amount'] = amount_val
            except ValueError:
                return request.redirect(
                    f'/my/maintenance/{maintenance_id}?error=Invalid+maintenance+cost.'
                )

        odometer_str = (post.get('odometer') or '').strip()
        if odometer_str:
            try:
                odometer_val = float(odometer_str)
                if odometer_val > 0 and odometer_val != req.odometer:
                    vals['odometer'] = odometer_val
            except ValueError:
                return request.redirect(
                    f'/my/maintenance/{maintenance_id}?error=Invalid+odometer+value.'
                )

        old_state = req.state
        old_notes = req.notes or ''
        req.write(vals)

        state_labels = dict(Service._fields['state'].selection)
        log_parts = []
        if old_state != new_state:
            log_parts.append(
                f"Status updated from <b>{state_labels.get(old_state, old_state)}</b> "
                f"to <b>{state_labels.get(new_state, new_state)}</b>"
            )
        if notes and notes != old_notes:
            log_parts.append(f"Notes: {notes}")
        if log_parts:
            req.message_post(
                body=Markup(
                    f"Technician portal update by {user.name}: "
                    + " | ".join(log_parts)
                ),
                subtype_xmlid='mail.mt_note',
            )

        return request.redirect(f'/my/maintenance/{maintenance_id}?saved=1')

    # ------------------------------------------------------------------
    # Management Dashboard Overview
    # ------------------------------------------------------------------

    @http.route(['/my/management'], type='http', auth='user', website=True)
    def portal_management_dashboard(self, **kw):
        """Render the unified Car Rental Management Dashboard overview."""
        values = self._prepare_portal_layout_values()
        Contract = request.env['car_rental.contract'].sudo()
        Payment = request.env['car_rental.payment'].sudo()
        Service = request.env['fleet.vehicle.log.services'].sudo()

        active_contracts = Contract.search(
            [('state', 'in', ACTIVE_CONTRACT_STATES)],
            order='start_date desc',
        )
        all_payments = Payment.search([])
        confirmed_payments = all_payments.filtered(lambda p: p.state == 'confirmed')
        active_tenants = self._get_active_tenants_data()
        maint_records = Service.search([])

        total_contract_remaining = sum(
            self._get_contract_financials(c)['remaining_balance']
            for c in active_contracts
        )
        total_maint_expenses = sum(
            m.amount or 0.0 for m in maint_records if m.state != 'cancelled'
        )
        open_maint_count = len(
            maint_records.filtered(lambda m: m.state in ('new', 'running'))
        )

        values.update({
            'active_contracts_count': len(active_contracts),
            'ongoing_contracts_count': len(
                active_contracts.filtered(lambda c: c.state == 'ongoing')
            ),
            'confirmed_contracts_count': len(
                active_contracts.filtered(lambda c: c.state == 'confirmed')
            ),
            'total_contract_paid': sum(confirmed_payments.mapped('amount')),
            'total_contract_remaining': total_contract_remaining,
            'payments_count': len(all_payments),
            'active_tenants_count': len(active_tenants),
            'maintenance_total_count': len(maint_records),
            'maintenance_open_count': open_maint_count,
            'total_maint_expenses': total_maint_expenses,
            'default_currency': request.env.company.currency_id,
            'recent_contracts': active_contracts[:5],
            'recent_maintenance': maint_records.sorted(
                key=lambda m: (m.create_date or fields.Datetime.now(), m.id),
                reverse=True,
            )[:5],
            'page_name': 'car_rental_management_dashboard',
        })
        return request.render('car_rental.portal_management_dashboard', values)

    # ------------------------------------------------------------------
    # Management Dashboard: Active Rental Contracts & Payments (Stories 3 & 4)
    # ------------------------------------------------------------------

    @http.route(
        ['/my/management/contracts', '/my/management/contracts/page/<int:page>'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_management_contracts(self, page=1, state='active', search=None, **kw):
        """Display active rental contracts and their financial status for managers."""
        values = self._prepare_portal_layout_values()
        Contract = request.env['car_rental.contract'].sudo()
        Payment = request.env['car_rental.payment'].sudo()

        domain = []
        if state == 'active':
            domain.append(('state', 'in', ACTIVE_CONTRACT_STATES))
        elif state in ('draft', 'confirmed', 'ongoing', 'returned', 'closed', 'cancelled'):
            domain.append(('state', '=', state))
        else:
            state = 'all'

        if search:
            domain += [
                '|', '|', '|',
                ('name', 'ilike', search),
                ('customer_id.name', 'ilike', search),
                ('car_id.name', 'ilike', search),
                ('car_id.license_plate', 'ilike', search),
            ]

        total = Contract.search_count(domain)
        pager = portal_pager(
            url='/my/management/contracts',
            url_args={'state': state, 'search': search or ''},
            total=total,
            page=page,
            step=self._items_per_page,
        )
        contracts = Contract.search(
            domain,
            order='start_date desc, id desc',
            limit=self._items_per_page,
            offset=pager['offset'],
        )

        payments_by_contract = defaultdict(lambda: Payment.browse())
        if contracts:
            for payment in Payment.search([('contract_id', 'in', contracts.ids)]):
                payments_by_contract[payment.contract_id.id] |= payment

        contract_rows = []
        for contract in contracts:
            fin = self._get_contract_financials(
                contract, payments=payments_by_contract[contract.id]
            )
            contract_rows.append({
                'contract': contract,
                'payment_count': len(payments_by_contract[contract.id]),
                **fin,
            })

        state_labels = dict(Contract._fields['state'].selection)
        state_labels['cancelled'] = 'Cancelled'

        values.update({
            'contract_rows': contract_rows,
            'pager': pager,
            'state_filter': state,
            'search': search or '',
            'state_labels': state_labels,
            'default_currency': request.env.company.currency_id,
            'page_name': 'car_rental_management_contracts',
        })
        return request.render('car_rental.portal_management_contracts', values)

    @http.route(
        ['/my/management/contracts/<int:contract_id>'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_management_contract_detail(self, contract_id, **kw):
        """Display complete rental contract details and all linked payment transactions."""
        Contract = request.env['car_rental.contract'].sudo()
        contract = Contract.browse(contract_id)
        if not contract.exists():
            return request.redirect('/my/management/contracts')

        Payment = request.env['car_rental.payment'].sudo()
        payments = Payment.search(
            [('contract_id', '=', contract.id)],
            order='payment_date desc, id desc',
        )
        fin = self._get_contract_financials(contract, payments=payments)

        state_labels = dict(Contract._fields['state'].selection)
        state_labels['cancelled'] = 'Cancelled'
        payment_state_labels = dict(Payment._fields['state'].selection)
        payment_type_labels = dict(Payment._fields['payment_type'].selection)

        values = self._prepare_portal_layout_values()
        values.update({
            'contract': contract,
            'payments': payments,
            'state_labels': state_labels,
            'payment_state_labels': payment_state_labels,
            'payment_type_labels': payment_type_labels,
            'default_currency': contract.currency_id or request.env.company.currency_id,
            'page_name': 'car_rental_management_contract_detail',
            **fin,
        })
        return request.render('car_rental.portal_management_contract_detail', values)

    @http.route(
        ['/my/management/payments', '/my/management/payments/page/<int:page>'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_management_payments(self, page=1, state='all', contract_id=None, search=None, **kw):
        """Display payment transactions associated with rental contracts."""
        values = self._prepare_portal_layout_values()
        Payment = request.env['car_rental.payment'].sudo()

        all_scoped_payments = Payment.search([])
        total_confirmed = sum(
            all_scoped_payments.filtered(lambda p: p.state == 'confirmed').mapped('amount')
        )
        total_draft = sum(
            all_scoped_payments.filtered(lambda p: p.state == 'draft').mapped('amount')
        )

        domain = []
        if state in PAYMENT_STATES:
            domain.append(('state', '=', state))
        else:
            state = 'all'

        if contract_id:
            try:
                domain.append(('contract_id', '=', int(contract_id)))
            except ValueError:
                pass

        if search:
            domain += [
                '|', '|', '|',
                ('name', 'ilike', search),
                ('contract_id.name', 'ilike', search),
                ('customer_id.name', 'ilike', search),
                ('reference', 'ilike', search),
            ]

        total = Payment.search_count(domain)
        pager = portal_pager(
            url='/my/management/payments',
            url_args={'state': state, 'search': search or '', 'contract_id': contract_id or ''},
            total=total,
            page=page,
            step=self._items_per_page,
        )
        payments = Payment.search(
            domain,
            order='payment_date desc, id desc',
            limit=self._items_per_page,
            offset=pager['offset'],
        )

        contract_fin_map = {}
        for contract in payments.mapped('contract_id'):
            contract_fin_map[contract.id] = self._get_contract_financials(contract)

        scoped_contracts = all_scoped_payments.mapped('contract_id')
        total_remaining = sum(
            self._get_contract_financials(c)['remaining_balance']
            for c in scoped_contracts
        )

        values.update({
            'payments': payments,
            'contract_fin_map': contract_fin_map,
            'pager': pager,
            'state_filter': state,
            'search': search or '',
            'total_confirmed': total_confirmed,
            'total_draft': total_draft,
            'total_remaining': total_remaining,
            'state_labels': dict(Payment._fields['state'].selection),
            'type_labels': dict(Payment._fields['payment_type'].selection),
            'default_currency': request.env.company.currency_id,
            'page_name': 'car_rental_management_payments',
        })
        return request.render('car_rental.portal_management_payments', values)

    # ------------------------------------------------------------------
    # Management Dashboard: Currently Active Tenants (User Story 5)
    # ------------------------------------------------------------------

    @http.route(
        ['/my/management/tenants', '/my/management/tenants/page/<int:page>'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_management_tenants(self, page=1, search=None, **kw):
        """Display currently active tenants and their active rental contracts."""
        values = self._prepare_portal_layout_values()
        Contract = request.env['car_rental.contract'].sudo()

        all_tenant_rows = self._get_active_tenants_data(search=search)
        total = len(all_tenant_rows)
        pager = portal_pager(
            url='/my/management/tenants',
            url_args={'search': search or ''},
            total=total,
            page=page,
            step=self._items_per_page,
        )
        offset = pager['offset']
        tenant_rows = all_tenant_rows[offset:offset + self._items_per_page]

        state_labels = dict(Contract._fields['state'].selection)
        state_labels['cancelled'] = 'Cancelled'

        values.update({
            'tenant_rows': tenant_rows,
            'total_active_tenants': total,
            'pager': pager,
            'search': search or '',
            'state_labels': state_labels,
            'page_name': 'car_rental_management_tenants',
        })
        return request.render('car_rental.portal_management_tenants', values)

    # ------------------------------------------------------------------
    # Management Dashboard: Maintenance Monitoring & Expenses (Stories 6 & 7)
    # ------------------------------------------------------------------

    @http.route(
        ['/my/management/maintenance', '/my/management/maintenance/page/<int:page>'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_management_maintenance(self, page=1, state='all', search=None, **kw):
        """Display all maintenance requests for management monitoring with status filter."""
        values = self._prepare_portal_layout_values()
        Service = request.env['fleet.vehicle.log.services'].sudo()

        domain = []
        if state in MAINTENANCE_STATES:
            domain.append(('state', '=', state))
        else:
            state = 'all'

        if search:
            domain += [
                '|', '|', '|', '|',
                ('maintenance_reference', 'ilike', search),
                ('description', 'ilike', search),
                ('vehicle_id.name', 'ilike', search),
                ('technician_id.name', 'ilike', search),
                ('agent_id.name', 'ilike', search),
            ]

        total = Service.search_count(domain)
        pager = portal_pager(
            url='/my/management/maintenance',
            url_args={'state': state, 'search': search or ''},
            total=total,
            page=page,
            step=self._items_per_page,
        )
        requests_list = Service.search(
            domain,
            order='create_date desc, id desc',
            limit=self._items_per_page,
            offset=pager['offset'],
        )

        status_counts = {
            st: Service.search_count([('state', '=', st)])
            for st in MAINTENANCE_STATES
        }

        values.update({
            'maintenance_requests': requests_list,
            'status_counts': status_counts,
            'pager': pager,
            'state_filter': state,
            'search': search or '',
            'state_labels': dict(Service._fields['state'].selection),
            'payment_state_labels': dict(Service._fields['payment_state'].selection),
            'default_currency': request.env.company.currency_id,
            'page_name': 'car_rental_management_maintenance',
        })
        return request.render('car_rental.portal_management_maintenance', values)

    @http.route(
        ['/my/management/maintenance/<int:maintenance_id>'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_management_maintenance_detail(self, maintenance_id, **kw):
        """Display maintenance request details and technician updates for managers."""
        Service = request.env['fleet.vehicle.log.services'].sudo()
        req = Service.browse(maintenance_id)
        if not req.exists():
            return request.redirect('/my/management/maintenance')

        messages = req.message_ids.filtered(
            lambda m: m.message_type in ('comment', 'notification') and m.body
        )[:15]

        values = self._prepare_portal_layout_values()
        values.update({
            'req': req,
            'messages': messages,
            'state_labels': dict(Service._fields['state'].selection),
            'payment_state_labels': dict(Service._fields['payment_state'].selection),
            'default_currency': req.currency_id or request.env.company.currency_id,
            'page_name': 'car_rental_management_maintenance_detail',
        })
        return request.render('car_rental.portal_management_maintenance_detail', values)

    @http.route(
        [
            '/my/management/maintenance-payments',
            '/my/management/maintenance-payments/page/<int:page>',
        ],
        type='http',
        auth='user',
        website=True,
    )
    def portal_management_maintenance_payments(
        self, page=1, payment_state='all', search=None, **kw
    ):
        """Display payments and expenses associated with maintenance requests."""
        values = self._prepare_portal_layout_values()
        Service = request.env['fleet.vehicle.log.services'].sudo()

        all_records = Service.search([])
        total_expenses = sum(
            r.amount or 0.0
            for r in all_records
            if r.state != 'cancelled' and r.payment_state != 'cancelled'
        )
        total_paid = sum(
            r.amount or 0.0
            for r in all_records
            if r.payment_state == 'paid' and r.state != 'cancelled'
        )
        total_pending = sum(
            r.amount or 0.0
            for r in all_records
            if r.payment_state == 'pending' and r.state != 'cancelled'
        )

        domain = []
        if payment_state in MAINTENANCE_PAYMENT_STATES:
            domain.append(('payment_state', '=', payment_state))
        else:
            payment_state = 'all'

        if search:
            domain += [
                '|', '|', '|',
                ('maintenance_reference', 'ilike', search),
                ('vehicle_id.name', 'ilike', search),
                ('vendor_id.name', 'ilike', search),
                ('inv_ref', 'ilike', search),
            ]

        total = Service.search_count(domain)
        pager = portal_pager(
            url='/my/management/maintenance-payments',
            url_args={'payment_state': payment_state, 'search': search or ''},
            total=total,
            page=page,
            step=self._items_per_page,
        )
        records = Service.search(
            domain,
            order='date desc, id desc',
            limit=self._items_per_page,
            offset=pager['offset'],
        )

        values.update({
            'maintenance_payments': records,
            'pager': pager,
            'payment_state_filter': payment_state,
            'search': search or '',
            'total_expenses': total_expenses,
            'total_paid': total_paid,
            'total_pending': total_pending,
            'state_labels': dict(Service._fields['state'].selection),
            'payment_state_labels': dict(Service._fields['payment_state'].selection),
            'default_currency': request.env.company.currency_id,
            'page_name': 'car_rental_management_maintenance_payments',
        })
        return request.render('car_rental.portal_management_maintenance_payments', values)
