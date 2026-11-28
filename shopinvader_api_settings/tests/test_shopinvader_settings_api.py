# Copyright 2024 ACSONE SA/NV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


from odoo.tests.common import tagged

from .common import TestShopinvaderSettingsApiCommon


@tagged("post_install", "-at_install")
class TestShopinvaderSettingsApi(TestShopinvaderSettingsApiCommon):
    def test_get_settings(self):
        settings = self._call_test_client("/settings")
        # res.partner.title is removed from Odoo 19.0
        self.assertNotIn("partner_titles", settings)

        countries = settings.get("countries")
        self.assertTrue(countries)
        self.assertTrue(countries[0].get("id"))
        self.assertTrue(countries[0].get("code"))
        self.assertTrue(countries[0].get("name"))

        langs = settings.get("langs")
        self.assertTrue(langs)
        self.assertTrue(langs[0].get("id"))
        self.assertTrue(langs[0].get("code"))
        self.assertTrue(langs[0].get("name"))
