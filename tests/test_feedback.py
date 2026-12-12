"""Behavioral tests for display feedback state derivation (no HA required)."""

from avaccess_ip.feedback import (
    DisplayState,
    FeedbackSnapshot,
    derive_display_state,
    entity_state_to_bool,
    validate_feedback_mapping,
)


def test_binary_and_switch_feedback_map_on_off_and_preserve_unknown():
    assert entity_state_to_bool("binary_sensor", "on") is True
    assert entity_state_to_bool("switch", "off") is False
    assert entity_state_to_bool("switch", "unavailable") is None
    assert entity_state_to_bool("binary_sensor", "unknown") is None
    assert entity_state_to_bool("switch", None) is None


def test_media_player_feedback_maps_active_standby_and_unknown_states():
    for state in ("on", "playing", "paused", "idle", "buffering"):
        assert entity_state_to_bool("media_player", state) is True
    for state in ("off", "standby"):
        assert entity_state_to_bool("media_player", state) is False
    assert entity_state_to_bool("media_player", "unavailable") is None


def test_display_state_truth_table_is_conservative():
    cases = [
        (False, None, DisplayState.OFF),
        (False, False, DisplayState.OFF),
        (False, True, DisplayState.UNKNOWN),
        (True, None, DisplayState.ON),
        (True, False, DisplayState.WATCHING),
        (True, True, DisplayState.ART),
        (None, True, DisplayState.ART),
        (None, False, DisplayState.UNKNOWN),
        (None, None, DisplayState.UNKNOWN),
    ]
    for power, art, expected in cases:
        assert derive_display_state(power, art) is expected


def test_snapshot_reports_raw_state_and_source_provenance():
    snapshot = FeedbackSnapshot.from_states(
        power_entity_id="media_player.kitchen_tv",
        power_raw_state="playing",
        art_entity_id="binary_sensor.kitchen_art_mode",
        art_raw_state="off",
    )

    assert snapshot.power is True
    assert snapshot.art is False
    assert snapshot.display_state is DisplayState.WATCHING
    assert snapshot.attributes == {
        "power_feedback_entity_id": "media_player.kitchen_tv",
        "power_feedback_state": "playing",
        "art_feedback_entity_id": "binary_sensor.kitchen_art_mode",
        "art_feedback_state": "off",
    }


def test_missing_configured_source_starts_unknown_not_off():
    snapshot = FeedbackSnapshot.from_states(
        power_entity_id="switch.missing_tv",
        power_raw_state=None,
        art_entity_id=None,
        art_raw_state=None,
    )
    assert snapshot.power is None
    assert snapshot.display_state is DisplayState.UNKNOWN


def test_assumed_state_source_is_not_treated_as_observed_feedback():
    snapshot = FeedbackSnapshot.from_states(
        power_entity_id="switch.optimistic_tv",
        power_raw_state="on",
        power_assumed_state=True,
        art_entity_id=None,
        art_raw_state=None,
    )
    assert snapshot.power is None
    assert snapshot.display_state is DisplayState.UNKNOWN


def test_feedback_mapping_rejects_same_source_and_own_integration_entities():
    assert validate_feedback_mapping(
        "switch.tv", "switch.tv", own_entity_ids=set()
    ) == {"art_feedback_entity": "same_feedback_source"}
    assert validate_feedback_mapping(
        "switch.av_access_display_power",
        None,
        own_entity_ids={"switch.av_access_display_power"},
    ) == {"power_feedback_entity": "own_integration_entity"}


def test_feedback_mapping_accepts_independent_external_sources_and_clear_values():
    assert validate_feedback_mapping(
        "media_player.tv",
        "binary_sensor.tv_art",
        own_entity_ids={"switch.av_access_display_power"},
    ) == {}
    assert validate_feedback_mapping("", None, own_entity_ids=set()) == {}
