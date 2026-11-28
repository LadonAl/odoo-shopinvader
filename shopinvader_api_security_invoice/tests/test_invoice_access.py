# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""An API user authenticated as partner A only reads the invoices of A.

Each negative test must fail if the access granted by this module is widened
(domain removed, or an unrestricted permission given to one of the user's groups).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from odoo import Command, fields
from odoo.api import Environment
from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.fastapi.dependencies import authenticated_partner_env
from odoo.addons.fastapi.tests.common import FastAPITransactionCase

router = APIRouter()


@router.get("/invoices")
def search_invoices(
    env: Annotated[Environment, Depends(authenticated_partner_env)],
) -> list[int]:
    return env["account.move"].search([]).ids  # pylint: disable=no-search-all


@router.get("/invoices/{move_id}")
def get_invoice(
    move_id: int, env: Annotated[Environment, Depends(authenticated_partner_env)]
) -> dict:
    return {"name": env["account.move"].browse(move_id).read(["name"])[0]["name"]}


@router.get("/invoices/lines/{line_id}")
def get_invoice_line(
    line_id: int, env: Annotated[Environment, Depends(authenticated_partner_env)]
) -> dict:
    line = env["account.move.line"].browse(line_id)
    return {"name": line.read(["name"])[0]["name"]}


@tagged("post_install", "-at_install")
class TestInvoiceAccess(FastAPITransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group = cls.env.ref(
            "shopinvader_api_security_invoice.shopinvader_accounting_user_group"
        )
        cls.api_user = cls.env["res.users"].create(
            {
                "name": "Shop API accounting user",
                "login": "shop_api_accounting_user",
                "group_ids": [Command.set(group.ids)],
            }
        )
        # no chart of accounts is installed without demo data
        receivable = cls.env["account.account"].create(
            {
                "name": "Receivable",
                "code": "TREC",
                "account_type": "asset_receivable",
                "reconcile": True,
            }
        )
        cls.partner_a = cls.env["res.partner"].create(
            {"name": "Partner A", "property_account_receivable_id": receivable.id}
        )
        cls.partner_b = cls.env["res.partner"].create(
            {"name": "Partner B", "property_account_receivable_id": receivable.id}
        )
        cls.journal = cls.env["account.journal"].create(
            {"name": "Sales", "type": "sale", "code": "TSAL"}
        )
        cls.income_account = cls.env["account.account"].create(
            {"name": "Income", "code": "TINC", "account_type": "income"}
        )
        cls.invoice_a = cls._create_invoice(cls.partner_a)
        cls.invoice_b = cls._create_invoice(cls.partner_b)
        cls.line_a = cls.invoice_a.invoice_line_ids
        cls.line_b = cls.invoice_b.invoice_line_ids
        cls.default_fastapi_running_user = cls.api_user
        cls.default_fastapi_authenticated_partner = cls.partner_a.with_user(
            cls.api_user
        )
        cls.default_fastapi_router = router

    @classmethod
    def _create_invoice(cls, partner):
        return cls.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": partner.id,
                "journal_id": cls.journal.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": f"Line of {partner.name}",
                            "quantity": 1,
                            "price_unit": 100,
                            "account_id": cls.income_account.id,
                        }
                    )
                ],
            }
        )

    def _api_env(self, partner=None):
        """The environment `authenticated_partner_env` gives an endpoint."""
        if partner is None:
            partner = self.partner_a
        env = (
            partner.with_user(self.api_user)
            .with_context(authenticated_partner_id=partner.id)
            .env
        )
        self.assertFalse(env.su)
        # nothing may be served from a cache filled by the superuser
        env.invalidate_all()
        return env

    def _assert_denied(self, records, operation):
        with self.assertRaises(AccessError):
            records.check_access(operation)

    # account.move

    def test_search_invoices_only_own(self):
        moves = self._api_env()["account.move"].search(
            [("id", "in", (self.invoice_a | self.invoice_b).ids)]
        )
        self.assertEqual(moves.ids, self.invoice_a.ids)

    def test_read_own_invoice(self):
        move = self.invoice_a.with_env(self._api_env())
        self.assertEqual(move.read(["name"])[0]["name"], self.invoice_a.name)

    def test_read_other_invoice(self):
        move = self.invoice_b.with_env(self._api_env())
        with self.assertRaises(AccessError):
            move.read(["name"])

    def test_no_write_create_unlink_on_invoices(self):
        # reading its own invoices is all that was ever granted
        env = self._api_env()
        for move in self.invoice_a | self.invoice_b:
            move = move.with_env(env)
            for operation in ("write", "create", "unlink"):
                self._assert_denied(move, operation)
            with self.assertRaises(AccessError):
                move.write({"ref": "changed"})
            with self.assertRaises(AccessError):
                move.unlink()
        with self.assertRaises(AccessError):
            env["account.move"].create(
                {"move_type": "out_invoice", "partner_id": self.partner_a.id}
            )
        self.assertFalse((self.invoice_a | self.invoice_b).filtered("ref"))

    def test_no_authenticated_partner(self):
        env = self.invoice_a.with_user(self.api_user).env
        self.assertNotIn("authenticated_partner_id", env.context)
        env.invalidate_all()
        self.assertFalse(env["account.move"].search([("id", "in", self.invoice_a.ids)]))
        with self.assertRaises(AccessError):
            self.invoice_a.with_env(env).read(["name"])

    def test_authenticated_partner_b(self):
        # the same user authenticated as B reads B's invoices, and not A's
        moves = self._api_env(self.partner_b)["account.move"].search(
            [("id", "in", (self.invoice_a | self.invoice_b).ids)]
        )
        self.assertEqual(moves.ids, self.invoice_b.ids)

    # account.move.line

    def test_search_lines_only_own(self):
        all_lines = (self.invoice_a | self.invoice_b).line_ids
        lines = self._api_env()["account.move.line"].search(
            [("id", "in", all_lines.ids)]
        )
        self.assertTrue(lines)
        self.assertEqual(set(lines.ids), set(self.invoice_a.line_ids.ids))

    def test_read_own_line(self):
        line = self.line_a.with_env(self._api_env())
        self.assertEqual(line.read(["name"])[0]["name"], self.line_a.name)

    def test_read_other_line(self):
        line = self.line_b.with_env(self._api_env())
        with self.assertRaises(AccessError):
            line.read(["name"])

    def test_no_write_create_unlink_on_lines(self):
        env = self._api_env()
        for line in self.line_a | self.line_b:
            line = line.with_env(env)
            for operation in ("write", "create", "unlink"):
                self._assert_denied(line, operation)
            with self.assertRaises(AccessError):
                line.write({"name": "changed"})

    # through a request served by FastAPI

    def test_http_search_invoices(self):
        self.env.invalidate_all()
        with self._create_test_client() as client:
            response = client.get("/invoices")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn(self.invoice_a.id, response.json())
        self.assertNotIn(self.invoice_b.id, response.json())

    def test_http_get_own_invoice(self):
        self.env.invalidate_all()
        with self._create_test_client() as client:
            response = client.get(f"/invoices/{self.invoice_a.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["name"], self.invoice_a.name)

    def test_http_get_other_invoice(self):
        self.env.invalidate_all()
        with self._create_test_client(raise_server_exceptions=False) as client:
            response = client.get(f"/invoices/{self.invoice_b.id}")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_http_get_own_line(self):
        self.env.invalidate_all()
        with self._create_test_client() as client:
            response = client.get(f"/invoices/lines/{self.line_a.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_http_get_other_line(self):
        self.env.invalidate_all()
        with self._create_test_client(raise_server_exceptions=False) as client:
            response = client.get(f"/invoices/lines/{self.line_b.id}")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
