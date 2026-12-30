import sqlite3

import pytest

from djteacher import library


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "mixxxdb.sqlite"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE library (id INTEGER PRIMARY KEY, location INTEGER, bpm FLOAT, key TEXT,
                              duration FLOAT, samplerate INTEGER, mixxx_deleted INTEGER);
        CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT, fs_deleted INTEGER);
        CREATE TABLE cues (id INTEGER PRIMARY KEY, track_id INTEGER, type INTEGER,
                           position INTEGER, hotcue INTEGER);
        INSERT INTO track_locations VALUES (10, '/m/songs/punjabi/a.mp3', 0),
            (11, '/m/songs/practice/b.mp3', 0), (12, '/m/x/gone.mp3', 0);
        INSERT INTO library VALUES (1, 10, 100.0, 'Cm', 200.0, 44100, 0),
            (2, 11, 128.0, '', 180.0, 48000, 0), (3, 12, 90.0, 'D', 100.0, 44100, 1);
        INSERT INTO cues (track_id, type, position, hotcue) VALUES
            (1, 1, 882000, 0), (1, 1, 1764000, 2), (1, 2, 5, -1), (2, 1, 96000, 1);
    """)
    con.commit()
    con.close()
    return path


def test_list_tracks_and_read_only(db, tmp_path):
    tracks = library.list_tracks(db, tmp_path / "tracks.json")
    assert [(t.track_id, t.folder, t.key) for t in tracks] == [(1, "punjabi", "Cm"), (2, "practice", None)]
    con = library.connect(db)
    with pytest.raises(sqlite3.OperationalError):
        con.execute("DELETE FROM cues")
    con.close()


def test_hotcues_anchor_and_overrides(db, tmp_path):
    meta_path = tmp_path / "tracks.json"
    assert library.hotcues(1, db) == {1: 10.0, 3: 20.0}
    assert library.set_anchor_from_hotcue1(2, db, meta_path) is None  # only hotcue 2
    meta = library.set_anchor_from_hotcue1(1, db, meta_path)
    assert (meta.anchor_s, meta.anchor_verified) == (10.0, True)
    meta.phrase_bars = 8
    library.save_track_meta(meta, meta_path)
    assert library.load_track_meta(1, db, meta_path) == meta
    assert library.load_track_meta(99, db, meta_path) is None


def test_match_loaded_track(db, tmp_path):
    meta_path = tmp_path / "tracks.json"
    assert library.match_loaded_track(200.04, 100.04, db, meta_path).track_id == 1
    assert library.match_loaded_track(200.06, 100.0, db, meta_path) is None
    assert library.match_loaded_track(200.0, 100.06, db, meta_path) is None
    assert library.match_loaded_track(0.0, 0.0, db, meta_path) is None


def test_export_m3u(db, tmp_path):
    out = library.export_m3u([2, 1], tmp_path / "lesson.m3u", db)
    lines = out.read_text().splitlines()
    assert lines[0] == "#EXTM3U"
    assert lines[2::2] == ["/m/songs/practice/b.mp3", "/m/songs/punjabi/a.mp3"]


@pytest.mark.skipif(not library.DEFAULT_DB.exists(), reason="no Mixxx database")
def test_real_database_smoke(tmp_path):
    tracks = library.list_tracks(meta_path=tmp_path / "tracks.json")
    assert tracks and all(t.path for t in tracks)
    for track in tracks:
        assert all(0 <= s <= track.duration + 1 for s in library.hotcues(track.track_id).values())
