"""Event-driven LED control with a shared command gap and duty-cycle guard."""

import asyncio
import logging

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    BLINK_MULTIPLE, BLINK_SINGLE, BRIGHTNESS, COLORS, COLOR_MODES,
    DEFAULT_BRIGHTNESS, DEFAULT_DUTY_LIMIT, DEFAULT_INTERVAL, DUTY_LIMIT,
    DUTY_SENSORS, GLOBAL_GAP, INTERVAL, MIN_INTERVAL, RETRY_DELAY, TARGET,
    UNAVAILABLE_STATES,
)
from .logic import Rotation, active_colors, duty_is_blocked, effect_for

_LOGGER = logging.getLogger(__name__)
_NOT_SENT = object()


class CommandGate:
    """Serialize this integration's local requests; not a measured radio limit."""

    def __init__(self):
        self.lock = asyncio.Lock()
        self.next_at = 0.0

    async def wait(self):
        delay = self.next_at - asyncio.get_running_loop().time()
        if delay > 0:
            await asyncio.sleep(delay)

    def mark(self):
        self.next_at = asyncio.get_running_loop().time() + GLOBAL_GAP


class LEDController:
    def __init__(self, hass, config, gate, target_validator=lambda: True):
        self.hass = hass
        self.config = config
        self.gate = gate
        self.target_validator = target_validator
        self.target = config[TARGET]
        self.sources = {
            entity for color in COLORS for entity in config.get(f"{color}_entities", [])
        }
        self.duty_sensors = config.get(DUTY_SENSORS, [])
        self.wake = asyncio.Event()
        self.rotation = Rotation(max(MIN_INTERVAL, float(config.get(INTERVAL, DEFAULT_INTERVAL))))
        self.sent = _NOT_SENT
        self.retry_at = 0.0
        self.blocked = None
        self.target_ready = False
        self.unsubscribe = None

    @staticmethod
    def _value(state):
        return state.state if state is not None else None

    @staticmethod
    def _ready(state):
        return state is not None and state.state not in UNAVAILABLE_STATES and bool(
            COLOR_MODES.intersection(state.attributes.get("supported_color_modes") or [])
        )

    @callback
    def _on_state_changed(self, event):
        data = event.data
        old, new = data.get("old_state"), data.get("new_state")
        if data.get("entity_id") == self.target:
            old_effects = old.attributes.get("effect_list") if old else None
            new_effects = new.attributes.get("effect_list") if new else None
            if self._ready(old) != self._ready(new) or old_effects != new_effects:
                self.sent = _NOT_SENT
                self.wake.set()
        elif self._value(old) != self._value(new):
            self.wake.set()

    @callback
    def start_tracking(self):
        self.unsubscribe = async_track_state_change_event(
            self.hass, sorted(self.sources | set(self.duty_sensors) | {self.target}),
            self._on_state_changed,
        )

    @callback
    def stop_tracking(self):
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None

    async def _wait(self, delay=None):
        if delay is None:
            await self.wake.wait()
        elif delay > 0:
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=delay)
            except TimeoutError:
                pass

    def _duty_blocked(self):
        return duty_is_blocked(
            [self._value(self.hass.states.get(entity)) for entity in self.duty_sensors],
            float(self.config.get(DUTY_LIMIT, DEFAULT_DUTY_LIMIT)),
        )

    async def run(self):
        loop = asyncio.get_running_loop()
        while True:
            self.wake.clear()
            state = self.hass.states.get(self.target)
            if not self.target_validator() or not self._ready(state):
                self.sent = _NOT_SENT
                self.target_ready = False
                await self._wait()
                continue
            if not self.target_ready:
                self.sent = _NOT_SENT
                self.target_ready = True
            blocked = self._duty_blocked()
            if blocked != self.blocked:
                if blocked:
                    _LOGGER.warning("Duty-cycle protection paused %s: limit exceeded or sensor invalid", self.target)
                elif self.blocked is True:
                    _LOGGER.info("Duty-cycle protection released %s", self.target)
                    self.sent = _NOT_SENT
                self.blocked = blocked
            if blocked:
                await self._wait()
                continue

            now = loop.time()
            if now < self.retry_at:
                await self._wait(self.retry_at - now)
                continue
            active = active_colors(self.config, {
                entity: self._value(self.hass.states.get(entity)) for entity in self.sources
            })
            color = self.rotation.choose(active, now)
            blink = (
                self.config.get(BLINK_MULTIPLE, True) if len(active) > 1
                else self.config.get(BLINK_SINGLE, False)
            )
            effect = effect_for(state.attributes.get("effect_list"), bool(blink)) if color else None
            signature = (color, effect)
            if signature != self.sent:
                # The physical LED is already off; no need to send an off command at startup.
                if color is None and state.state == "off" and self.sent is _NOT_SENT:
                    self.sent = signature
                else:
                    try:
                        async with self.gate.lock:
                            await self.gate.wait()
                            # Changes received while queued must be re-evaluated, never sent stale.
                            if (self.wake.is_set() or self._duty_blocked()
                                or not self.target_validator()
                                or not self._ready(self.hass.states.get(self.target))):
                                continue
                            data = {"entity_id": self.target}
                            service = "turn_off"
                            if color:
                                service = "turn_on"
                                data["rgb_color"] = list(COLORS[color])
                                data["brightness_pct"] = int(self.config.get(BRIGHTNESS, DEFAULT_BRIGHTNESS))
                                if effect is not None:
                                    data["effect"] = effect
                            try:
                                await self.hass.services.async_call("light", service, data, blocking=True)
                            finally:
                                self.gate.mark()
                        self.sent = signature
                    except Exception:
                        # Keep retrying slowly; no burst loop if CCU is unreachable.
                        _LOGGER.exception("LED command failed for %s; retrying in %.0f s", self.target, RETRY_DELAY)
                        self.sent = _NOT_SENT
                        self.retry_at = loop.time() + RETRY_DELAY
                        continue

            self.retry_at = 0.0
            self.rotation.commit(active, color, loop.time())
            deadline = self.rotation.deadline
            await self._wait(None if deadline is None else max(0, deadline - loop.time()))
