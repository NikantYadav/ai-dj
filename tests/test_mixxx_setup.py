import pytest

from djteacher import mixxx_setup

CFG = """[Config]
Version 2.5.6

[ControllerPreset]
Inpulse /usr/share/x.midi.xml

[Controller]
Inpulse 1

[Controls]
RateRangePercent 8
"""


def test_install_on_profile_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(mixxx_setup, "mixxx_running", lambda: False)
    cfg = tmp_path / "mixxx.cfg"
    cfg.write_text(CFG)
    backup = mixxx_setup.install_telemetry_mapping(tmp_path)
    assert backup.read_text() == CFG
    xml = tmp_path / "controllers" / mixxx_setup.MAPPING_XML
    assert xml.is_file() and (tmp_path / "controllers" / mixxx_setup.MAPPING_JS).is_file()
    added = [f"DJTeacher {xml}", "DJTeacher 1"]
    lines = cfg.read_text().splitlines()
    assert [l for l in lines if l not in added] == CFG.splitlines()
    parsed = mixxx_setup.read_cfg(cfg)
    assert parsed["ControllerPreset"]["DJTeacher"] == str(xml)
    assert parsed["Controller"] == {"Inpulse": "1", "DJTeacher": "1"}
    once = cfg.read_text()
    mixxx_setup.install_telemetry_mapping(tmp_path)
    assert cfg.read_text() == once


def test_missing_sections_are_appended():
    text = mixxx_setup.set_cfg_value("[A]\nx 1", "Controller", "DJTeacher", "1")
    assert text == "[A]\nx 1\n\n[Controller]\nDJTeacher 1\n"


def test_install_refuses_while_mixxx_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(mixxx_setup, "mixxx_running", lambda: True)
    (tmp_path / "mixxx.cfg").write_text(CFG)
    with pytest.raises(RuntimeError):
        mixxx_setup.install_telemetry_mapping(tmp_path)
    assert (tmp_path / "mixxx.cfg").read_text() == CFG
