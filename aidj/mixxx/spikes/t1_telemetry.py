"""M0 test 1: pairing and telemetry. Run: .venv/bin/python aidj/mixxx/spikes/t1_telemetry.py"""
import json, statistics, sys, time
from common import *

def main():
    s = Session(fresh=True)
    res = {}
    try:
        s.start()
        b = s.bridge
        res["hello_after_launch_s"] = round(s.t_hello - s.t_launch, 2)
        time.sleep(1.0)
        res["capabilities"] = b.capabilities()
        res["connections"] = b.connections
        # snapshot rate over 10 s
        b.raw.clear(); b.bad_frames = 0
        time.sleep(10.0)
        from aidj.bridge.protocol import decode_sysex, parse_frame, SNAP_KEYS
        s1 = [t for t, m in b.raw if (decode_sysex(m) or "").startswith("S1|")]
        s2 = [t for t, m in b.raw if (decode_sysex(m) or "").startswith("S2|")]
        iv = [(b_ - a) * 1000 for a, b_ in zip(s1, s1[1:])]
        res["snapshot"] = {
            "n_s1": len(s1), "n_s2": len(s2),
            "rate_hz": round((len(s1) - 1) / (s1[-1] - s1[0]), 2),
            "interval_ms_mean": round(statistics.mean(iv), 1),
            "interval_ms_stdev": round(statistics.pstdev(iv), 1),
            "interval_ms_p50": round(statistics.median(iv), 1),
            "interval_ms_p95": round(sorted(iv)[int(len(iv) * .95)], 1),
            "interval_ms_max": round(max(iv), 1), "interval_ms_min": round(min(iv), 1)}
        # frame integrity
        intact = 0; bad = 0; sizes = []
        for t, m in b.raw:
            p = decode_sysex(m)
            if p is None: bad += 1; continue
            sizes.append(len(m))
            if p[:2] in ("S1", "S2"):
                f = parse_frame(p)
                if f is None: bad += 1; continue
                want = 2 if p[:2] == "S1" else 2
                if len(f["decks"]) == want and all(len(d) == len(SNAP_KEYS) for d in f["decks"].values()):
                    intact += 1
                else: bad += 1
        res["frames"] = {"intact_snapshot_frames": intact, "bad": bad, "bridge_bad_frames": b.bad_frames,
                         "max_sysex_bytes": max(sizes)}
        pub = [m for t, m in b.raw if (decode_sysex(m) or "").startswith("S2|")]
        res["sample_S1"] = next(decode_sysex(m) for t, m in b.raw if (decode_sysex(m) or "").startswith("S1|"))
        res["sample_S2"] = decode_sysex(pub[0])
        # sysex_in
        res["sysex_in_probe"] = b.capabilities()["sysex_in"]
        # num_decks
        res["num_decks_initial"] = b.dbg_get("[App]", "num_decks")
        b.set("[App]", "num_decks", 2); time.sleep(1.0)
        res["num_decks_after_set2"] = b.dbg_get("[App]", "num_decks")
        res["ch3_exists_with_2_decks"] = b.dbg_get("[Channel3]", "volume")
        b.set("[App]", "num_decks", 4); time.sleep(1.5)
        res["num_decks_after_set4"] = b.dbg_get("[App]", "num_decks")
        time.sleep(1.0)
        st = b.state()
        res["deck3_4_snapshot_after_restore"] = {g: (st[g].volume, st[g].track_loaded) for g in ("[Channel3]", "[Channel4]")}
        # underrun counter
        cands = [("[App]", "audio_latency_overload_count"), ("[Master]", "audio_latency_overload_count"),
                 ("[Main]", "audio_latency_overload_count"), ("[Master]", "audio_latency_usage"),
                 ("[App]", "audio_latency_usage"), ("[Master]", "audio_buffer_underflow_count"),
                 ("[App]", "indicator_250ms")]
        res["underrun_probe"] = {f"{g},{k}": b.dbg_get(g, k) for g, k in cands}
        res["bridge_underruns()"] = b.underruns()
        res["main_vu_sample"] = b.main_vu()
        res["window_close"] = None
    finally:
        res["quit_method"] = s.close()
    out = ROOT / "data/aidj/m0_t1.json"
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))

main()
