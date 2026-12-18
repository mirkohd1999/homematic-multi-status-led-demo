"""Event-driven LED control with a shared command gap and duty-cycle guard."""

import asyncio
import logging

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    BLINK_SINGLE, RESET_BETWEEN_COLORS, TEST_INTERVAL, TEST_TIMEOUT, FULL_TEST_TIMEOUT, BRIGHTNESS, COLORS, COLOR_MODES, HS_COLORS,
    DEFAULT_BRIGHTNESS, DEFAULT_DUTY_LIMIT, DEFAULT_INTERVAL, DUTY_LIMIT,
    DUTY_SENSORS, GLOBAL_GAP, INTERVAL, MIN_INTERVAL, RETRY_DELAY, TARGET,
    UNAVAILABLE_STATES, FAST_GAP, SLOW_INTERVAL, TEST_COOLDOWN, HMIP_DOMAIN, TIMER_SERVICE, NATIVE_TIMER,
)
from .logic import Rotation, active_colors, duty_is_blocked, effect_for

_LOGGER = logging.getLogger(__name__)
_NOT_SENT = object()


class CommandGate:
    """Serialize this integration's local requests; not a measured radio limit."""

    def __init__(self):
        self.lock = asyncio.Lock()
        self.next_at = 0.0
        self.last_at = -float("inf")
        self.test_owner = None
        self.next_test_at = 0.0

    def begin_test(self, owner):
        now = asyncio.get_running_loop().time()
        if self.test_owner is not None or now < self.next_test_at:
            return False
        self.test_owner = owner
        self.next_test_at = now + TEST_COOLDOWN
        return True

    def end_test(self, owner):
        if self.test_owner is owner:
            self.test_owner = None

    async def wait(self, gap=None):
        gap = GLOBAL_GAP if gap is None else gap
        delay = max(self.next_at, self.last_at + gap) - asyncio.get_running_loop().time()
        if delay > 0:
            await asyncio.sleep(delay)

    def mark(self, gap=None):
        self.last_at = asyncio.get_running_loop().time()
        self.next_at = self.last_at + (GLOBAL_GAP if gap is None else gap)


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
        self.requested_interval = max(MIN_INTERVAL, float(config.get(INTERVAL, DEFAULT_INTERVAL)))
        self.rotation = Rotation(self.requested_interval)
        self.timer_failed = False
        self.timer_armed = False
        self.pulse_until = 0.0
        self.sent = _NOT_SENT
        self.in_dark_pause = False
        self.test_until = None
        self.test_rotation = None
        self.test_colors = ()
        self.test_generation = 0
        self.test_changed_led = False
        self.test_cleanup_pending = False
        self.retry_at = 0.0
        self.blocked = None
        self.target_ready = False
        self.unsubscribe = None
        self.listeners = set()
        self.diagnostic = {
            "target_led": self.target,
            "active_colors": [],
            "active_count": 0,
            "status": "starting",
            "requested_color": None,
            "last_sent_color": None,
            "last_sent_effect": None,
            "reported_hs_color": None,
            "reported_rgb_color": None,
            "reported_effect": None,
            "source_states": {},
            "seconds_per_color": self.rotation.interval,
            "requested_seconds_per_color": self.requested_interval,
            "speed_mode": "normal",
            "test_message": None,
            "last_error": None,
            "last_sent_action": None,
            "test_active": False,
            "display_colors": [],
            "reset_between_colors": self.config.get(RESET_BETWEEN_COLORS, True),
        }

    @staticmethod
    def _value(state):
        return state.state if state is not None else None

    @staticmethod
    def _ready(state):
        return state is not None and state.state not in UNAVAILABLE_STATES and bool(
            COLOR_MODES.intersection(state.attributes.get("supported_color_modes") or [])
        )

    @callback
    def add_listener(self, listener):
        self.listeners.add(listener)
        return lambda: self.listeners.discard(listener)

    @callback
    def _publish(self, **changes):
        previous = self.diagnostic
        updated = {**previous, **changes}
        if updated == previous:
            return
        self.diagnostic = updated
        for listener in tuple(self.listeners):
            try:
                listener()
            except Exception:
                _LOGGER.exception("Cannot publish status diagnostic for %s", self.target)

    @callback
    def _reported(self, state):
        attrs = state.attributes if state else {}
        self._publish(
            reported_state=self._value(state),
            reported_hs_color=attrs.get("hs_color"),
            reported_rgb_color=attrs.get("rgb_color"),
            reported_effect=attrs.get("effect"),
        )

    @callback
    def _on_state_changed(self, event):
        data = event.data
        old, new = data.get("old_state"), data.get("new_state")
        if data.get("entity_id") == self.target:
            self._reported(new)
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
        self.gate.end_test(self)
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None

    @callback
    def async_start_test(self, colors=("red", "green")):
        """Start a bounded color test, independent of status assignments."""
        if self.test_until is not None:
            return
        self.test_colors = tuple(color for color in COLORS if color in colors)
        if len(self.test_colors) < 2:
            return
        if not self.gate.begin_test(self):
            self._publish(test_message="cooldown_or_another_test")
            return
        duration = FULL_TEST_TIMEOUT if len(self.test_colors) > 2 else TEST_TIMEOUT
        self.test_until = asyncio.get_running_loop().time() + duration
        self.test_rotation = Rotation(TEST_INTERVAL)
        self.test_changed_led = False
        self.test_generation += 1
        self._publish(test_active=True, test_message=None)
        self.wake.set()

    @callback
    def _finish_test(self):
        self.gate.end_test(self)
        self.test_until = None
        self.test_rotation = None
        self.test_colors = ()
        self.test_cleanup_pending = self.test_changed_led and not self.sources
        self.test_generation += 1
        self.rotation = Rotation(self.rotation.interval)
        self._publish(test_active=False, test_message="finished")

    def _actual_active(self):
        source_states = {
            entity: self._value(self.hass.states.get(entity)) for entity in self.sources
        }
        return active_colors(self.config, source_states), source_states

    def _effective_active(self):
        return self.test_colors if self.test_until is not None else self._actual_active()[0]

    async def _wait(self, delay=None):
        if self.test_until is not None:
            remaining = max(0, self.test_until - asyncio.get_running_loop().time())
            delay = remaining if delay is None else min(delay, remaining)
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

    def _needs_off(self, color, state):
        """Re-arm a fixed-color LED by explicitly turning it off before a new color."""
        if color is None or self.in_dark_pause or not self.config.get(RESET_BETWEEN_COLORS, True):
            return False
        if self.sent is _NOT_SENT:
            return state.state == "on"
        old_color = self.sent[0]
        return old_color is not None and old_color != color

    def _has_timer(self):
        return (
            self.config.get(NATIVE_TIMER, True)
            and not self.timer_failed
            and self.hass.services.has_service(HMIP_DOMAIN, TIMER_SERVICE)
        )

    async def _set_timer(self, seconds):
        # Homematic(IP) Local stages the timer for the next light.turn_on.
        await self.hass.services.async_call(
            HMIP_DOMAIN, TIMER_SERVICE,
            {"entity_id": self.target, "on_time": seconds}, blocking=True,
        )
        self.timer_armed = seconds > 0

    async def run(self):
        loop = asyncio.get_running_loop()
        while True:
            self.wake.clear()
            now = loop.time()
            if self.test_until is not None and now >= self.test_until:
                self._finish_test()
            testing = self.test_until is not None
            generation = self.test_generation
            state = self.hass.states.get(self.target)
            self._reported(state)
            actual_active, source_states = self._actual_active()
            active = self.test_colors if testing else actual_active
            rotation = self.test_rotation if testing else self.rotation
            self._publish(
                active_colors=list(actual_active),
                active_count=len(actual_active),
                source_states=source_states,
                display_colors=list(active),
                test_active=testing,
            )
            if not self.target_validator() or not self._ready(state):
                self.sent = _NOT_SENT
                self.in_dark_pause = False
                self.target_ready = False
                self._publish(status="target_unavailable")
                await self._wait()
                continue
            if not self.target_ready:
                self.sent = _NOT_SENT
                self.in_dark_pause = False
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
                self._publish(status="duty_cycle_paused")
                await self._wait()
                continue
            # A test-only entry must not switch its LED just because it was
            # installed. Only a deliberate test press can change it.
            if not self.sources and not testing and not self.test_cleanup_pending:
                self._publish(status="test_ready", requested_color=None)
                await self._wait()
                continue
            if now < self.retry_at:
                self._publish(status="retry_wait")
                await self._wait(self.retry_at - now)
                continue

            # A short manual test may run without a duty sensor. For continuous
            # fast rotation a configured, valid duty sensor is mandatory.
            fast_requested = self.requested_interval < SLOW_INTERVAL
            fast_allowed = testing or (fast_requested and bool(self.duty_sensors))
            fast = fast_allowed and len(active) > 1
            if not testing and fast_requested:
                rotation.interval = self.requested_interval if fast_allowed else max(SLOW_INTERVAL, self.requested_interval)
            timed = fast and len(active) > 1 and self._has_timer()
            gap = min(FAST_GAP, GLOBAL_GAP) if fast_allowed else GLOBAL_GAP
            mode = (
                ("timer_fast" if timed else "compatibility_fast" if self.config.get(RESET_BETWEEN_COLORS, True) else "direct_fast")
                if fast else "slow_missing_duty_sensor" if fast_requested and len(active) > 1 and not self.duty_sensors else "normal"
            )
            self._publish(speed_mode=mode, seconds_per_color=rotation.interval)
            color = rotation.choose(active, now)
            blink = len(active) == 1 and self.config.get(BLINK_SINGLE, False)
            effect = effect_for(state.attributes.get("effect_list"), bool(blink)) if color else None
            signature = (color, effect, timed)
            self._publish(requested_color=color, status="running")
            if signature != self.sent:
                # The physical LED is already off; no need to send an off command at startup.
                if color is None and state.state == "off" and self.sent is _NOT_SENT:
                    self.sent = signature
                    self._publish(last_sent_color=None, last_sent_effect=None)
                else:
                    try:
                        self._publish(status="waiting_for_command")
                        async with self.gate.lock:
                            await self.gate.wait(gap)
                            fresh = self.hass.states.get(self.target)
                            # Re-evaluate the *matched colors*, not any state event.
                            # Frequent sensor updates that don't change the active set
                            # must not starve a queued color command.
                            if (generation != self.test_generation
                                or (testing and loop.time() >= self.test_until)
                                or active != self._effective_active()
                                or self._duty_blocked()
                                or not self.target_validator() or not self._ready(fresh)):
                                continue
                            fresh_effect = effect_for(fresh.attributes.get("effect_list"), bool(blink)) if color else None
                            if fresh_effect != effect:
                                continue
                            reset = self._needs_off(color, fresh)
                            # Once the preceding timed pulse has expired, no
                            # separate OFF transmission is needed. The first
                            # pulse may still require an explicit OFF if the
                            # LED was previously held on.
                            if timed and self.sent is not _NOT_SENT and self.sent[2] and loop.time() >= self.pulse_until:
                                reset = False
                            # If a new color arrives mid-pulse, the shared
                            # gate still waits at least FAST_GAP before sending.
                            command_color = None if reset else color
                            command_effect = None if reset else effect
                            data = {"entity_id": self.target}
                            service = "turn_off"
                            if command_color:
                                service = "turn_on"
                                data["hs_color"] = list(HS_COLORS[command_color])
                                data["brightness_pct"] = int(self.config.get(BRIGHTNESS, DEFAULT_BRIGHTNESS))
                                if command_effect is not None:
                                    data["effect"] = command_effect
                            _LOGGER.debug("LED %s: active=%s action=%s requested=%s effect=%s test=%s",
                                          self.target, active, service, command_color, command_effect, testing)
                            command_timed = timed and command_color is not None
                            if command_timed:
                                try:
                                    # Leave a short dark interval to re-arm the
                                    # fixed-color LED in its own firmware.
                                    pulse = max(0.01, rotation.interval * 0.75)
                                    await self._set_timer(pulse)
                                except Exception as err:
                                    self.timer_failed = True
                                    self._publish(last_error=f"timer: {type(err).__name__}")
                                    _LOGGER.warning("Native LED timer unavailable for %s; using compatibility mode", self.target)
                                    continue
                            elif self.timer_armed:
                                # Never leak a staged timer into a steady color.
                                await self._set_timer(0)
                            try:
                                await self.hass.services.async_call("light", service, data, blocking=True)
                            finally:
                                self.gate.mark(gap)
                        self.sent = (command_color, command_effect, command_timed)
                        self.pulse_until = loop.time() + pulse if command_timed else 0.0
                        if testing:
                            self.test_changed_led = True
                        self.in_dark_pause = reset
                        self._publish(
                            last_sent_color=command_color, last_sent_effect=command_effect,
                            last_sent_action=service, last_error=None,
                            status="dark_pause" if reset else "running",
                        )
                        # The next color is not displayed until turn_on is actually
                        # sent. Keep the current rotation index through the off phase.
                        if reset or generation != self.test_generation:
                            continue
                    except Exception as err:
                        _LOGGER.exception("LED command failed for %s; retrying in %.0f s", self.target, RETRY_DELAY)
                        self.sent = _NOT_SENT
                        self.in_dark_pause = False
                        self.retry_at = loop.time() + RETRY_DELAY
                        self._publish(status="retry_wait", last_error=type(err).__name__)
                        continue

            self.retry_at = 0.0
            rotation.commit(active, color, loop.time())
            if not testing and self.test_cleanup_pending and color is None:
                self.test_cleanup_pending = False
                self._publish(status="test_ready")
            deadline = rotation.deadline
            await self._wait(None if deadline is None else max(0, deadline - loop.time()))
