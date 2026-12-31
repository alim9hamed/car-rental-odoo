from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    maintenance_channel = fields.Selection(
        [('email', 'Email'), ('telegram', 'Telegram')],
        string='Maintenance Channel', default='email')
    telegram_chat_id = fields.Char(string='Telegram Chat ID')