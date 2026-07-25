"""Button platform for AV Access IP recovery actions."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DISPLAY_PROFILE_SAMSUNG_FRAME, DOMAIN
from .coordinator import AVAccessCoordinator
from .entity import AVAccessEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create recovery buttons for supported display profiles."""
    coordinator: AVAccessCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        AVAccessReinitializeRS232(coordinator, device)
        for device in coordinator.decoders
        if device.display_profile == DISPLAY_PROFILE_SAMSUNG_FRAME
    )


class AVAccessReinitializeRS232(AVAccessEntity, ButtonEntity):
    """Reinitialize a Samsung Frame decoder's RS232 interface."""

    _attr_translation_key = "reinitialize_rs232"
    _attr_icon = "mdi:serial-port"

    def __init__(self, coordinator: AVAccessCoordinator, device) -> None:
        super().__init__(coordinator, device)
        self._attr_unique_id = f"{device.unique_id}_reinitialize_rs232"
        self._attr_name = "Reinitialize RS232"

    async def async_press(self) -> None:
        await self._device.async_reinitialize_rs232()
