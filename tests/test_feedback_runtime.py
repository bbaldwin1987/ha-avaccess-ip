"""Home Assistant integration tests for feedback listeners and entities."""

from unittest.mock import AsyncMock, Mock

from avaccess_ip.config_flow import _feedback_errors
from avaccess_ip.const import DOMAIN, TYPE_DECODER
from avaccess_ip.coordinator import AVAccessCoordinator
from avaccess_ip.device import AVDevice
from avaccess_ip.sensor import AVAccessDisplayState
from avaccess_ip.switch import AVAccessDisplayPower, AVAccessSamsungFrameArtMode
from homeassistant.const import ATTR_ASSUMED_STATE
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry


def _coordinator(hass, *, power=None, art=None):
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    device = AVDevice("192.0.2.10", TYPE_DECODER, "Kitchen")
    device.mac = "001122334455"
    device.power_feedback_entity = power
    device.art_feedback_entity = art
    coordinator = AVAccessCoordinator(hass, entry, {device.host: device}, 30)
    return coordinator, device, entry


def test_registry_rejects_all_avaccess_routing_feedback_entities(hass):
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "media_player", DOMAIN, "decoder-routing", suggested_object_id="kitchen_tv"
    )
    registry.async_get_or_create(
        "switch", DOMAIN, "decoder-display", suggested_object_id="kitchen_display"
    )

    assert _feedback_errors(hass, "media_player.kitchen_tv", None) == {
        "power_feedback_entity": "own_integration_entity"
    }
    assert _feedback_errors(hass, None, "switch.kitchen_display") == {
        "art_feedback_entity": "own_integration_entity"
    }


async def test_feedback_event_listener_updates_coordinator_and_unloads(hass):
    coordinator, _device, entry = _coordinator(
        hass, power="media_player.kitchen_frame"
    )
    listener = Mock()
    remove_update = coordinator.async_add_listener(listener)

    coordinator.async_setup_feedback()
    hass.states.async_set("media_player.kitchen_frame", "off")
    await hass.async_block_till_done()
    listener.assert_called()

    listener.reset_mock()
    hass.states.async_set("media_player.kitchen_frame", "off", {"volume_level": 0.5})
    await hass.async_block_till_done()
    listener.assert_not_called()
    hass.states.async_set("media_player.kitchen_frame", "off", {ATTR_ASSUMED_STATE: True})
    await hass.async_block_till_done()
    listener.assert_called_once()

    await entry._async_process_on_unload(hass)
    listener.reset_mock()
    hass.states.async_set("media_player.kitchen_frame", "on")
    await hass.async_block_till_done()
    listener.assert_not_called()
    remove_update()


async def test_feedback_switches_use_observed_state_and_reject_assumed_sources(hass):
    coordinator, device, _entry = _coordinator(
        hass,
        power="switch.external_power",
        art="binary_sensor.external_art",
    )
    power = AVAccessDisplayPower(coordinator, device)
    art = AVAccessSamsungFrameArtMode(coordinator, device)

    hass.states.async_set("switch.external_power", "on")
    hass.states.async_set("binary_sensor.external_art", "off")
    assert power.is_on is True
    assert art.is_on is False
    assert power.assumed_state is False
    assert art.assumed_state is False

    hass.states.async_set(
        "switch.external_power", "on", {ATTR_ASSUMED_STATE: True}
    )
    assert power.is_on is None


async def test_power_only_feedback_uses_snapshot_switches_and_sensor(hass):
    coordinator, device, _entry = _coordinator(
        hass, power="switch.external_power"
    )
    power = AVAccessDisplayPower(coordinator, device)
    art = AVAccessSamsungFrameArtMode(coordinator, device)
    sensor = AVAccessDisplayState(coordinator, device)

    hass.states.async_set("switch.external_power", "on")
    snapshot = coordinator.feedback_snapshot(device)

    assert snapshot.power is True
    assert snapshot.art is None
    assert snapshot.display_state.value == "on"
    assert power.is_on is True
    assert power.assumed_state is False
    assert art.is_on is None
    assert art.assumed_state is True
    assert sensor.native_value == "on"
    assert sensor.extra_state_attributes == {
        "power_feedback_entity_id": "switch.external_power",
        "power_feedback_state": "on",
        "art_feedback_entity_id": None,
        "art_feedback_state": None,
    }


async def test_art_only_feedback_uses_snapshot_switches_and_sensor(hass):
    coordinator, device, _entry = _coordinator(
        hass, art="binary_sensor.external_art"
    )
    power = AVAccessDisplayPower(coordinator, device)
    art = AVAccessSamsungFrameArtMode(coordinator, device)
    sensor = AVAccessDisplayState(coordinator, device)

    hass.states.async_set("binary_sensor.external_art", "on")
    snapshot = coordinator.feedback_snapshot(device)

    assert snapshot.power is None
    assert snapshot.art is True
    assert snapshot.display_state.value == "art"
    assert power.is_on is None
    assert power.assumed_state is True
    assert art.is_on is True
    assert art.assumed_state is False
    assert sensor.native_value == "art"
    assert sensor.extra_state_attributes == {
        "power_feedback_entity_id": None,
        "power_feedback_state": None,
        "art_feedback_entity_id": "binary_sensor.external_art",
        "art_feedback_state": "on",
    }


async def test_decoder_without_feedback_keeps_legacy_optimistic_switch(hass):
    coordinator, device, _entry = _coordinator(hass)
    device.async_set_display_power = AsyncMock()
    power = AVAccessDisplayPower(coordinator, device)
    power.async_write_ha_state = Mock()

    await power.async_turn_on()

    assert power.is_on is True
    assert power.assumed_state is True
    device.async_set_display_power.assert_awaited_once_with(True)


async def test_display_state_sensor_truth_and_provenance(hass):
    coordinator, device, _entry = _coordinator(
        hass,
        power="media_player.kitchen_frame",
        art="binary_sensor.kitchen_art",
    )
    sensor = AVAccessDisplayState(coordinator, device)

    hass.states.async_set("media_player.kitchen_frame", "on")
    hass.states.async_set("binary_sensor.kitchen_art", "off")
    assert sensor.native_value == "watching"
    assert sensor.extra_state_attributes["power_feedback_entity_id"] == (
        "media_player.kitchen_frame"
    )

    hass.states.async_set("media_player.kitchen_frame", "off")
    hass.states.async_set("binary_sensor.kitchen_art", "on")
    assert sensor.native_value == "unknown"


async def test_delayed_reconciliation_does_not_run_device_command(hass, monkeypatch):
    coordinator, device, _entry = _coordinator(
        hass, power="media_player.kitchen_frame"
    )
    callbacks = []
    monkeypatch.setattr(
        "avaccess_ip.coordinator.async_call_later",
        lambda _hass, _delay, callback: callbacks.append(callback) or callbacks.clear,
    )
    device.async_set_display_power = AsyncMock()

    coordinator.async_schedule_feedback_reconciliation(device)
    callbacks[0](None)
    assert not coordinator._feedback_cancel_callbacks

    coordinator.async_schedule_feedback_reconciliation(device)
    coordinator._async_cancel_feedback_callbacks()
    assert not callbacks

    device.async_set_display_power.assert_not_awaited()
