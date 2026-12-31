import logging

import requests
from odoo import _, fields, models, api
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)

class MaintenanceNotification(models.Model):
    _name = 'car_rental.maintenance.notification'
    _description = 'Maintenance Notification Log'
    _rec_name = 'technician_id'
    _order = 'create_date desc, id desc'

    technician_id = fields.Many2one(
        'res.users', string='Technician', required=True, readonly=True)
    request_ids = fields.Many2many(
        'fleet.vehicle.log.services',
        'maintenance_notification_request_rel',
        'notification_id', 'request_id',
        string='Maintenance Requests', readonly=True)
    channel = fields.Selection([('email', 'Email'), ('telegram', 'Telegram')],
            default='email', required=True, readonly=True)
        
    state = fields.Selection([
        ('pending', 'Pending'),
        ('sent', 'Sent'),
        ('failed', 'Failed'),
    ], string='Status', default='pending', required=True, readonly=True, index=True)
    attempts = fields.Integer(readonly=True)
    sent_at = fields.Datetime(string='Sent On', readonly=True)
    error = fields.Text(readonly=True)



    def _send(self):
        for log in self.sudo():
            vals = {'attempts': log.attempts + 1}
            try:
                with self.env.cr.savepoint():
                 if log.channel == 'telegram':
                     log._send_telegram()
                 else:
                     log._send_email()
                vals.update(state='sent', sent_at=fields.Datetime.now(), error=False)
            except Exception as e:
                _logger.warning('Maintenance notification %s failed: %s', log.id, e)
                vals.update(state='failed', error=str(e))
            log.write(vals)

    def _send_email(self):
        self.ensure_one()
        technician = self.technician_id
        if not technician.email:
            raise UserError(_('Technician %s has no email address.', technician.name))
        body = self.env['ir.qweb']._render(
            'car_rental.maintenance_notification_email',
            {'technician': technician, 'requests': self.request_ids})
        mail = self.env['mail.mail'].create({
            'subject': _('New maintenance requests (%s)', len(self.request_ids)),
            'email_from': self.env.company.email_formatted or self.env.user.email_formatted,
            'email_to': technician.email_formatted,
            'body_html': body,
            'auto_delete': False,
        })
        mail.send(raise_exception=True)
        if mail.state != 'sent':
            raise UserError(mail.failure_reason or _('The email was not sent.'))


    def _send_telegram(self):
        self.ensure_one()
        token = self.env['ir.config_parameter'].sudo().get_param(
            'car_rental.telegram_bot_token')
        chat_id = self.technician_id.telegram_chat_id
        if not token:
            raise UserError(_('Telegram bot token is not configured.'))
        if not chat_id:
            raise UserError(_('Technician %s has no Telegram Chat ID.', self.technician_id.name))
        lines = [_('You have new maintenance requests:')]
        for req in self.request_ids:
            lines.append('\n'.join([
                _('Reference: %s', req.maintenance_reference),
                _('Vehicle: %s', req.vehicle_id.display_name),
                _('Service: %s', req.service_type_id.name),
                _('Description: %s', req.description or '-'),
                _('Open request: %s', req._get_technician_url()),
            ]))
        try:
            result = requests.post(
                f'https://api.telegram.org/bot{token}/sendMessage',
                json={'chat_id': chat_id, 'text': '\n\n'.join(lines)},
                timeout=10,
            ).json()
        except (requests.RequestException, ValueError):
            raise UserError(_('Could not reach Telegram.')) from None
        if not result.get('ok'):
            raise UserError(_('Telegram error: %s', result.get('description')))

    def action_retry(self):
        if not self.env.user.has_group('car_rental.group_maintenance_manager'):
            raise AccessError(_('Only a Maintenance Manager can retry notifications.'))
        self.filtered(lambda log: log.state != 'sent')._send()


    @api.model
    def _cron_retry_failed(self):
        for log in self.search([('state', '=', 'failed'), ('attempts', '<', 3)]):
            log._send()
            self.env.cr.commit()