"""Graphical setup and options flow: one entry per status LED."""

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er, selector

from .const import (
    BLINK_SINGLE, RESET_BETWEEN_COLORS, NATIVE_TIMER, BRIGHTNESS, COLORS, COLOR_MODES,
    DEFAULT_BRIGHTNESS, DEFAULT_DUTY_LIMIT, DEFAULT_INTERVAL, DOMAIN,
    DUTY_LIMIT, DUTY_SENSORS, HMIP_DOMAIN, INTERVAL, MIN_INTERVAL, TARGET,
    UNAVAILABLE_STATES, TARGET_UID, TEST_ONLY,
)
from .logic import wanted_states


def combined(entry):
    return {**entry.data, **entry.options}


def configured_targets(hass, except_entry=None):
    return {
        entry.data[TARGET] for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.entry_id != except_entry and TARGET in entry.data
    }


def supports_color(state):
    return state is not None and bool(
        COLOR_MODES.intersection(state.attributes.get("supported_color_modes") or [])
    )


def led_candidates(hass):
    """Only registered Homematic local lights that advertise color support."""
    registry = er.async_get(hass)
    return [
        state.entity_id for state in hass.states.async_all("light")
        if (reg := registry.async_get(state.entity_id))
        and reg.platform == HMIP_DOMAIN and supports_color(state)
    ]


def numeric(minimum, maximum, unit):
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=1,
        mode=selector.NumberSelectorMode.BOX, unit_of_measurement=unit,
    ))


def settings_schema(values=None, exclude=()):
    values = values or {}
    fields = {
        vol.Required(INTERVAL, default=values.get(INTERVAL, DEFAULT_INTERVAL)): numeric(MIN_INTERVAL, 300, "s"),
        vol.Required(BRIGHTNESS, default=values.get(BRIGHTNESS, DEFAULT_BRIGHTNESS)): numeric(1, 100, "%"),
        vol.Required(BLINK_SINGLE, default=values.get(BLINK_SINGLE, False)): selector.BooleanSelector(),
        vol.Required(RESET_BETWEEN_COLORS, default=values.get(RESET_BETWEEN_COLORS, True)): selector.BooleanSelector(),
        vol.Required(NATIVE_TIMER, default=values.get(NATIVE_TIMER, True)): selector.BooleanSelector(),
        vol.Optional(DUTY_SENSORS, default=values.get(DUTY_SENSORS, [])): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", multiple=True)
        ),
        vol.Required(DUTY_LIMIT, default=values.get(DUTY_LIMIT, DEFAULT_DUTY_LIMIT)): numeric(10, 95, "%"),
    }
    for color in COLORS:
        key = f"{color}_entities"
        state_key = f"{color}_state"
        fields[vol.Optional(key, default=values.get(key, []))] = selector.EntitySelector(
            selector.EntitySelectorConfig(multiple=True, exclude_entities=list(exclude))
        )
        fields[vol.Required(state_key, default=values.get(state_key, "on"))] = selector.TextSelector()
    return vol.Schema(fields)


def validate_settings(hass, target, values, entry_id=None):
    targets = configured_targets(hass, entry_id) | {target}
    for color in COLORS:
        key = f"{color}_entities"
        entities = values.get(key, [])
        if not entities:
            continue
        registry = er.async_get(hass)
        if targets.intersection(entities) or any((reg := registry.async_get(entity)) and reg.platform == DOMAIN for entity in entities):
            return {key: "managed_led_source"}
        states = wanted_states(values.get(f"{color}_state", "on"))
        if not states or states.intersection(UNAVAILABLE_STATES):
            return {f"{color}_state": "invalid_state"}
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.entry_id == entry_id:
            continue
        other = combined(entry)
        if any(target in other.get(f"{color}_entities", []) for color in COLORS):
            return {"base": "managed_led_source"}
    for entity in values.get(DUTY_SENSORS, []):
        state = hass.states.get(entity)
        if state and state.attributes.get("unit_of_measurement") not in ("%", None):
            return {DUTY_SENSORS: "invalid_duty_unit"}
    return {}


class MultiStatusConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        candidates = set(led_candidates(self.hass)) - configured_targets(self.hass)
        if user_input is not None:
            target = user_input[TARGET]
            if target not in candidates:
                errors[TARGET] = "invalid_led"
            else:
                reg = er.async_get(self.hass).async_get(target)
                self._target_uid = reg.unique_id
                await self.async_set_unique_id(reg.unique_id)
                self._abort_if_unique_id_configured()
                self._target = target
                if user_input.get(TEST_ONLY, False):
                    state = self.hass.states.get(target)
                    return self.async_create_entry(
                        title=state.name if state else target,
                        data={TARGET: target, TARGET_UID: reg.unique_id},
                    )
                return await self.async_step_colors()
        if not candidates:
            return self.async_abort(reason="no_leds")
        schema = vol.Schema({
            vol.Required(TARGET): selector.EntitySelector(selector.EntitySelectorConfig(
                domain="light", include_entities=sorted(candidates)
            )),
            vol.Optional(TEST_ONLY, default=False): selector.BooleanSelector()
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_colors(self, user_input=None):
        errors = {}
        if user_input is not None:
            errors = validate_settings(self.hass, self._target, user_input)
            if not errors:
                self._abort_if_unique_id_configured()
                state = self.hass.states.get(self._target)
                title = state.name if state else self._target
                return self.async_create_entry(
                    title=title, data={TARGET: self._target, TARGET_UID: self._target_uid, **user_input}
                )
        return self.async_show_form(
            step_id="colors", data_schema=settings_schema(
                user_input, configured_targets(self.hass) | {self._target}
            ), errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return MultiStatusOptionsFlow()


class MultiStatusOptionsFlow(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        entry = self.config_entry
        target = entry.data[TARGET]
        errors = {}
        if user_input is not None:
            errors = validate_settings(self.hass, target, user_input, entry.entry_id)
            if not errors:
                return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=settings_schema(
                user_input if user_input is not None else combined(entry),
                configured_targets(self.hass) | {target}
            ),
            errors=errors,
        )
