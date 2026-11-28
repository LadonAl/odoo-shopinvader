# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests.common import TransactionCase

from odoo.addons.extendable.tests.common import ExtendableMixin

from ..schemas import DeliveryAddress, InvoicingAddress


class TestSchemas(TransactionCase, ExtendableMixin):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.init_extendable_registry()
        cls.addClassCleanup(cls.reset_extendable_registry)

    def test_company_type_person(self):
        partner = self.env["res.partner"].create({"name": "Person"})
        address = DeliveryAddress.from_res_partner(partner)
        self.assertEqual(address.id, partner.id)
        self.assertEqual(address.name, "Person")
        self.assertEqual(address.company_type, "person")

    def test_company_type_company(self):
        partner = self.env["res.partner"].create(
            {"name": "Company", "is_company": True, "vat": "BE0477472701"}
        )
        address = InvoicingAddress.from_res_partner(partner)
        self.assertEqual(address.company_type, "company")
        self.assertEqual(address.vat, "BE0477472701")
