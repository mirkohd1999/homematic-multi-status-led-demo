"""Homematic Multi-Status LED integration."""

import asyncio
from contextlib import suppress

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import entity_registry as er

from .const import COLORS, DOMAIN, HMIP_DOMAIN, TARGET, TARGET_UID
from .controller import CommandGate, LEDController

PLATFORMS = [Platform.SENSOR, Platform.BUTTON]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    config = {**entry.data, **entry.options}
    target = config[TARGET]
    registry = er.async_get(hass)

    def target_validator():
        reg = registry.async_get(target)
        return bool(reg and reg.platform == HMIP_DOMAIN and reg.unique_id == config[TARGET_UID])

    if not target_validator():
        raise ConfigEntryError("Configured LED was renamed or removed; remove and add this entry again")
    targets = {
        other.data[TARGET] for other in hass.config_entries.async_entries(DOMAIN)
        if TARGET in other.data
    }
    if any(targets.intersection(config.get(f"{color}_entities", [])) for color in COLORS):
        raise ConfigEntryError("Managed LED cannot be a status source")
    shared = hass.data.setdefault(DOMAIN, {"gate": CommandGate(), "controllers": {}})
    controllers = shared["controllers"]
    if any(controller.target == target for controller in controllers.values()):
        raise ConfigEntryError("This LED is already managed")
    controller = LEDController(hass, config, shared["gate"], target_validator)
    entry.runtime_data = (controller, None)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    controller.start_tracking()
    task = entry.async_create_background_task(hass, controller.run(), f"{DOMAIN}:{target}")
    entry.runtime_data = (controller, task)
    controllers[entry.entry_id] = controller
    entry.async_on_unload(controller.stop_tracking)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    controller, task = entry.runtime_data
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    controller.stop_tracking()
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    hass.data[DOMAIN]["controllers"].pop(entry.entry_id, None)
    # Intentionally leave the last LED state unchanged; avoid extra radio traffic
    # and avoid switching lamps during reload. Next setup reconciles its state.
    return True
