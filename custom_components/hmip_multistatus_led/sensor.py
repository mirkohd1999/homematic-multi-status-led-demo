"""Diagnostic sensor to distinguish status matching, rotation and LED feedback."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory


async def async_setup_entry(hass, entry, async_add_entities):
    controller, _task = entry.runtime_data
    async_add_entities([StatusColorsSensor(entry, controller)])


class StatusColorsSensor(SensorEntity):
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:led-outline"

    def __init__(self, entry, controller):
        self._controller = controller
        self._attr_unique_id = f"{entry.entry_id}_status_colors"
        self._attr_name = f"{entry.title} Statusfarben"

    @property
    def native_value(self):
        return self._controller.diagnostic["active_count"]

    @property
    def extra_state_attributes(self):
        return {
            key: value for key, value in self._controller.diagnostic.items()
            if key != "active_count"
        }

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self._controller.add_listener(self.async_write_ha_state))
