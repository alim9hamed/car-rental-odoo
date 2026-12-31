import logging

from odoo import _, fields, models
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
    channel = fields.Selection(
        [('email', 'Email')], default='email', required=True, readonly=True)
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

    def action_retry(self):
        if not self.env.user.has_group('car_rental.group_maintenance_manager'):
            raise AccessError(_('Only a Maintenance Manager can retry notifications.'))
        self.filtered(lambda log: log.state != 'sent')._send()