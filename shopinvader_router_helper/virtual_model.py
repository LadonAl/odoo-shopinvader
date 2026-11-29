# Copyright 2026 Akretion (http://www.akretion.com).
# @author Florian Mounier <florian.mounier@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import models
from odoo.fields import Field
from odoo.orm.environments import Transaction

# Add a way to flag virtual fields as virtual
Field._virtual = False


class VirtualModel(models.AbstractModel):
    """
    A virtual model is a model without a database table that you can use
    to hold data in its fields for the lifespan of a request.

    It handles standard odoo fields, relations, computed and related fields.

    It is resilient to cache invalidation.
    """

    _auto = False
    _register = False
    _abstract = True
    _virtual = True

    def _post_model_setup__(self):
        rv = super()._post_model_setup__()
        # Flag all virtual models fields as virtual
        for field in self._fields.values():
            field._virtual = True

        return rv


# Patch Field._invalidate_cache to keep virtual fields when a whole field is
# invalidated, since they are not stored in the database but we want to keep
# them in case of cache invalidation.
field_invalidate_cache = Field._invalidate_cache


def _invalidate_cache(self, env, ids=None):
    if ids is None and self._virtual:
        return
    return field_invalidate_cache(self, env, ids)


Field._invalidate_cache = _invalidate_cache

# Patch Transaction.invalidate_field_data to preserve virtual fields
transaction_invalidate_field_data = Transaction.invalidate_field_data


def invalidate_field_data(self):
    virtual_data = {
        field: value for field, value in self.field_data.items() if field._virtual
    }
    transaction_invalidate_field_data(self)
    self.field_data.update(virtual_data)


Transaction.invalidate_field_data = invalidate_field_data
