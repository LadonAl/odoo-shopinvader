# Copyright 2024 ACSONE SA/NV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from extendable_pydantic import StrictExtendableBaseModel
from pydantic import Field

from .country import Country
from .lang import Lang


class Settings(StrictExtendableBaseModel):
    countries: list[Country] = Field(default_factory=list)
    langs: list[Lang] = Field(default_factory=list)
