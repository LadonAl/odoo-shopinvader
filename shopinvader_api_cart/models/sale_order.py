# Copyright 2022 ACSONE SA/NV
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    applied_cart_api_transaction_uuids = fields.Char(readonly=True)

    @api.model
    def _create_empty_cart(self, partner_id):
        # With sale_pdf_quote_builder installed (it is, through sale_management),
        # the default of quotation_document_ids searches fields that only sales
        # users can read, and writing it needs read access on the model: the API
        # user could not create its own cart (19.0).
        return (
            super(SaleOrder, self.sudo())
            ._create_empty_cart(partner_id)
            .with_env(self.env)
        )
