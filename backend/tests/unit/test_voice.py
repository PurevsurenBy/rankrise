from rankrise.chat.domain import voice

BUILD = voice.BuildInfo(version="0.1.0", commit="a1b2c3d4e5f6")


def test_system_online_message() -> None:
    assert voice.system_online("Purev", BUILD) == (
        "▣ RANKRISE // SYSTEM\n"
        "Signal acquired. Welcome, Purev.\n"
        "The System is online. Registration is not yet available.\n"
        "build 0.1.0 (a1b2c3d)"
    )


def test_voice_has_no_exclamation_marks() -> None:
    assert "!" not in voice.system_online("Purev", BUILD)
