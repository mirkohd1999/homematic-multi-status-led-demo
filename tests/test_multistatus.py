"""Tests for the pure logic and controller against a minimal fake HA adapter.

Run: python -m unittest discover -s tests -v
No Home Assistant installation required. These are not HA integration tests.
"""

import asyncio
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

# Import the modules without executing the HA integration's __init__.
package = types.ModuleType("hmip_multistatus_led")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "hmip_multistatus_led")]
sys.modules["hmip_multistatus_led"] = package

ha = types.ModuleType("homeassistant")
core = types.ModuleType("homeassistant.core")
core.callback = lambda f: f
helpers = types.ModuleType("homeassistant.helpers")
event = types.ModuleType("homeassistant.helpers.event")
event.async_track_state_change_event = lambda hass, entities, callback: hass.track(entities, callback)
sys.modules.update({
    "homeassistant": ha,
    "homeassistant.core": core,
    "homeassistant.helpers": helpers,
    "homeassistant.helpers.event": event,
})

from hmip_multistatus_led.const import COLORS, HS_COLORS
from hmip_multistatus_led.logic import Rotation, active_colors, duty_is_blocked, effect_for, wanted_states
from hmip_multistatus_led.controller import CommandGate, LEDController


class LogicTest(unittest.TestCase):
    def test_all_seven_colors(self):
        config = {f"{c}_entities": [f"binary_sensor.{c}"] for c in COLORS}
        states = {f"binary_sensor.{c}": "on" for c in COLORS}
        self.assertEqual(active_colors(config, states), tuple(COLORS))

    def test_none_or_missing(self):
        self.assertEqual(active_colors({"red_entities": ["binary_sensor.window"]}, {}), ())
        self.assertEqual(active_colors({"red_entities": ["binary_sensor.window"]}, {"binary_sensor.window": "unavailable"}), ())

    def test_unknown_not_matched(self):
        self.assertEqual(active_colors({"red_entities": ["sensor.a"], "red_state": "unknown"}, {"sensor.a": "unknown"}), ())

    def test_multiple_entities_and_states(self):
        config = {"red_entities": ["cover.a", "cover.b"], "red_state": "open|opening", "blue_entities": ["light.a"]}
        states = {"cover.a": "closed", "cover.b": "opening", "light.a": "on"}
        self.assertEqual(active_colors(config, states), ("red", "blue"))

    def test_state_parsing(self):
        self.assertEqual(wanted_states("on | off || "), {"on", "off"})

    def test_rotation_and_wraparound(self):
        r = Rotation(30)
        active = tuple(COLORS)
        for i in range(14):
            color = r.choose(active, i * 30)
            self.assertEqual(color, active[i % len(active)])
            r.commit(active, color, i * 30)

    def test_single_does_not_schedule(self):
        r = Rotation(30)
        self.assertEqual(r.choose(("red",), 0), "red")
        r.commit(("red",), "red", 0)
        self.assertIsNone(r.deadline)
        self.assertEqual(r.choose(("red",), 1000), "red")

    def test_new_active_color_shown_immediately(self):
        r = Rotation(30)
        r.commit(("green",), "green", 0)
        self.assertEqual(r.choose(("red", "green"), 1), "red")
        r.commit(("red", "green"), "red", 1)
        self.assertEqual(r.deadline, 31)
        self.assertEqual(r.choose(("red", "green"), 30), "red")
        self.assertEqual(r.choose(("red", "green"), 31), "green")
        self.assertEqual(r.choose(("blue",), 31), "blue")
        self.assertIsNone(r.choose((), 32))

    def test_native_blink_and_steady(self):
        effects = ["ON", "BLINKING_SLOW", "BLINKING_FAST"]
        self.assertEqual(effect_for(effects, True), "BLINKING_SLOW")
        self.assertEqual(effect_for(effects, False), "ON")
        self.assertEqual(effect_for(["on"], True), "on")
        self.assertIsNone(effect_for([], True))
        self.assertIsNone(effect_for(None, False))

    def test_duty_limit_and_invalid(self):
        self.assertFalse(duty_is_blocked([], 70))
        self.assertFalse(duty_is_blocked(["69.9"], 70))
        for value in ["70", "100", "unavailable", "unknown", "nan", "-1", "101", None]:
            self.assertTrue(duty_is_blocked([value], 70), value)
        self.assertTrue(duty_is_blocked(["10", "90"], 70))


class FakeState:
    def __init__(self, value, attrs=None):
        self.state = value
        self.attributes = attrs or {}


class FakeHA:
    def __init__(self):
        self.states = {}
        self.services = self
        self.calls = []
        self.listeners = []
        self.fail_once = False
        self.require_off_to_change = False
        self.physical_colors = {}
        self.color_history = []
        self.native_timer = False
        self.fail_timer_once = False
        self.staged_timers = {}
        self.timer_handles = {}

    def has_service(self, domain, service):
        return self.native_timer and domain == "homematicip_local" and service == "light_set_on_time"

    def expire(self, target):
        self.physical_colors[target] = None
        self.color_history.append((target, None))
        self.set(target, "off", {**self.states[target].attributes, "hs_color": None})

    def track(self, entities, callback):
        pair = (entities, callback)
        self.listeners.append(pair)
        return lambda: self.listeners.remove(pair)

    def set(self, entity, value, attrs=None):
        old = self.states.get(entity)
        new = FakeState(value, attrs)
        self.states[entity] = new
        event = types.SimpleNamespace(data={"entity_id": entity, "old_state": old, "new_state": new})
        for entities, callback in list(self.listeners):
            if entity in entities:
                callback(event)

    async def async_call(self, domain, service, data, blocking):
        self.calls.append((domain, service, data.copy(), asyncio.get_running_loop().time()))
        if self.fail_once:
            self.fail_once = False
            raise RuntimeError("Simulated CCU failure")
        target = data["entity_id"]
        if domain == "homematicip_local":
            if self.fail_timer_once:
                self.fail_timer_once = False
                raise RuntimeError("Timer not supported by this device")
            self.staged_timers[target] = data["on_time"]
            return
        if self.require_off_to_change:
            if target in self.timer_handles:
                self.timer_handles.pop(target).cancel()
            previous = self.physical_colors.get(target)
            new_color = tuple(data["hs_color"]) if service == "turn_on" else None
            if previous is not None and new_color is not None and previous != new_color:
                return  # Simulate a device that ignores color changes while on.
            self.physical_colors[target] = new_color
            self.color_history.append((target, new_color))
            attrs = dict(self.states[target].attributes)
            attrs["hs_color"] = new_color
            self.set(target, "on" if new_color is not None else "off", attrs)
            if new_color is not None:
                seconds = self.staged_timers.pop(target, 0)
                if seconds > 0:
                    self.timer_handles[target] = asyncio.get_running_loop().call_later(seconds, self.expire, target)


class ControllerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hass = FakeHA()
        self.attrs = {"supported_color_modes": ["hs"], "effect_list": ["ON", "BLINKING_SLOW"]}
        self.hass.set("light.led", "off", self.attrs)
        self.hass.set("binary_sensor.red", "off")
        self.hass.set("binary_sensor.blue", "off")
        self.config = {
            "target_led": "light.led",
            "red_entities": ["binary_sensor.red"], "blue_entities": ["binary_sensor.blue"],
            "interval": 30, "brightness": 42, "reset_between_colors": False,
        }
        self.gate = CommandGate()
        self.patch = patch("hmip_multistatus_led.controller.GLOBAL_GAP", 0.015)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.tasks = []

    async def asyncTearDown(self):
        for controller, task in self.tasks:
            controller.stop_tracking()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    def start(self, config=None):
        c = LEDController(self.hass, config or self.config, self.gate)
        c.rotation.interval = 0.04
        c.start_tracking()
        task = asyncio.create_task(c.run())
        self.tasks.append((c, task))
        return c

    async def wait_calls(self, count):
        async with asyncio.timeout(2):
            while len(self.hass.calls) < count:
                await asyncio.sleep(.005)

    async def test_no_status_no_radio(self):
        self.start()
        await asyncio.sleep(.06)
        self.assertEqual(self.hass.calls, [])

    async def test_single_steady_then_two_direct_colors_then_off(self):
        self.start()
        self.hass.set("binary_sensor.red", "on")
        await self.wait_calls(1)
        self.assertEqual(self.hass.calls[0][2]["hs_color"], [0.0, 100.0])
        self.assertEqual(self.hass.calls[0][2]["effect"], "ON")
        await asyncio.sleep(.08)
        self.assertEqual(len(self.hass.calls), 1)
        self.hass.set("binary_sensor.blue", "on")
        await self.wait_calls(3)
        self.assertEqual(self.hass.calls[1][2]["effect"], "ON")
        self.assertEqual(self.hass.calls[1][2]["hs_color"], [240.0, 100.0])
        self.assertEqual(self.hass.calls[2][2]["effect"], "ON")
        self.assertEqual(self.hass.calls[2][2]["hs_color"], [0.0, 100.0])
        # Fake the HA target's on-state feedback, then turn both sources off.
        self.hass.set("light.led", "on", self.attrs)
        self.hass.set("binary_sensor.red", "off")
        self.hass.set("binary_sensor.blue", "off")
        await self.wait_calls(4)
        self.assertEqual(self.hass.calls[3][1], "turn_off")
        await asyncio.sleep(.08)
        self.assertEqual(len(self.hass.calls), 4)

    async def test_off_sent_even_if_target_feedback_is_late(self):
        self.start()
        self.hass.set("binary_sensor.red", "on")
        await self.wait_calls(1)
        # Light still reports off because feedback is delayed.
        self.hass.set("binary_sensor.red", "off")
        await self.wait_calls(2)
        self.assertEqual(self.hass.calls[1][1], "turn_off")

    async def test_duty_pause_and_release(self):
        self.hass.set("sensor.duty", "90")
        self.start({**self.config, "duty_sensors": ["sensor.duty"], "duty_limit": 70})
        self.hass.set("binary_sensor.red", "on")
        await asyncio.sleep(.07)
        self.assertFalse(self.hass.calls)
        self.hass.set("sensor.duty", "63")
        await self.wait_calls(1)
        self.assertEqual(self.hass.calls[0][2]["hs_color"], [0.0, 100.0])

    async def test_target_recovery(self):
        self.hass.set("light.led", "unavailable", self.attrs)
        self.start()
        self.hass.set("binary_sensor.red", "on")
        await asyncio.sleep(.06)
        self.assertEqual(self.hass.calls, [])
        self.hass.set("light.led", "off", self.attrs)
        await self.wait_calls(1)
        self.assertEqual(self.hass.calls[0][1], "turn_on")

    async def test_command_gate_shared(self):
        self.hass.set("light.led2", "off", self.attrs)
        self.start()
        self.start({**self.config, "target_led": "light.led2"})
        self.hass.set("binary_sensor.red", "on")
        await self.wait_calls(2)
        self.assertGreaterEqual(self.hass.calls[1][3] - self.hass.calls[0][3], .014)

    async def test_skip_stale_command_while_rate_limited(self):
        self.gate.next_at = asyncio.get_running_loop().time() + .07
        self.start()
        self.hass.set("binary_sensor.red", "on")
        await asyncio.sleep(.015)
        self.hass.set("binary_sensor.red", "off")
        await asyncio.sleep(.1)
        self.assertEqual(self.hass.calls, [])

    async def test_retry_after_error(self):
        self.hass.fail_once = True
        with patch("hmip_multistatus_led.controller.RETRY_DELAY", .04):
            self.start()
            self.hass.set("binary_sensor.red", "on")
            await self.wait_calls(2)
        self.assertGreaterEqual(self.hass.calls[1][3] - self.hass.calls[0][3], .035)

    async def test_red_green_sequence_with_legacy_blink_setting_and_diagnostics(self):
        self.hass.set("binary_sensor.green", "on")
        self.hass.set("binary_sensor.red", "on")
        c = self.start({
            **self.config,
            "green_entities": ["binary_sensor.green"],
            "blink_multiple": True,  # legacy setting must not select native blink
        })
        await self.wait_calls(5)
        colors = [call[2]["hs_color"] for call in self.hass.calls[:5]]
        self.assertEqual(colors, [[0.0, 100.0], [120.0, 100.0], [0.0, 100.0],
                                  [120.0, 100.0], [0.0, 100.0]])
        self.assertTrue(all(call[2]["effect"] == "ON" for call in self.hass.calls))
        self.assertEqual(c.diagnostic["active_count"], 2)
        self.assertEqual(c.diagnostic["active_colors"], ["red", "green"])
        self.assertEqual(c.diagnostic["last_sent_color"], "red")

    async def test_six_independent_leds_each_cycle_seven_colors(self):
        led_names = [f"light.led_{i}" for i in range(6)]
        expected = [list(HS_COLORS[color]) for color in COLORS]
        for led in led_names:
            self.hass.set(led, "off", self.attrs)
            config = {**self.config, "target_led": led}
            for color in COLORS:
                source = f"input_boolean.{led.split('.')[1]}_{color}"
                config[f"{color}_entities"] = [source]
                self.hass.set(source, "on")
            self.start(config)
        await self.wait_calls(42)
        for led in led_names:
            calls = [call[2]["hs_color"] for call in self.hass.calls if call[2]["entity_id"] == led]
            self.assertEqual(calls[:7], expected)

    async def test_diagnostic_reports_duty_pause_and_active_colors(self):
        self.hass.set("sensor.duty", "80")
        self.hass.set("binary_sensor.red", "on")
        c = self.start({**self.config, "duty_sensors": ["sensor.duty"]})
        await asyncio.sleep(.035)
        self.assertEqual(c.diagnostic["active_count"], 1)
        self.assertEqual(c.diagnostic["status"], "duty_cycle_paused")
        self.assertEqual(self.hass.calls, [])

    async def test_compatibility_rotation_on_device_that_requires_off(self):
        self.hass.require_off_to_change = True
        self.hass.set("binary_sensor.green", "on")
        self.hass.set("binary_sensor.red", "on")
        c = self.start({
            **self.config, "green_entities": ["binary_sensor.green"],
            "reset_between_colors": True,
        })
        await self.wait_calls(5)
        self.assertEqual(
            [x[1] for x in self.hass.color_history[:5]],
            [(0.0, 100.0), None, (120.0, 100.0), None, (0.0, 100.0)],
        )
        self.assertEqual(c.diagnostic["active_count"], 2)

    async def test_existing_entries_default_to_compatibility_rotation(self):
        config = {**self.config}
        config.pop("reset_between_colors")
        self.hass.set("binary_sensor.red", "on")
        self.hass.set("binary_sensor.blue", "on")
        self.start(config)
        await self.wait_calls(3)
        self.assertEqual([x[1] for x in self.hass.calls[:3]], ["turn_on", "turn_off", "turn_on"])
        self.assertEqual(self.hass.calls[2][2]["hs_color"], [240.0, 100.0])

    async def test_unrelated_sensor_updates_do_not_starve_queued_color(self):
        self.gate.next_at = asyncio.get_running_loop().time() + .06
        self.start({**self.config, "red_entities": ["binary_sensor.red", "sensor.noisy"]})
        self.hass.set("binary_sensor.red", "on")
        async def noise():
            for i in range(75):
                self.hass.set("sensor.noisy", str(i))
                await asyncio.sleep(.005)
        task = asyncio.create_task(noise())
        try:
            await self.wait_calls(1)
            self.assertFalse(task.done(), "command must be sent during continued irrelevant updates")
            self.assertEqual(self.hass.calls[0][2]["hs_color"], [0.0, 100.0])
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def test_new_status_deactivation_during_dark_pause(self):
        self.start({**self.config, "reset_between_colors": True})
        self.hass.set("binary_sensor.red", "on")
        await self.wait_calls(1)
        self.hass.set("binary_sensor.blue", "on")
        await self.wait_calls(2)
        self.assertEqual(self.hass.calls[1][1], "turn_off")
        self.hass.set("binary_sensor.blue", "off")
        await self.wait_calls(3)
        self.assertEqual(self.hass.calls[2][2]["hs_color"], [0.0, 100.0])
        await asyncio.sleep(.06)
        self.assertEqual(len(self.hass.calls), 3)

    async def test_test_button_ignores_assignments_and_resumes(self):
        self.hass.require_off_to_change = True
        with patch("hmip_multistatus_led.controller.TEST_TIMEOUT", .25), patch("hmip_multistatus_led.controller.TEST_INTERVAL", .04):
            c = self.start({**self.config, "reset_between_colors": True})
            c.async_start_test()
            await self.wait_calls(3)
            self.assertTrue(c.diagnostic["test_active"])
            self.assertEqual(c.diagnostic["active_count"], 0)
            self.assertEqual(c.diagnostic["display_colors"], ["red", "green"])
            self.assertEqual([x[1] for x in self.hass.color_history[:3]], [(0.0, 100.0), None, (120.0, 100.0)])
            await asyncio.sleep(.29)
            self.assertFalse(c.diagnostic["test_active"])
            self.assertIsNone(self.hass.physical_colors["light.led"])

    async def test_test_mode_respects_duty_limit_and_times_out(self):
        self.hass.set("sensor.duty", "85")
        with patch("hmip_multistatus_led.controller.TEST_TIMEOUT", .08):
            c = self.start({**self.config, "duty_sensors": ["sensor.duty"]})
            c.async_start_test()
            await asyncio.sleep(.14)
            self.assertFalse(c.diagnostic["test_active"])
            self.assertEqual(self.hass.calls, [])

    async def test_six_compatibility_mode_leds_rotate_all_seven_colors(self):
        self.hass.require_off_to_change = True
        led_names = [f"light.compat_{i}" for i in range(6)]
        expected = [tuple(HS_COLORS[color]) for color in COLORS]
        for led in led_names:
            self.hass.set(led, "off", self.attrs)
            config = {**self.config, "target_led": led, "reset_between_colors": True}
            for color in COLORS:
                source = f"input_boolean.{led.split('.')[1]}_{color}"
                config[f"{color}_entities"] = [source]
                self.hass.set(source, "on")
            self.start(config)
        # Each of six LEDs sends 7 on calls and 6 off calls, sharing the gate.
        async with asyncio.timeout(4):
            while any(sum(1 for target, color in self.hass.color_history if target == led and color is not None) < 7 for led in led_names):
                await asyncio.sleep(.01)
        for led in led_names:
            colors = [color for target, color in self.hass.color_history if target == led and color is not None]
            self.assertEqual(colors[:7], expected)

    async def test_test_only_entry_does_not_change_led_until_pressed(self):
        self.hass.require_off_to_change = True
        self.hass.physical_colors["light.led"] = (240.0, 100.0)
        self.hass.set("light.led", "on", {**self.attrs, "hs_color": (240.0, 100.0)})
        c = self.start({"target_led": "light.led"})
        await asyncio.sleep(.07)
        self.assertEqual(self.hass.calls, [])
        self.assertEqual(c.diagnostic["status"], "test_ready")
        with patch("hmip_multistatus_led.controller.TEST_TIMEOUT", .22), patch("hmip_multistatus_led.controller.TEST_INTERVAL", .04):
            c.async_start_test()
            await self.wait_calls(4)
            self.assertEqual([x[1] for x in self.hass.color_history[:4]], [None, (0.0, 100.0), None, (120.0, 100.0)])
            await asyncio.sleep(.26)
            self.assertFalse(c.diagnostic["test_active"])
            self.assertEqual(c.diagnostic["status"], "test_ready")
            self.assertIsNone(self.hass.physical_colors["light.led"])

    async def test_all_seven_color_button_without_any_sources(self):
        self.hass.require_off_to_change = True
        c = self.start({"target_led": "light.led"})
        with patch("hmip_multistatus_led.controller.FULL_TEST_TIMEOUT", .65), patch("hmip_multistatus_led.controller.TEST_INTERVAL", .035):
            c.async_start_test(tuple(COLORS))
            await self.wait_calls(13)
            on_colors = [color for _, color in self.hass.color_history if color is not None]
            self.assertEqual(on_colors[:7], [tuple(HS_COLORS[color]) for color in COLORS])
            self.assertEqual(c.diagnostic["active_count"], 0)
            self.assertEqual(c.diagnostic["display_colors"], list(COLORS))

    async def test_fast_timer_rotates_with_no_explicit_off_and_resumes_steady(self):
        self.hass.require_off_to_change = True
        self.hass.native_timer = True
        self.hass.set("binary_sensor.red", "on")
        with patch("hmip_multistatus_led.controller.TEST_TIMEOUT", .26), patch("hmip_multistatus_led.controller.TEST_INTERVAL", .04):
            c = self.start({**self.config, "reset_between_colors": True})
            c.async_start_test()
            await self.wait_calls(8)
            self.assertEqual(c.diagnostic["speed_mode"], "timer_fast")
            colors = [color for _, color in self.hass.color_history if color is not None]
            self.assertEqual(colors[:4], [(0., 100.), (120., 100.), (0., 100.), (120., 100.)])
            self.assertFalse(any(domain == "light" and action == "turn_off" for domain, action, _, _ in self.hass.calls))
            await asyncio.sleep(.31)
            self.assertFalse(c.diagnostic["test_active"])
            self.assertEqual(self.hass.physical_colors["light.led"], (0., 100.))
            self.assertEqual(c.diagnostic["speed_mode"], "normal")

    async def test_one_second_timer_pacing_with_real_intervals(self):
        self.hass.require_off_to_change = True
        self.hass.native_timer = True
        with patch("hmip_multistatus_led.controller.GLOBAL_GAP", 5.0):
            c = self.start({"target_led": "light.led"})
            c.async_start_test()
            await self.wait_calls(4)
            on_calls = [call for call in self.hass.calls if call[:2] == ("light", "turn_on")]
            self.assertEqual(len(on_calls), 2)
            elapsed = on_calls[1][3] - on_calls[0][3]
            self.assertGreaterEqual(elapsed, 1.0)
            self.assertLess(elapsed, 1.6)
            self.assertEqual([color for _, color in self.hass.color_history if color is not None],
                             [(0., 100.), (120., 100.)])

    async def test_timer_service_failure_uses_explicit_off_on(self):
        self.hass.native_timer = True
        self.hass.fail_timer_once = True
        self.hass.require_off_to_change = True
        with patch("hmip_multistatus_led.controller.TEST_TIMEOUT", .24), patch("hmip_multistatus_led.controller.TEST_INTERVAL", .04):
            c = self.start({"target_led": "light.led"})
            c.async_start_test()
            await self.wait_calls(4)
            self.assertEqual(c.diagnostic["speed_mode"], "compatibility_fast")
            self.assertEqual([x[1] for x in self.hass.color_history[:3]], [(0., 100.), None, (120., 100.)])
            self.assertTrue(c.timer_failed)

    async def test_fast_setting_without_sensor_is_throttled(self):
        self.hass.set("binary_sensor.red", "on")
        self.hass.set("binary_sensor.blue", "on")
        c = self.start({**self.config, "interval": 1})
        await self.wait_calls(1)
        self.assertEqual(c.diagnostic["speed_mode"], "slow_missing_duty_sensor")
        self.assertEqual(c.diagnostic["seconds_per_color"], 5)

    async def test_fast_setting_with_sensor_uses_timer(self):
        self.hass.native_timer = True
        self.hass.set("sensor.duty", "20")
        self.hass.set("binary_sensor.red", "on")
        self.hass.set("binary_sensor.blue", "on")
        c = self.start({**self.config, "interval": 1, "duty_sensors": ["sensor.duty"]})
        await self.wait_calls(2)
        self.assertEqual(c.diagnostic["speed_mode"], "timer_fast")
        self.assertEqual(c.diagnostic["seconds_per_color"], 1)
        self.assertEqual(self.hass.calls[0][2]["on_time"], .75)
        self.hass.set("sensor.duty", "75")
        await asyncio.sleep(.06)
        self.assertEqual(c.diagnostic["status"], "duty_cycle_paused")

    async def test_only_one_fast_manual_test_and_shared_cooldown(self):
        self.hass.set("light.other_led", "off", self.attrs)
        a = self.start({"target_led": "light.led"})
        b = self.start({"target_led": "light.other_led"})
        with patch("hmip_multistatus_led.controller.TEST_TIMEOUT", .08), patch("hmip_multistatus_led.controller.TEST_INTERVAL", .04):
            a.async_start_test()
            b.async_start_test()
            self.assertIsNone(b.test_until)
            self.assertEqual(b.diagnostic["test_message"], "cooldown_or_another_test")
            await asyncio.sleep(.15)
            b.async_start_test()
            self.assertIsNone(b.test_until)
            self.assertEqual(b.diagnostic["test_message"], "cooldown_or_another_test")

    async def test_no_effect_if_not_supported(self):
        self.hass.set("light.led", "off", {"supported_color_modes": ["hs"]})
        self.start()
        self.hass.set("binary_sensor.red", "on")
        await self.wait_calls(1)
        self.assertNotIn("effect", self.hass.calls[0][2])


if __name__ == "__main__":
    unittest.main()
