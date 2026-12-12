"""Configuration-flow tests for display feedback mappings."""

from unittest.mock import AsyncMock

from avaccess_ip import config_flow
from avaccess_ip.config_flow import AVAccessOptionsFlow
from avaccess_ip.const import (
    CONF_ART_FEEDBACK_ENTITY,
    CONF_DEVICE_TYPE,
    CONF_DEVICES,
    CONF_DISPLAY_PROFILE,
    CONF_HOST,
    CONF_MAC,
    CONF_NAME,
    CONF_POWER_FEEDBACK_ENTITY,
    CONF_SINKPOWER_MODE,
    DEFAULT_DISPLAY_PROFILE,
    DOMAIN,
    TYPE_DECODER,
)
from avaccess_ip.device import AVDevice
from pytest_homeassistant_custom_component.common import MockConfigEntry


def _decoder() -> dict:
    return {
        CONF_HOST: "192.0.2.20",
        CONF_DEVICE_TYPE: TYPE_DECODER,
        CONF_NAME: "Kitchen",
        CONF_MAC: "001122334455",
        CONF_DISPLAY_PROFILE: DEFAULT_DISPLAY_PROFILE,
        CONF_SINKPOWER_MODE: "cec",
    }


def test_feedback_selectors_allow_unconfigured_values():
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_DEVICES: []}, options={})
    flow = AVAccessOptionsFlow(entry)
    flow._pending = {}

    validated = flow._power_config_schema()({CONF_SINKPOWER_MODE: "cec"})

    assert CONF_POWER_FEEDBACK_ENTITY not in validated
    assert CONF_ART_FEEDBACK_ENTITY not in validated


async def test_add_decoder_persists_feedback_mappings(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_DEVICES: []}, options={})
    entry.add_to_hass(hass)
    flow = AVAccessOptionsFlow(entry)
    flow.hass = hass
    flow._pending = _decoder()
    flow._async_apply_power_config = AsyncMock()

    result = await flow.async_step_power_config(
        {
            CONF_SINKPOWER_MODE: "cec",
            CONF_POWER_FEEDBACK_ENTITY: "media_player.kitchen_frame",
            CONF_ART_FEEDBACK_ENTITY: "binary_sensor.kitchen_art",
        }
    )

    assert result["type"] == "create_entry"
    saved = entry.data[CONF_DEVICES][0]
    assert saved[CONF_MAC] == "001122334455"
    assert saved[CONF_POWER_FEEDBACK_ENTITY] == "media_player.kitchen_frame"
    assert saved[CONF_ART_FEEDBACK_ENTITY] == "binary_sensor.kitchen_art"


async def test_edit_decoder_can_clear_feedback_mappings(hass, monkeypatch):
    decoder = {
        **_decoder(),
        CONF_POWER_FEEDBACK_ENTITY: "media_player.kitchen_frame",
        CONF_ART_FEEDBACK_ENTITY: "binary_sensor.kitchen_art",
    }
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_DEVICES: [decoder]}, options={})
    entry.add_to_hass(hass)
    flow = AVAccessOptionsFlow(entry)
    flow.hass = hass
    flow._pending[CONF_HOST] = decoder[CONF_HOST]
    flow._async_apply_power_config = AsyncMock()

    identified = AVDevice(host=decoder[CONF_HOST], device_type=TYPE_DECODER)
    identified.mac = decoder[CONF_MAC]
    monkeypatch.setattr(
        config_flow, "_verify_device", AsyncMock(return_value=(identified, None))
    )

    submitted = flow._edit_device_schema(decoder)(
        {
            CONF_HOST: decoder[CONF_HOST],
            CONF_NAME: decoder[CONF_NAME],
            CONF_DISPLAY_PROFILE: DEFAULT_DISPLAY_PROFILE,
            CONF_SINKPOWER_MODE: "cec",
        }
    )

    result = await flow.async_step_edit_device(submitted)
    assert result["type"] == "create_entry"
    saved = entry.data[CONF_DEVICES][0]
    assert saved[CONF_MAC] == "001122334455"
    assert saved[CONF_POWER_FEEDBACK_ENTITY] == ""
    assert saved[CONF_ART_FEEDBACK_ENTITY] == ""
