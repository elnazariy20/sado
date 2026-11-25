import socket

import numpy as np
import pytest

from sado import profile as P
from sado.config import load_config, load_phrases
from sado.features import FEAT_DIM, LIP_IDX, normalize_lips
from sado.recognizer import DTWRecognizer, dtw_distance, leave_one_out
from sado.vad import VisualVAD


@pytest.fixture
def cfg():
    c = load_config()
    c["security"]["scrypt_n"] = 1024  # testda tez
    return c


@pytest.fixture
def tmp_profiles(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "PROFILES_DIR", tmp_path)
    return tmp_path


def test_phrases_same_ids():
    ids = [[p.id for p in load_phrases(lang)] for lang in ("uz", "ru", "en")]
    assert ids[0] == ids[1] == ids[2] and len(ids[0]) == 300
    assert len(load_phrases("uz", tier=1)) == 30


def test_polygon_area_shoelace():
    from sado.features import polygon_area
    sq = np.array([[0, 0], [2, 0], [2, 2], [0, 2]], float)
    assert abs(polygon_area(sq) - 4.0) < 1e-9
    t = np.linspace(0, 2 * np.pi, 400, endpoint=False)
    circ = np.stack([np.cos(t), np.sin(t)], 1)
    assert abs(polygon_area(circ) - np.pi) < 1e-3


def test_mouth_roi_and_dct_invariance():
    import cv2
    from sado.features import N_DCT, dct_features, mouth_roi
    img = np.zeros((400, 600), np.uint8)
    cv2.ellipse(img, (300, 200), (80, 30), 0, 0, 360, 200, -1)
    a = mouth_roi(img, (300, 200), 160.0, 0.0, 64, 32)
    # aylantirilgan va kattalashtirilgan versiya — tekislangandan keyin bir xil bo'lishi kerak
    M = cv2.getRotationMatrix2D((300, 200), 20, 1.5)
    img2 = cv2.warpAffine(img, M, (600, 400))
    b = mouth_roi(img2, (300, 200), 240.0, np.deg2rad(-20), 64, 32)
    fa, fb = dct_features(a), dct_features(b)
    assert fa.shape == (N_DCT,)
    assert np.corrcoef(fa, fb)[0, 1] > 0.95
    assert np.abs(dct_features(a) - dct_features((a * 0.5 + 40).astype(np.uint8))).max() < 0.2


def test_normalize_invariant_to_scale_shift_rotation():
    rng = np.random.default_rng(1)
    pts = rng.normal(size=(len(LIP_IDX), 2)).astype(np.float64) * 20 + 300
    a = normalize_lips(pts)
    ang = 0.3
    R = np.array([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]])
    b = normalize_lips((pts @ R.T) * 1.7 + 55)
    assert np.allclose(a, b, atol=1e-6)


def test_dtw_time_warp():
    t = np.linspace(0, 1, 30)
    a = np.stack([np.sin(6 * t), np.cos(4 * t)], 1)
    t2 = np.linspace(0, 1, 50)
    b = np.stack([np.sin(6 * t2), np.cos(4 * t2)], 1)   # sekinroq aytilgan
    c = np.stack([np.cos(6 * t), np.sin(9 * t)], 1)     # boshqa ibora
    assert dtw_distance(a, b) < dtw_distance(a, c)


def _synthetic(rng, n_phr=8, n_rep=5):
    base = {f"p{i}": rng.normal(size=(rng.integers(20, 40), FEAT_DIM)) for i in range(n_phr)}
    def variant(s):
        t = len(s)
        n = int(t * rng.uniform(0.8, 1.25))
        idx = np.linspace(0, t - 1, n).round().astype(int)
        return (s[idx] + rng.normal(scale=0.25, size=(n, FEAT_DIM))).astype(np.float32)
    return {k: [variant(s) for _ in range(n_rep)] for k, s in base.items()}


def test_recognizer_accuracy_synthetic(cfg):
    rng = np.random.default_rng(0)
    tm = _synthetic(rng)
    r = leave_one_out(tm, cfg["recognizer"])
    assert r["top1"] > 0.95
    assert r["ms_avg"] < 200


def test_recognizer_decisions(cfg):
    rng = np.random.default_rng(3)
    tm = _synthetic(rng)
    rec = DTWRecognizer(cfg["recognizer"])
    assert rec.recognize(tm["p0"][0], {}).decision == "empty"
    res = rec.recognize(tm["p2"][0], {k: v[1:] for k, v in tm.items()})
    assert res.candidates[0].phrase_id == "p2"


def test_vad_detects_segment(cfg):
    vad = VisualVAD(cfg["vad"], fps=30)
    vec = np.zeros(FEAT_DIM, np.float32)
    events = []
    for _ in range(30):
        vad.update(vec, 0.02, None)
    for i in range(30):   # 1 s gapirish
        e = vad.update(vec + i, 0.02 + 0.25 * abs(np.sin(i / 2.5)), None)
        if e:
            events.append(e.kind)
    for _ in range(30):
        e = vad.update(vec, 0.02, None)
        if e:
            events.append(e.kind)
            if e.kind == "end":
                assert 15 < len(e.frames) < 50
    assert events[0] == "start" and "end" in events


def test_profile_encrypt_roundtrip_and_pin(cfg, tmp_profiles):
    p = P.Profile.create("Test", "1234", ["uz"], cfg)
    seq = np.ones((10, FEAT_DIM), np.float32)
    p.add_template("uz:suv", seq)
    p.save_voice("uz", "suv", b"RIFFfake")
    p.add_template("uz:suv", seq * 2, roi=np.zeros((10, 88, 88), np.uint8))
    p.close()
    import sqlite3
    db = sqlite3.connect(tmp_profiles / p.id / "samples.db")
    blob = db.execute("SELECT feat FROM samples LIMIT 1").fetchone()[0]
    db.close()
    assert blob.startswith(P.MAGIC) and np.ones(4, np.float32).tobytes() not in blob  # shifrlangan
    q = P.Profile.open(p.id, "1234", cfg)
    assert np.allclose(q.templates["uz:suv"][0], seq) and len(q.templates["uz:suv"]) == 2
    assert q.db_stats()["with_roi"] == 1
    assert q.undo_last("uz:suv") and len(q.templates["uz:suv"]) == 1
    q.close()
    assert q.load_voice("uz", "suv") == b"RIFFfake"
    with pytest.raises(P.PinError):
        P.Profile.open(p.id, "0000", cfg)
    log = (tmp_profiles / p.id / "audit.log").read_text(encoding="utf-8")
    assert "PIN xato" in log and "1234" not in log


def test_pin_lockout(cfg, tmp_profiles):
    p = P.Profile.create("T", "5678", ["uz"], cfg)
    for _ in range(cfg["security"]["pin_max_attempts"] - 1):
        with pytest.raises(P.PinError):
            P.Profile.open(p.id, "1111", cfg)
    with pytest.raises(P.LockedError):
        P.Profile.open(p.id, "1111", cfg)
    with pytest.raises(P.LockedError):  # to'g'ri PIN ham hozir ishlamaydi
        P.Profile.open(p.id, "5678", cfg)


def test_export_import(cfg, tmp_profiles, tmp_path):
    p = P.Profile.create("E", "4321", ["uz", "ru"], cfg)
    p.add_template("uz:ha", np.zeros((5, FEAT_DIM), np.float32))
    p.close()
    f = p.export(tmp_path / "x.sadoprofile")
    import shutil
    shutil.rmtree(tmp_profiles / p.id)
    pid = P.import_profile(f)
    assert pid == p.id
    q = P.Profile.open(pid, "4321", cfg)
    assert "uz:ha" in q.templates
    q.close()


def test_offline_guard():
    from sado.security import OfflineViolation, enable_offline_guard
    enable_offline_guard()
    with pytest.raises(OfflineViolation):
        socket.create_connection(("8.8.8.8", 53), timeout=1)


def test_uzbek_to_cyrillic():
    from sado.uzbek import to_cyrillic
    assert to_cyrillic("Menga suv bering") == "Менга сув беринг"
    assert to_cyrillic("Og'riyapti") == "Оғрияпти"
    assert to_cyrillic("Shifokorni chaqiring") == "Шифокорни чақиринг"
    assert to_cyrillic("Yo'q") == "Йўқ"


def test_tts_routing(cfg, tmp_path):
    from sado import voice as V
    V.setup_tts({"tts": {"silero_model": "yoq.pt"}}, tmp_path)
    assert not V.tts_available("uz")          # model yo'q -> o'zbekcha ovoz o'chiq
    assert V.tts_available("ru") == V.sapi_available("ru")
    from sado.config import ROOT
    V.setup_tts(cfg, ROOT)


def test_to_rate_fps_invariant():
    from sado.features import to_rate
    f = lambda t: np.stack([np.sin(2 * np.pi * 1.3 * t), np.cos(2 * np.pi * 0.7 * t)], 1)  # noqa: E731
    t15 = np.arange(0, 1.2, 1 / 15)
    t30 = np.arange(0, 1.2, 1 / 30)
    a, b = to_rate(f(t15), t15, 25), to_rate(f(t30), t30, 25)
    n = min(len(a), len(b))
    assert abs(len(a) - len(b)) <= 1 and np.abs(a[:n] - b[:n]).max() < 0.12


def test_one_euro_reduces_jitter_keeps_motion():
    from sado.features import OneEuro
    rng = np.random.default_rng(0)
    f = OneEuro()
    ts = np.arange(60) / 15
    still = np.stack([f(np.array([0.0]) + rng.normal(0, 0.02, 1), t) for t in ts])
    assert still[10:].std() < 0.7 * 0.02          # titrash kamida 30% kamayadi
    f.reset()
    ramp = np.stack([f(np.array([t * 2.0]), t) for t in ts])   # tez harakat: kechikish kichik
    assert abs(ramp[-1, 0] - ts[-1] * 2.0) < 0.35


def test_legacy_v2_retimed(cfg, tmp_profiles):
    from sado.features import RATE_HZ, retime
    seq = np.ones((15, FEAT_DIM), np.float32)            # v2: 15 kadr = 1 s (15 kadr/s)
    out = retime(seq, 15.0, RATE_HZ)
    assert len(out) == 24 and np.allclose(out, 1)   # 15 kadr = 14/15 s -> 24 qadam (25 Hz)


def test_vad_returns_timestamps(cfg):
    vad = VisualVAD(cfg["vad"], fps=15)
    vec = np.zeros(FEAT_DIM, np.float32)
    ev_end = None
    for i in range(60):
        o = 0.3 if 10 <= i < 25 else 0.0
        ev = vad.update(vec, o, None, None, 100 + i / 15)
        if ev is not None and ev.kind == "end":
            ev_end = ev
    assert ev_end is not None and len(ev_end.ts) == len(ev_end.frames)
    assert np.all(np.diff(ev_end.ts) > 0)


def test_emergency_never_auto():
    from sado.recognizer import gate_decision
    emg = {"nafas", "yordam"}
    assert gate_decision("auto", "nafas", emg) == "confirm"     # shoshilinch: tasdiq shart
    assert gate_decision("auto", "suv", emg) == "auto"          # oddiy ibora: o'zgarmaydi
    assert gate_decision("choose", "nafas", emg) == "choose"
    assert gate_decision("reject", "nafas", emg) == "reject"
    from sado.config import load_phrases
    for lang in ("uz", "ru", "en"):                             # har tilda shoshilinch iboralar belgilangan
        assert sum(p.emergency for p in load_phrases(lang)) >= 5


def test_worker_survives_segments(cfg, monkeypatch):
    """Regressiya: ibora tugagach ham kamera oqimi to'xtamasligi kerak (v0.3 da to'xtab qolardi)."""
    import threading
    from types import SimpleNamespace
    from sado.gui import worker as W

    class FakeCam:
        def __init__(self, *a, **k):
            self.n = 0
        def start(self):
            pass
        def stop(self):
            pass
        def read(self, last=-1, timeout=1.0):
            assert isinstance(last, int)          # kadr hisoblagichi son bo'lishi shart
            self.n += 1
            threading.Event().wait(0.01)
            return self.n, 100 + self.n / 15, np.zeros((48, 64, 3), np.uint8)

    class FakeExt:
        def __init__(self, *a, **k):
            self.i = 0
        def process(self, frame, ts):
            self.i += 1
            o = 0.3 if (self.i % 120) in range(5, 50) else 0.0   # har 120 kadrda bitta "ibora"
            return SimpleNamespace(ok=True, vec=np.full(FEAT_DIM, o, np.float32), openness=o,
                                   bs=None, roi=None, roi_small=None, warnings=[], lip_px=None,
                                   mouth_box=None)
        def close(self):
            pass

    monkeypatch.setattr(W, "Camera", FakeCam)
    monkeypatch.setattr(W, "LipExtractor", FakeExt)
    monkeypatch.setattr(W, "verify_model", lambda p: None)
    monkeypatch.setattr(W.Worker, "_draw", staticmethod(lambda *a, **k: None))
    segs = []
    real_to_rate = W.to_rate

    def spy(frames, ts, hz):
        m = real_to_rate(frames, ts, hz)
        segs.append(m.shape)
        return m
    monkeypatch.setattr(W, "to_rate", spy)
    w = W.Worker(cfg)
    w.ui_busy = True                                # ekranga chizish o'chirilgan
    th = threading.Thread(target=w.run, daemon=True)
    th.start()
    threading.Event().wait(4.0)
    w._run = False
    th.join(2)
    assert len(segs) >= 2, segs                     # birinchi iboradan keyin ham ishlashda davom etdi
    assert all(s[1] == FEAT_DIM for s in segs)


def test_vad_ends_every_phrase_no_baseline_drift(cfg):
    """Regressiya: tinch holat gap boshidagi ochilishni yutib, keyingi iboralar tugamay qolardi."""
    vad = VisualVAD(cfg["vad"], fps=30)
    vad.set_fps(90)
    vec = np.zeros(FEAT_DIM, np.float32)
    ends = 0
    for i in range(600):
        o = 0.3 if (i % 120) in range(5, 50) else 0.0
        ev = vad.update(vec, o, None, None, i / 90)
        ends += ev is not None and ev.kind == "end"
    assert ends == 5


def test_vad_ends_when_mouth_stops_in_other_pose(cfg):
    """Og'iz gapdan keyin boshqa holatda qimirlamay qolsa ham ibora tugaydi."""
    vad = VisualVAD(cfg["vad"], fps=30)
    vec = np.zeros(FEAT_DIM, np.float32)
    end_at = None
    for i in range(200):
        o = 0.0 if i < 10 else (0.15 + 0.1 * np.sin(i) if i < 40 else 0.08)   # gap, keyin yarim ochiq
        ev = vad.update(vec, o, None, None, i / 30)
        if ev is not None and ev.kind == "end":
            end_at = i
            break
    assert end_at is not None and end_at < 40 + 35   # 6 s (180 kadr) emas, ~1 s ichida
