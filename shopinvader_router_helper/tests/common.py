# Copyright 2026 Akretion (http://www.akretion.com).
# @author Florian Mounier <florian.mounier@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo.orm.model_classes import add_to_registry
from odoo.orm.models import MetaModel

from odoo.addons.fastapi.tests.common import FastAPITransactionCase


def load_fake_models(test, *model_defs):
    """Load model definitions of the tests in the registry until ``test`` ends.

    The definitions can add models or extend existing ones.
    """
    registry = test.env.registry
    names = [model_def._name for model_def in model_defs]
    snapshot = {
        name: (registry[name]._base_classes__, dict(registry[name]._inherit_module))
        for name in names
        if name in registry
    }

    def restore():
        for name in set(names) & set(registry):
            if name not in snapshot:
                del registry[name]
                continue
            model_cls = registry[name]
            bases, inherit_module = snapshot[name]
            for parent in model_cls._inherit_module.keys() - inherit_module.keys():
                registry[parent]._inherit_children.discard(name)
            model_cls._base_classes__ = bases
            model_cls._inherit_module = inherit_module
        registry._setup_models__(test.env.cr, list(snapshot))

    test.addCleanup(restore)
    for model_def in model_defs:
        # importing a definition registers it for its module: take it out, or
        # it would be loaded again with the next registry
        definitions = MetaModel._module_to_models__[model_def._module]
        if model_def in definitions:
            definitions.remove(model_def)
        add_to_registry(registry, model_def)
    registry._setup_models__(test.env.cr, names)
    registry.init_models(test.env.cr, names, {"models_to_check": True})


class CommonFastAPIEndpointCase(FastAPITransactionCase):
    @classmethod
    def setUpEndpoint(cls, endpoint, api_user=None, default_partner=None):
        cls.endpoint = cls.env.ref(endpoint) if isinstance(endpoint, str) else endpoint

        cls.env = cls.env(
            context=dict(
                **cls.env.context,
                # Since env often comes from the authenticated_partner which
                # doesn't use odoo_env dependency in tests we need to set
                # the context explicitly for all the cases:
                **cls.endpoint._get_app_context(),
            )
        )

        # Set up endpoint app
        cls.default_fastapi_app = cls.endpoint._get_app()

        # Set up endpoint dependency overrides except for partners
        # (These are set by default_fastapi_authenticated_partner or directly
        # partner in _create_test_client)
        cls.default_fastapi_dependency_overrides = {
            k: v
            for k, v in cls.default_fastapi_app.dependency_overrides.items()
            if k.__name__
            not in (
                "authenticated_partner_impl",
                "optionally_authenticated_partner_impl",
            )
        }

        if api_user:
            api_user = cls.env.ref(api_user) if isinstance(api_user, str) else api_user
            cls.default_fastapi_running_user = api_user

        if default_partner:
            cls.partner = (
                cls.env.ref(default_partner)
                if isinstance(default_partner, str)
                else default_partner
            )
            cls.default_fastapi_authenticated_partner = cls.partner

    def setUp(self):
        super().setUp()
        from .models import (
            RouterHelperTestBase,
            RouterHelperTestContext,
            RouterHelperTestModelBound,
            RouterHelperTestModelBoundNoDomain,
            RouterHelperTestRelations,
        )

        load_fake_models(
            self,
            RouterHelperTestBase,
            RouterHelperTestContext,
            RouterHelperTestModelBound,
            RouterHelperTestModelBoundNoDomain,
            RouterHelperTestRelations,
        )
