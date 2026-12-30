"""Mapping install and silent profile, on synthetic profiles only."""
import xml.etree.ElementTree as ET

import pytest

from aidj.bridge import install

SOUND = """<!DOCTYPE SoundManagerConfig>
<SoundManagerConfig api="ALSA" deck_count="4" samplerate="44100">
 <SoundDevice name="airdopes" portAudioIndex="20">
  <output channel="0" channel_count="2" index="0" type="Headphones"/>
 </SoundDevice>
 <SoundDevice name="laptop_speakers" portAudioIndex="21">
  <output channel="0" channel_count="2" index="0" type="Master"/>
 </SoundDevice>
</SoundManagerConfig>
"""


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(install, "mixxx_running", lambda: False)
    src = tmp_path / "src"
    src.mkdir()
    (src / "mixxx.cfg").write_text(
        f"[ControllerPreset]\nOther {src}/controllers/o.midi.xml\n\n[Controller]\nOther 1\n")
    (src / "soundconfig.xml").write_text(SOUND)
    (src / "mixxx.log").write_text("x")
    return src


def test_install(profile, monkeypatch):
    before = (profile / "mixxx.cfg").read_text()
    backup = install.install_mapping(profile)
    assert backup.read_text() == before
    cfg = (profile / "mixxx.cfg").read_text()
    assert f"AIDJ {profile}/controllers/AIDJ-Bridge.midi.xml\n" in cfg
    assert "[Controller]\nOther 1\nAIDJ 1\n" in cfg
    assert (profile / "controllers" / "AIDJ-Bridge.js").is_file()
    install.install_mapping(profile)
    assert (profile / "mixxx.cfg").read_text() == cfg
    monkeypatch.setattr(install, "mixxx_running", lambda: True)
    with pytest.raises(RuntimeError):
        install.install_mapping(profile)


def test_silent_profile(profile, tmp_path):
    dst = install.make_silent_profile(profile, tmp_path / "dst")
    devices = ET.parse(dst / "soundconfig.xml").getroot().findall("SoundDevice")
    assert [d.get("name") for d in devices] == ["laptop_speakers"]
    assert [o.get("type") for o in devices[0]] == ["Master"]
    assert f"Other {dst}/controllers/o.midi.xml" in (dst / "mixxx.cfg").read_text()
    assert not (dst / "mixxx.log").exists()
    assert (profile / "soundconfig.xml").read_text() == SOUND
    with pytest.raises(FileExistsError):
        install.make_silent_profile(profile, dst)
    with pytest.raises(ValueError):
        install.make_silent_profile(profile, profile / "inside")
