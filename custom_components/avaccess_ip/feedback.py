"""Pure helpers for observing and deriving attached-display state."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

_UNKNOWN_STATES = {None, "", "unknown", "unavailable"}
_MEDIA_PLAYER_ON_STATES = {"on", "playing", "paused", "idle", "buffering"}
_MEDIA_PLAYER_OFF_STATES = {"off", "standby"}


class DisplayState(StrEnum):
    """Observed attached-display state."""

    OFF = "off"
    ON = "on"
    ART = "art"
    WATCHING = "watching"
    UNKNOWN = "unknown"


def entity_state_to_bool(domain: str, raw_state: str | None) -> bool | None:
    """Map supported Home Assistant entity states without conflating unknown/off."""
    state = raw_state.lower() if isinstance(raw_state, str) else raw_state
    if state in _UNKNOWN_STATES:
        return None
    if domain == "media_player":
        if state in _MEDIA_PLAYER_ON_STATES:
            return True
        if state in _MEDIA_PLAYER_OFF_STATES:
            return False
        return None
    if domain in {"binary_sensor", "switch"}:
        if state == "on":
            return True
        if state == "off":
            return False
    return None


def derive_display_state(power: bool | None, art: bool | None) -> DisplayState:
    """Combine independent feedback conservatively."""
    if art is True:
        return DisplayState.UNKNOWN if power is False else DisplayState.ART
    if power is False:
        return DisplayState.OFF
    if power is True:
        return DisplayState.WATCHING if art is False else DisplayState.ON
    return DisplayState.UNKNOWN


@dataclass(frozen=True, slots=True)
class FeedbackSnapshot:
    """Normalized feedback plus non-secret source provenance."""

    power_entity_id: str | None
    power_raw_state: str | None
    power: bool | None
    art_entity_id: str | None
    art_raw_state: str | None
    art: bool | None
    display_state: DisplayState

    @classmethod
    def from_states(
        cls,
        *,
        power_entity_id: str | None,
        power_raw_state: str | None,
        art_entity_id: str | None,
        art_raw_state: str | None,
        power_assumed_state: bool = False,
        art_assumed_state: bool = False,
    ) -> FeedbackSnapshot:
        power_domain = (power_entity_id or "").partition(".")[0]
        art_domain = (art_entity_id or "").partition(".")[0]
        power = (
            None
            if power_assumed_state
            else entity_state_to_bool(power_domain, power_raw_state)
            if power_entity_id
            else None
        )
        art = (
            None
            if art_assumed_state
            else entity_state_to_bool(art_domain, art_raw_state)
            if art_entity_id
            else None
        )
        return cls(
            power_entity_id=power_entity_id,
            power_raw_state=power_raw_state,
            power=power,
            art_entity_id=art_entity_id,
            art_raw_state=art_raw_state,
            art=art,
            display_state=derive_display_state(power, art),
        )

    @property
    def attributes(self) -> dict[str, str | None]:
        """Return entity IDs and raw sampled states for provenance."""
        return {
            "power_feedback_entity_id": self.power_entity_id,
            "power_feedback_state": self.power_raw_state,
            "art_feedback_entity_id": self.art_entity_id,
            "art_feedback_state": self.art_raw_state,
        }


def validate_feedback_mapping(
    power_entity_id: str | None,
    art_entity_id: str | None,
    *,
    own_entity_ids: set[str],
    integration_entities: set[str] | None = None,
) -> dict[str, str]:
    """Validate external feedback dependencies and reject loops/self-reference."""
    power = power_entity_id or None
    art = art_entity_id or None
    rejected = own_entity_ids | (integration_entities or set())
    errors: dict[str, str] = {}
    if power and power.partition(".")[0] not in {"media_player", "binary_sensor", "switch"}:
        errors["power_feedback_entity"] = "invalid_feedback_domain"
    if art and art.partition(".")[0] not in {"binary_sensor", "switch"}:
        errors["art_feedback_entity"] = "invalid_feedback_domain"
    if power and power in rejected:
        errors["power_feedback_entity"] = "own_integration_entity"
    if art and art in rejected:
        errors["art_feedback_entity"] = "own_integration_entity"
    if power and art and power == art:
        errors["art_feedback_entity"] = "same_feedback_source"
    return errors
