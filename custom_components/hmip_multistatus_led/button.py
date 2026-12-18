"""Bounded manual tests of the selected physical status LED."""

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .const import COLORS


async def async_setup_entry(hass, entry, async_add_entities):
    controller, _task = entry.runtime_data
    async_add_entities([
        ColorTestButton(entry, controller, "color_test", "Farbtest Rot Grün", ("red", "green")),
        ColorTestButton(entry, controller, "all_colors_test", "Farbtest alle 7 Farben", tuple(COLORS)),
    ])


class ColorTestButton(ButtonEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:led-on"

    def __init__(self, entry, controller, suffix, name, colors):
        self._controller = controller
        self._colors = colors
        self._attr_unique_id = f"{entry.entry_id}_{suffix}"
        self._attr_name = f"{entry.title} {name}"

    async def async_press(self):
        self._controller.async_start_test(self._colors)
