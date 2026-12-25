import base64
import binascii

from odoo import api, fields, models
from odoo.exceptions import ValidationError, UserError


class Document(models.Model):
    _name='car_rental.document'
    _description = 'Car Rental Document'
    _order = 'create_date desc'

    # Document Owner
    partner_id = fields.Many2one('res.partner', string='Customer', required=True,)
    company_id = fields.Many2one('res.company', string='Company',required=True,)
    driver_id = fields.Many2one('res.partner', string='Actual Driver',)

    # Document Information
    document_type = fields.Selection([
        ('national_id', 'National ID'),
        ('passport', 'Passport'),
        ('driving_license', 'Driving License'),
        ('commercial_register', 'Commercial Register'),
        ('tax_card', 'Tax Card'),
        ('authorized_id', 'Authorized ID'),
        ('other', 'Other'),
    ], string='Document Type', required=True)

    document_number = fields.Char(string='Document Number')
    issue_date = fields.Date(string='Issue Date')
    expiry_date = fields.Date(string='Expiry Date',required=True)
    is_expired = fields.Boolean(string='Expired',compute='_compute_is_expired')

    # Attachment
    upload_file = fields.Binary(string='Upload Document', attachment=True)
    file_name = fields.Char(string='File Name')

    # Review
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('verified', 'Verified'),
        ('rejected', 'Rejected'),
    ], string='Status', default='draft', required=True)

    verified_by = fields.Many2one('res.users', string='Reviewed By', readonly=True,)
    verified_at = fields.Datetime( string='Review Date',readonly=True,)

    notes = fields.Text(
        string='Internal Notes'
    )
    partner_id = fields.Many2one(
    'res.partner',
    string='Customer',
    ondelete='cascade'
    )

    # Expiry Calculation
    @api.depends('expiry_date')
    def _compute_is_expired(self):
        today = fields.Date.today()
        for record in self:
            if record.expiry_date and today>record.expiry_date:
                record.is_expired=True
            else:
                record.is_expired=False



    # Date Validation
    @api.constrains('issue_date', 'expiry_date')
    def _check_dates(self):
        for record in self:
            if (record.issue_date and record.expiry_date and record.expiry_date < record.issue_date):
                raise ValidationError('Expiry Date cannot be before Issue Date.')

    # Upload Document
    # def action_upload_document(self):
    #     for record in self:
    #         if not record.upload_file:
    #             raise UserError('Please select a file first.')

    #         if record.attachment_id:
    #             raise UserError(
    #                 'A document is already attached. '
    #                 'Remove or replace it through the approved process.'
    #             )

    #         try:
    #             file_content = base64.b64decode(
    #                 record.upload_file,
    #                 validate=True
    #             )
    #         except (binascii.Error, ValueError):
    #             raise ValidationError('Invalid uploaded file.')

    #         file_name = (record.file_name or '').lower()

    #         if file_name.endswith('.pdf'):
    #             valid_content = file_content.startswith(b'%PDF-')
    #             mimetype = 'application/pdf'

    #         elif file_name.endswith(('.jpg', '.jpeg')):
    #             valid_content = file_content.startswith(b'\xff\xd8\xff')
    #             mimetype = 'image/jpeg'

    #         elif file_name.endswith('.png'):
    #             valid_content = file_content.startswith(
    #                 b'\x89PNG\r\n\x1a\n'
    #             )
    #             mimetype = 'image/png'

    #         else:
    #             raise ValidationError(
    #                 'Only PDF, JPG and PNG files are allowed.'
    #             )

    #         if not valid_content:
    #             raise ValidationError(
    #                 'The file content does not match its extension.'
    #             )

    #         attachment = self.env['ir.attachment'].create({
    #             'name': record.file_name,
    #             'type': 'binary',
    #             'datas': record.upload_file,
    #             'mimetype': mimetype,
    #             'res_model': record._name,
    #             'res_id': record.id,
    #         })

    #         record.write({
    #             'attachment_id': attachment.id,
    #             'upload_file': False,
    #             'file_name': False,
    #         })
    

    @api.constrains('upload_file', 'file_name')
    def _check_file_type(self):
        for record in self:
            if not record.upload_file:
                continue

            file_name = (record.file_name or '').lower()

            try:
                file_content = base64.b64decode(
                    record.upload_file,
                    validate=True
                )
            except (binascii.Error, ValueError):
                raise ValidationError('Invalid uploaded file.')

            if file_name.endswith('.pdf'):
                valid = file_content.startswith(b'%PDF-')

            elif file_name.endswith(('.jpg', '.jpeg')):
                valid = file_content.startswith(b'\xff\xd8\xff')

            elif file_name.endswith('.png'):
                valid = file_content.startswith(b'\x89PNG\r\n\x1a\n')

            else:
                raise ValidationError(
                    'Only PDF, JPG and PNG files are allowed.'
                )

            if not valid:
                raise ValidationError(
                    'The file content does not match its extension.'
                )

    # Submit
    def action_submit(self):
        for record in self:
            if not record.upload_file:
                raise UserError(
                    'Upload a document before submitting it.'
                )

            if record.state not in ('draft', 'rejected'):
                raise UserError(
                    'Only Draft or Rejected documents can be submitted.'
                )

            record.write({
                'state': 'submitted',
                'verified_by': False,
                'verified_at': False,
            })

    # Verify
    def action_verify(self):
        # if not self.env.user.has_group(
        #     'car_rental.group_documents_manager'
        # ):
        #     raise UserError(
        #         'You are not allowed to verify documents.'
        #     )

        for record in self:
            if record.state != 'submitted':
                raise UserError(
                    'Only submitted documents can be verified.'
                )

            if not record.upload_file:
                raise UserError(
                    'A document cannot be verified without an attachment.'
                )

            record.write({
                'state': 'verified',
                'verified_by': self.env.user.id,
                'verified_at': fields.Datetime.now(),
            })

    # Reject
    def action_reject(self):
        # if not self.env.user.has_group(
        #     'car_rental.group_documents_manager'
        # ):
        #     raise UserError(
        #         'You are not allowed to reject documents.'
        #     )

        for record in self:
            if record.state != 'submitted':
                raise UserError(
                    'Only submitted documents can be rejected.'
                )

            record.write({
                'state': 'rejected',
                'verified_by': self.env.user.id,
                'verified_at': fields.Datetime.now(),
            })


