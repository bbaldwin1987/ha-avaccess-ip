"""DataUpdateCoordinator for AV Access IP.

Owns the set of manually-added devices (membership is defined by the config
entry, not by discovery). Each refresh:

* probes each device's IP for reachability (marks available/unavailable), and
* for each decoder, reads its current bonded source so entity state reflects
  reality even when changed by the front panel or another controller.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN, FEEDBACK_RECONCILE_DELAY
from .device import AVDevice
from .feedback import FeedbackSnapshot

_LOGGER = logging.getLogger(__name__)


class AVAccessCoordinator(DataUpdateCoordinator[dict[str, AVDevice]]):
    """Coordinate polling across all configured AV Access devices."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        devices: dict[str, AVDevice],
        poll_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=poll_interval),
        )
        self.entry = entry
        self.devices = devices
        self._feedback_cancel_callbacks = []

    def async_setup_feedback(self) -> None:
        """Subscribe to external feedback state changes."""
        entity_ids = {
            entity_id
            for device in self.decoders
            for entity_id in (
                device.power_feedback_entity,
                device.art_feedback_entity,
            )
            if entity_id
        }
        if entity_ids:
            self.entry.async_on_unload(
                async_track_state_change_event(
                    self.hass, entity_ids, self._async_feedback_state_changed
                )
            )
        self.entry.async_on_unload(self._async_cancel_feedback_callbacks)

    @callback
    def _async_feedback_state_changed(self, event) -> None:
        """Ignore unrelated attributes such as volume and playback position."""
        old = event.data["old_state"]
        new = event.data["new_state"]
        if (
            old is not None and new is not None and old.state == new.state
            and bool(old.attributes.get("assumed_state"))
            == bool(new.attributes.get("assumed_state"))
        ):
            return
        self.async_update_listeners()

    def feedback_snapshot(self, device: AVDevice) -> FeedbackSnapshot:
        """Sample Home Assistant's cached source states."""
        power = (
            self.hass.states.get(device.power_feedback_entity)
            if device.power_feedback_entity
            else None
        )
        art = (
            self.hass.states.get(device.art_feedback_entity)
            if device.art_feedback_entity
            else None
        )
        return FeedbackSnapshot.from_states(
            power_entity_id=device.power_feedback_entity,
            power_raw_state=power.state if power else None,
            power_assumed_state=(
                bool(power.attributes.get("assumed_state")) if power else False
            ),
            art_entity_id=device.art_feedback_entity,
            art_raw_state=art.state if art else None,
            art_assumed_state=(
                bool(art.attributes.get("assumed_state")) if art else False
            ),
        )

    def async_schedule_feedback_reconciliation(self, device: AVDevice) -> None:
        """Re-sample cached HA state after a command."""
        if not (device.power_feedback_entity or device.art_feedback_entity):
            return

        @callback
        def _reconcile(_now) -> None:
            self._feedback_cancel_callbacks.remove(cancel)
            self.async_update_listeners()

        cancel = async_call_later(self.hass, FEEDBACK_RECONCILE_DELAY, _reconcile)
        self._feedback_cancel_callbacks.append(cancel)

    def _async_cancel_feedback_callbacks(self) -> None:
        for cancel in self._feedback_cancel_callbacks:
            cancel()
        self._feedback_cancel_callbacks.clear()

    @property
    def encoders(self) -> list[AVDevice]:
        return [d for d in self.devices.values() if d.is_encoder]

    @property
    def decoders(self) -> list[AVDevice]:
        return [d for d in self.devices.values() if d.is_decoder]

    def source_options(self) -> dict[str, str]:
        """Map encoder MAC -> friendly name, for decoder source lists."""
        return {
            d.mac: d.device_info_name()
            for d in self.encoders
            if d.mac
        }

    def encoder_by_mac(self, mac: str) -> AVDevice | None:
        for d in self.encoders:
            if d.mac and d.mac.lower() == mac.lower():
                return d
        return None

    def encoder_by_name(self, name: str) -> AVDevice | None:
        wanted = name.strip().casefold()
        for d in self.encoders:
            names = [d.device_info_name()]
            if d.hostname:
                names.append(d.hostname)
            if d.mac:
                names.append(d.mac)
            if any(candidate.strip().casefold() == wanted for candidate in names):
                return d
        return None

    async def _async_update_data(self) -> dict[str, AVDevice]:
        """Refresh availability and decoder source state for all devices."""

        async def _refresh(device: AVDevice) -> None:
            try:
                if not device.available or device.firmware is None:
                    # (re)identify if we have never succeeded or it dropped
                    await device.async_identify()
                else:
                    await device.async_check_available()
                    if device.is_decoder and device.available:
                        await device.async_update_source()
            except Exception as err:  # noqa: BLE001 — keep other devices alive
                device.available = False
                _LOGGER.debug("Refresh failed for %s: %s", device.host, err)

        await asyncio.gather(*(_refresh(d) for d in self.devices.values()))
        return self.devices
