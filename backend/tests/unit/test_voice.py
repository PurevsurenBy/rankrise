from rankrise.chat.domain import voice

BUILD = voice.BuildInfo(version="0.1.0", commit="a1b2c3d4e5f6")


def test_welcome_new() -> None:
    assert voice.welcome_new("Purev", BUILD, voice.CHOOSE_REGION) == (
        "▣ RANKRISE // SYSTEM\n"
        "Signal acquired. Player registered: Purev.\n"
        "Your day runs on your local time. Select your region.\n"
        "Send /delete at any time to erase your data.\n"
        "build 0.1.0 (a1b2c3d)"
    )


def test_every_message_has_header_and_build_and_no_exclamation_marks() -> None:
    for text in (
        voice.welcome_new("Purev", BUILD, voice.CHOOSE_REGION),
        voice.welcome_back("Purev", BUILD, voice.STATE_LIMITS),
        voice.welcome_back("Purev", BUILD, voice.ONBOARDED),
    ):
        assert text.startswith(voice.HEADER)
        assert text.endswith("build 0.1.0 (a1b2c3d)")
        assert "!" not in text
