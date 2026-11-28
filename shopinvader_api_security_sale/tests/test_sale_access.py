# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""An API user authenticated as partner A only reaches the sale orders of A.

Each negative test must fail if the access granted by this module is widened
(domain removed, or an unrestricted permission given to one of the user's groups).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from odoo import Command
from odoo.api import Environment
from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.fastapi.dependencies import authenticated_partner_env
from odoo.addons.fastapi.tests.common import FastAPITransactionCase

router = APIRouter()


@router.get("/orders")
def search_orders(
    env: Annotated[Environment, Depends(authenticated_partner_env)],
) -> list[int]:
    return env["sale.order"].search([]).ids  # pylint: disable=no-search-all


@router.get("/orders/{order_id}")
def get_order(
    order_id: int, env: Annotated[Environment, Depends(authenticated_partner_env)]
) -> dict:
    return {"name": env["sale.order"].browse(order_id).read(["name"])[0]["name"]}


@router.post("/orders/{order_id}/reference")
def set_order_reference(
    order_id: int,
    reference: str,
    env: Annotated[Environment, Depends(authenticated_partner_env)],
) -> dict:
    env["sale.order"].browse(order_id).write({"client_order_ref": reference})
    return {}


@router.delete("/orders/lines/{line_id}")
def delete_order_line(
    line_id: int, env: Annotated[Environment, Depends(authenticated_partner_env)]
) -> dict:
    env["sale.order.line"].browse(line_id).unlink()
    return {}


@tagged("post_install", "-at_install")
class TestSaleAccess(FastAPITransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group = cls.env.ref("shopinvader_api_security_sale.shopinvader_sale_user_group")
        cls.api_user = cls.env["res.users"].create(
            {
                "name": "Shop API sale user",
                "login": "shop_api_sale_user",
                "group_ids": [Command.set(group.ids)],
            }
        )
        cls.partner_a = cls.env["res.partner"].create({"name": "Partner A"})
        cls.partner_b = cls.env["res.partner"].create({"name": "Partner B"})
        cls.product = cls.env["product.product"].create(
            {"name": "Product", "list_price": 10.0}
        )
        cls.order_a = cls._create_order(cls.partner_a)
        cls.order_b = cls._create_order(cls.partner_b)
        cls.line_a = cls.order_a.order_line
        cls.line_b = cls.order_b.order_line
        cls.default_fastapi_running_user = cls.api_user
        cls.default_fastapi_authenticated_partner = cls.partner_a.with_user(
            cls.api_user
        )
        cls.default_fastapi_router = router

    @classmethod
    def _create_order(cls, partner):
        return cls.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "order_line": [
                    Command.create({"product_id": cls.product.id, "product_uom_qty": 1})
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

    # sale.order

    def test_search_orders_only_own(self):
        orders = self._api_env()["sale.order"].search(
            [("id", "in", (self.order_a | self.order_b).ids)]
        )
        self.assertEqual(orders.ids, self.order_a.ids)

    def test_read_own_order(self):
        order = self.order_a.with_env(self._api_env())
        self.assertEqual(order.read(["name"])[0]["name"], self.order_a.name)

    def test_read_other_order(self):
        order = self.order_b.with_env(self._api_env())
        with self.assertRaises(AccessError):
            order.read(["name"])

    def test_write_own_order(self):
        self.order_a.with_env(self._api_env()).write({"client_order_ref": "own"})
        self.assertEqual(self.order_a.client_order_ref, "own")

    def test_write_other_order(self):
        order = self.order_b.with_env(self._api_env())
        with self.assertRaises(AccessError):
            order.write({"client_order_ref": "other"})

    # The create tests check the access decision `create` calls on the new record
    # (`check_access("create")`): a real create also reads models this module does not
    # grant (sequence, company, taxes...), which depend on the other modules installed.

    def test_create_own_order(self):
        self.order_a.with_env(self._api_env()).check_access("create")

    def test_create_other_order(self):
        with self.assertRaises(AccessError):
            self.order_b.with_env(self._api_env()).check_access("create")

    def test_unlink_orders(self):
        # deleting an order was never granted, not even an order of its own
        env = self._api_env()
        for order in self.order_a | self.order_b:
            with self.assertRaises(AccessError):
                order.with_env(env).unlink()
        self.assertEqual(len((self.order_a | self.order_b).exists()), 2)

    def test_no_authenticated_partner(self):
        env = self.order_a.with_user(self.api_user).env
        self.assertNotIn("authenticated_partner_id", env.context)
        env.invalidate_all()
        orders = env["sale.order"].search([("id", "in", self.order_a.ids)])
        self.assertFalse(orders)
        with self.assertRaises(AccessError):
            self.order_a.with_env(env).read(["name"])

    def test_authenticated_partner_b(self):
        # the same user authenticated as B reaches B's orders, and not A's
        env = self._api_env(self.partner_b)
        orders = env["sale.order"].search(
            [("id", "in", (self.order_a | self.order_b).ids)]
        )
        self.assertEqual(orders.ids, self.order_b.ids)

    # sale.order.line

    def test_search_lines_only_own(self):
        lines = self._api_env()["sale.order.line"].search(
            [("id", "in", (self.line_a | self.line_b).ids)]
        )
        self.assertEqual(lines.ids, self.line_a.ids)

    def test_read_own_line(self):
        line = self.line_a.with_env(self._api_env())
        self.assertEqual(line.read(["product_uom_qty"])[0]["product_uom_qty"], 1)

    def test_read_other_line(self):
        line = self.line_b.with_env(self._api_env())
        with self.assertRaises(AccessError):
            line.read(["product_uom_qty"])

    def test_write_own_line(self):
        self.line_a.with_env(self._api_env()).write({"name": "own"})
        self.assertEqual(self.line_a.name, "own")

    def test_write_other_line(self):
        line = self.line_b.with_env(self._api_env())
        # checked on the line itself: writing a line may also read its order
        with self.assertRaises(AccessError):
            line.check_access("write")
        with self.assertRaises(AccessError):
            line.write({"name": "other"})

    def test_create_line_own_order(self):
        self.line_a.with_env(self._api_env()).check_access("create")

    def test_create_line_other_order(self):
        with self.assertRaises(AccessError):
            self.line_b.with_env(self._api_env()).check_access("create")

    def test_unlink_own_line(self):
        self.line_a.with_env(self._api_env()).unlink()
        self.assertFalse(self.line_a.exists())

    def test_unlink_other_line(self):
        line = self.line_b.with_env(self._api_env())
        with self.assertRaises(AccessError):
            line.unlink()
        self.assertTrue(self.line_b.exists())

    # through a request served by FastAPI

    def test_http_search_orders(self):
        self.env.invalidate_all()
        with self._create_test_client() as client:
            response = client.get("/orders")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn(self.order_a.id, response.json())
        self.assertNotIn(self.order_b.id, response.json())

    def test_http_get_own_order(self):
        self.env.invalidate_all()
        with self._create_test_client() as client:
            response = client.get(f"/orders/{self.order_a.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["name"], self.order_a.name)

    def test_http_get_other_order(self):
        self.env.invalidate_all()
        with self._create_test_client(raise_server_exceptions=False) as client:
            response = client.get(f"/orders/{self.order_b.id}")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_http_write_own_order(self):
        with self._create_test_client() as client:
            response = client.post(
                f"/orders/{self.order_a.id}/reference", params={"reference": "own"}
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.order_a.client_order_ref, "own")

    def test_http_write_other_order(self):
        with self._create_test_client(raise_server_exceptions=False) as client:
            response = client.post(
                f"/orders/{self.order_b.id}/reference", params={"reference": "other"}
            )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(self.order_b.client_order_ref)

    def test_http_delete_other_line(self):
        with self._create_test_client(raise_server_exceptions=False) as client:
            response = client.delete(f"/orders/lines/{self.line_b.id}")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(self.line_b.exists())

    def test_http_delete_own_line(self):
        with self._create_test_client() as client:
            response = client.delete(f"/orders/lines/{self.line_a.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(self.line_a.exists())
