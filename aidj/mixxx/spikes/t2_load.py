"""M0 test 2: load reliability. Run: .venv/bin/python aidj/mixxx/spikes/t2_load.py"""
import json, os, shutil, statistics, sys, time
from common import *
import aidj.bridge.bridge as bridge_mod
from aidj.bridge import protocol

DECKS = protocol.DECKS
TOL = 0.5


def pct(xs, q):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(q * len(xs)))]


def summarize(xs):
    if not xs: return {}
    return {"n": len(xs), "min": round(min(xs), 3), "mean": round(statistics.mean(xs), 3),
            "p50": round(pct(xs, .5), 3), "p90": round(pct(xs, .9), 3), "p95": round(pct(xs, .95), 3),
            "max": round(max(xs), 3)}


class Loader:
    def __init__(self, b):
        self.b = b
        self.last_load = {d: 0.0 for d in DECKS}
        self.loads: list[dict] = []
        b.add_listener(self._l)
        self.ack = {}

    def _l(self, kind, data):
        if kind == "load":
            self.ack[data["deck"]] = (time.monotonic(), data["status"], data["path"])

    def eject(self, deck, timeout=5.0):
        b = self.b
        b.set(deck, "eject", 1); b.set(deck, "eject", 0)
        t0 = time.monotonic()
        ok = wait_for(lambda: not b.control(deck, "track_loaded"), timeout)
        return time.monotonic() - t0 if ok else None

    def load(self, deck, path, truth, eject_first=True, timeout=10.0, expect_fail=False):
        b = self.b
        rec = {"deck": deck, "path": path, "truth": truth}
        if eject_first and b.control(deck, "track_loaded"):
            rec["eject_s"] = self.eject(deck)
        gap = 0.5 - (time.monotonic() - self.last_load[deck])
        if gap > 0: time.sleep(gap)
        self.ack.pop(deck, None)
        t0 = time.monotonic()
        b.load_path(deck, path)
        b.flush()
        rec["t_flush"] = time.monotonic() - t0
        self.last_load[deck] = t0
        got_ack = wait_for(lambda: self.ack.get(deck), timeout)
        if got_ack:
            rec["t_ack"] = got_ack[0] - t0; rec["ack"] = got_ack[1]; rec["ack_path_ok"] = got_ack[2] == path
        else:
            rec["ack"] = None
        if expect_fail:
            time.sleep(1.0)
            rec["loaded_after_1s"] = bool(b.control(deck, "track_loaded"))
            self.loads.append(rec); return rec

        def done():
            return b.control(deck, "track_loaded") and abs((b.control(deck, "duration") or 0) - truth) <= TOL
        ok = wait_for(done, timeout, 0.002)
        rec["t_done"] = time.monotonic() - t0 if ok else None
        rec["ok"] = bool(ok)
        if not ok:
            rec["got_duration"] = b.control(deck, "duration"); rec["got_loaded"] = b.control(deck, "track_loaded")
        self.loads.append(rec)
        return rec


def save(res):
    (ROOT / 'data/aidj/m0_t2.json').write_text(json.dumps(res, indent=1, default=str))


def main():
    phases = sys.argv[1] if len(sys.argv) > 1 else 'ABDC'
    tracks = library_tracks()
    print(len(tracks), "tracks")
    s = Session(fresh=True)
    res = {}
    try:
        s.start(); b = s.bridge
        time.sleep(1.5)
        L = Loader(b)

        # ---- phase A: 100 loads, eject first
        A = []
        for i in range(100 if 'A' in phases else 0):
            tr = tracks[i % len(tracks)]
            A.append(L.load(DECKS[i % 4], tr["path"], tr["duration"]))
            print(i, A[-1].get('ok'), A[-1].get('t_done'), flush=True)
        okA = sum(1 for r in A if r["ok"])
        if A: res["A_100_loads"] = {
            "correct": okA, "of": 100,
            "latency_s_cmd_to_loaded": summarize([r["t_done"] for r in A if r.get("t_done")]),
            "latency_s_cmd_to_ack": summarize([r["t_ack"] for r in A if r.get("t_ack") is not None]),
            "latency_s_send_flush": summarize([r["t_flush"] for r in A]),
            "eject_s": summarize([r["eject_s"] for r in A if r.get("eject_s")]),
            "ack_not_ok": [r["path"] for r in A if r.get("ack") != "ok"],
            "failures": [r for r in A if not r["ok"]]}
        if A: print("A", json.dumps({k: v for k, v in res["A_100_loads"].items() if k != "failures"}, indent=1), flush=True)

        # ---- phase B: special paths
        flo = next(t for t in tracks if "Ke$ha" in t["path"])
        B = {}
        r = L.load("[Channel1]", flo["path"], flo["duration"]); B["spaces_parens_dollar"] = r
        r = L.load("[Channel2]", "/home/nikant/Desktop/dj/songs/does/not/exist.mp3", 0, expect_fail=True); B["nonexistent"] = r
        # unicode + percent + pipe in the name via a symlink in scratch
        weird = SCRATCH / "weird dir" ; weird.mkdir(exist_ok=True)
        ln = weird / "Café 100% | ñ #1 [a] {b} 'q' & +x.mp3"
        if ln.is_symlink() or ln.exists(): ln.unlink()
        shutil.copyfile(flo["path"], ln)   # a symlink would share a canonical location with a loaded deck
        r = L.load("[Channel3]", str(ln), flo["duration"]); B["unicode_percent_pipe_copy"] = r
        r = L.load("[Channel4]", "/home/nikant/Desktop/dj/data/aidj/features/index.json", 0, expect_fail=True); B["non_audio_file"] = r
        r = L.load("[Channel2]", "/home/nikant/Desktop/dj/songs/practice", 0, expect_fail=True); B["directory"] = r
        # still alive afterwards?
        r = L.load("[Channel2]", tracks[0]["path"], tracks[0]["duration"]); B["recovery_after_errors"] = r
        # relative path rejected in Python
        try:
            b.load_path("[Channel1]", "songs/x.mp3"); B["relative_path"] = "accepted?!"
        except ValueError as e:
            B["relative_path"] = f"ValueError: {e}"
        res["B_special"] = B; save(res)
        print("B", json.dumps(B, indent=1, default=str))

        # ---- phase D: load over a loaded deck (no eject), 24 loads, 0.5 s min gap per deck
        D = []
        for i in range(24):
            tr = tracks[(i * 5 + 3) % len(tracks)]
            D.append(L.load(DECKS[i % 4], tr["path"], tr["duration"], eject_first=False))
        save(res)
        res["D_load_over_loaded_no_eject"] = {
            "correct": sum(1 for r in D if r["ok"]), "of": 24,
            "latency_s_cmd_to_loaded": summarize([r["t_done"] for r in D if r.get("t_done")]),
            "failures": [r for r in D if not r["ok"]]}
        print("D", json.dumps({k: v for k, v in res["D_load_over_loaded_no_eject"].items() if k != "failures"}, indent=1), flush=True)
        save(res)

        # ---- phase C: pacing sweep, long symlinked names (stress ~300 bytes)
        longdir = SCRATCH / "long"; longdir.mkdir(exist_ok=True)
        longs = []
        for i, tr in enumerate(tracks[:8]):
            name = (f"{i:02d} " + "long name with spaces and (parens) $ & 100% ñé " * 5)[:200] + ".mp3"
            p = longdir / name
            if p.is_symlink(): p.unlink()
            shutil.copyfile(tr["path"], p); longs.append({"path": str(p), "duration": tr["duration"]})
        C = {}
        orig = (bridge_mod.PATH_CHUNK, bridge_mod.PATH_PAUSE_S)
        for chunk, pause in [(16, 0.005), (32, 0.005), (64, 0.002), (128, 0.001), (100000, 0.0)]:
            bridge_mod.PATH_CHUNK, bridge_mod.PATH_PAUSE_S = chunk, pause
            rs = []
            for i in range(24):
                tr = longs[i % len(longs)]
                rs.append(L.load(DECKS[i % 4], tr["path"], tr["duration"]))
            enc = len(protocol.encode_path(longs[0]["path"]))
            C[f"chunk={chunk},pause={pause}"] = {
                "encoded_len": enc, "correct": sum(1 for r in rs if r["ok"]), "of": 24,
                "ack_err": sum(1 for r in rs if r.get("ack") == "err"),
                "send_flush_s_mean": round(statistics.mean(r["t_flush"] for r in rs), 3),
                "cmd_to_loaded_mean": round(statistics.mean(r["t_done"] for r in rs if r.get("t_done")), 3) if any(r.get("t_done") for r in rs) else None}
            print("C", chunk, pause, C[f"chunk={chunk},pause={pause}"], flush=True)
            res["C_pacing"] = C; save(res)
        bridge_mod.PATH_CHUNK, bridge_mod.PATH_PAUSE_S = orig
        res["C_pacing"] = C
        res["underruns_end"] = b.underruns()
    finally:
        res["quit_method"] = s.close()
    out = ROOT / "data/aidj/m0_t2.json"
    out.write_text(json.dumps(res, indent=1, default=str))
    print("saved", out)


main()
