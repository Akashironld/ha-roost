"""Buttons: learn now, import the heat pump's history (from Weheat, or Home Assistant's statistics for a Quatt), warm up
for a while (and end it)."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RoostConfigEntry
from .const import WEHEAT_IMPORT_DAYS
from .entity import RoostEntity

# read only (the manager computes everything): no limit on parallel updates
PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: RoostConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    m = entry.runtime_data
    async_add_entities([LearnButton(m), ImportButton(m), WarmUpButton(m), WarmUpEndButton(m)])


class LearnButton(RoostEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, mgr) -> None:
        super().__init__(mgr, "learn_now")

    async def async_press(self) -> None:
        self.mgr.spawn(self.mgr.learner.async_learn(), "learning")


class ImportButton(RoostEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, mgr) -> None:
        super().__init__(mgr, "import_history")

    async def async_press(self) -> None:
        self.mgr.spawn(self.mgr.wh.async_import(WEHEAT_IMPORT_DAYS), "weheat import")


class WarmUpButton(RoostEntity, ButtonEntity):
    """Warmer for a while ("I'm cold"): comfort + 1 °C for 2 hours (the service roost.warm_up takes a temperature and
    hours)."""

    def __init__(self, mgr) -> None:
        super().__init__(mgr, "warm_up")

    async def async_press(self) -> None:
        await self.mgr.care.async_warm_up(None, 2.0)


class WarmUpEndButton(RoostEntity, ButtonEntity):
    def __init__(self, mgr) -> None:
        super().__init__(mgr, "warm_up_end")

    async def async_press(self) -> None:
        await self.mgr.care.async_warm_up_end()
