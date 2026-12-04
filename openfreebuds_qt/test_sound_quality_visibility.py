from openfreebuds_qt.app.module.sound_quality import has_sound_quality_section


def test_no_sound_group_hides_section():
    assert has_sound_quality_section(None) is False
    assert has_sound_quality_section({}) is False


def test_volume_only_properties_do_not_show_section():
    # Eyewear 2 exposes big_volume and smart_call_volume, but neither is rendered
    # by the sound quality page.
    assert has_sound_quality_section({
        "big_volume": "false",
        "smart_call_volume": "true",
        "smart_call_volume_supported": "true",
        "smart_call_volume_instruction": "…",
    }) is False


def test_quality_preference_shows_section():
    assert has_sound_quality_section({"quality_preference": "sqp_quality"}) is True


def test_equalizer_shows_section():
    assert has_sound_quality_section({"equalizer_preset": "default"}) is True
    assert has_sound_quality_section({"equalizer_preset_options": "default,pop"}) is True
    assert has_sound_quality_section({"equalizer_rows": "[0,0,0]"}) is True


def test_none_values_do_not_show_section():
    assert has_sound_quality_section({
        "quality_preference": None,
        "equalizer_preset": None,
        "equalizer_preset_options": None,
        "equalizer_rows": None,
    }) is False
