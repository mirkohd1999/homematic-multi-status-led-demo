"""Pure logic; intentionally independent of Home Assistant for testing."""

from dataclasses import dataclass
from typing import Mapping

from .const import COLORS, UNAVAILABLE_STATES


def active_colors(config: Mapping, states: Mapping[str, str | None]) -> tuple[str, ...]:
    """Each color is active if any assigned entity is in one of its exact states."""
    return tuple(
        color for color in COLORS
        if any(
            states.get(entity) is not None
            and states[entity] not in UNAVAILABLE_STATES
            and states[entity] in wanted_states(config.get(f"{color}_state", "on"))
            for entity in config.get(f"{color}_entities", [])
        )
    )


def wanted_states(value: str) -> frozenset[str]:
    """Interpret vertical bars as OR, e.g. 'opening|open'."""
    return frozenset(part.strip() for part in value.split("|") if part.strip())


def duty_is_blocked(values: list[str | None], limit: float) -> bool:
    """Fail closed if a selected percent sensor is missing or invalid."""
    for value in values:
        try:
            number = float(value)
        except (ValueError, TypeError):
            return True
        if not 0 <= number <= 100 or number >= limit:
            return True
    return False


def effect_for(effects: list[str] | tuple[str, ...] | None, blink: bool) -> str | None:
    """Use only advertised device effects, never guess an unsupported effect."""
    available = {str(effect).upper(): effect for effect in (effects or [])}
    if blink:
        for name in ("BLINKING_SLOW", "BLINKING_MIDDLE", "BLINKING_FAST"):
            if name in available:
                return available[name]
    return available.get("ON")


@dataclass
class Rotation:
    """Round robin, retaining current active color when assignments change."""

    interval: float
    previous: tuple[str, ...] = ()
    color: str | None = None
    deadline: float | None = None

    def choose(self, active: tuple[str, ...], now: float) -> str | None:
        if not active:
            return None
        if self.color not in active:
            return active[0]
        # Show a newly activated color immediately, then cycle all active colors.
        # This makes a second signal visible without waiting out the old color.
        if len(active) > 1 and active != self.previous:
            newly_active = tuple(item for item in active if item not in self.previous)
            if newly_active:
                return newly_active[0]
        if len(active) > 1 and active == self.previous and self.deadline is not None and now >= self.deadline:
            return active[(active.index(self.color) + 1) % len(active)]
        return self.color

    def commit(self, active: tuple[str, ...], color: str | None, now: float) -> None:
        if len(active) < 2:
            self.deadline = None
        elif active != self.previous or color != self.color or self.deadline is None:
            self.deadline = now + self.interval
        self.previous = active
        self.color = color
