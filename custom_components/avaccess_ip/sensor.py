"""Sensor platform for observed attached-display state."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import AVAccessCoordinator
from .entity import AVAccessEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: AVAccessCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        AVAccessDisplayState(coordinator, device)
        for device in coordinator.decoders
        if device.power_feedback_entity or device.art_feedback_entity
    )


class AVAccessDisplayState(AVAccessEntity, SensorEntity):
    """Derived display state from independent external feedback sources."""

    _attr_translation_key = "display_state"
    _attr_icon = "mdi:television-ambient-light"

    def __init__(self, coordinator: AVAccessCoordinator, device) -> None:
        super().__init__(coordinator, device)
        self._attr_unique_id = f"{device.unique_id}_display_state"
        self._attr_name = "Display state"

    @property
    def native_value(self) -> str:
        return self.coordinator.feedback_snapshot(self._device).display_state.value

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        return self.coordinator.feedback_snapshot(self._device).attributes