# -*- coding: utf-8 -*-
"""Trang Sua am thanh: nguon am thanh (48 kHz mono), danh sach doan (EDL), phat hien tieng noi (VAD), xuat file.

EDL = danh sach doan [{"src": id, "a": giay_bat_dau, "b": giay_ket_thuc}] noi lien nhau theo thu tu.
"""
import json
import logging
import os
import threading
import time
import urllib.request
import uuid

import numpy as np

log = logging.getLogger("studio.edit")
SR = 48000
VAD_URLS = [
    "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx",
    "https://huggingface.co/onnx-community/silero-vad/resolve/main/onnx/model.onnx",
]


def resample(x, sr, to):
    x = np.asarray(x, dtype=np.float32)
    if sr == to or len(x) == 0:
        return x
    try:
        from scipy.signal import resample_poly
        import math
        g = math.gcd(int(sr), int(to))
        return resample_poly(x, to // g, sr // g).astype(np.float32)
    except Exception:  # noqa: BLE001
        n = int(round(len(x) * to / sr))
        return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


class AudioEditStore:
    def __init__(self, data_dir, models_dir):
        self.dir = os.path.join(data_dir, "editor")
        self.models_dir = models_dir
        os.makedirs(self.dir, exist_ok=True)
        self.cache = {}           # id -> wav (float32), giu toi da vai nguon gan nhat
        self.lock = threading.Lock()
        self._vad = None
        self._vad_failed = False
        self.cleanup()

    # ---- nguon ------------------------------------------------------------------
    def cleanup(self, days=3):
        now = time.time()
        for f in os.listdir(self.dir):
            p = os.path.join(self.dir, f)
            try:
                if os.path.isfile(p) and now - os.path.getmtime(p) > days * 86400:
                    os.remove(p)
            except OSError:
                pass

    def path(self, sid, ext=".wav"):
        if not sid or not all(c.isalnum() or c in "-_" for c in sid):
            raise ValueError("Mã nguồn âm thanh không hợp lệ")
        return os.path.join(self.dir, sid + ext)

    def add(self, wav, sr, name):
        import soundfile as sf
        wav = resample(np.asarray(wav, dtype=np.float32), sr, SR)
        peak = float(np.max(np.abs(wav))) if wav.size else 0.0
        if peak > 1.0:
            wav = wav / peak
        sid = uuid.uuid4().hex[:12]
        sf.write(self.path(sid), wav, SR, subtype="PCM_16")
        meta = {"id": sid, "name": name, "duration": round(len(wav) / SR, 3), "created": time.time()}
        with open(self.path(sid, ".json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False)
        with self.lock:
            self.cache[sid] = wav
            self._trim_cache()
        return dict(meta, file=f"editor/{sid}.wav")

    def _trim_cache(self):
        while len(self.cache) > 6:
            self.cache.pop(next(iter(self.cache)))

    def load(self, sid):
        with self.lock:
            if sid in self.cache:
                return self.cache[sid]
        import soundfile as sf
        p = self.path(sid)
        if not os.path.isfile(p):
            raise ValueError("Nguồn âm thanh đã bị xoá (quá 3 ngày) — hãy thêm lại file")
        wav, sr = sf.read(p, dtype="float32", always_2d=False)
        if wav.ndim > 1:
            wav = wav.mean(axis=1)
        wav = resample(wav, sr, SR)
        with self.lock:
            self.cache[sid] = wav
            self._trim_cache()
        return wav

    def meta(self, sid):
        try:
            with open(self.path(sid, ".json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {"id": sid, "name": sid}

    # ---- ghep theo EDL ------------------------------------------------------------
    def render(self, edl, fade_ms=6):
        """Noi cac doan, giao nhau mem vai ms o moi cho noi de khong bi tieng 'tach'."""
        parts = []
        f = int(SR * fade_ms / 1000)
        for seg in edl or []:
            if seg.get("src") == "silence":           # khoang lang chen tay
                parts.append(np.zeros(max(0, int(round((float(seg.get("b", 0)) - float(seg.get("a", 0))) * SR))),
                                      dtype=np.float32))
                continue
            wav = self.load(str(seg.get("src")))
            a = max(0, int(round(float(seg.get("a", 0)) * SR)))
            b = min(len(wav), int(round(float(seg.get("b", 0)) * SR)))
            if b - a < 8:
                continue
            x = wav[a:b].copy()
            g = float(seg.get("gain", 1.0) or 1.0)
            if abs(g - 1.0) > 1e-3:
                x *= g
            k = min(f, len(x) // 4)
            if k > 1:
                x[:k] *= np.linspace(0, 1, k, dtype=np.float32)
                x[-k:] *= np.linspace(1, 0, k, dtype=np.float32)
            parts.append(x)
        if not parts:
            raise ValueError("Chưa có đoạn âm thanh nào")
        return np.concatenate(parts).astype(np.float32)

    # ---- phat hien tieng noi ------------------------------------------------------------
    def _vad_model(self):
        if self._vad is not None or self._vad_failed:
            return self._vad
        try:
            import onnxruntime as ort
            p = os.path.join(self.models_dir, "silero_vad.onnx")
            if not os.path.isfile(p) or os.path.getsize(p) < 500_000:
                for url in VAD_URLS:
                    try:
                        log.info("Tai Silero VAD: %s", url)
                        req = urllib.request.Request(url, headers={"User-Agent": "OmniVoiceStudio/2"})
                        with urllib.request.urlopen(req, timeout=60) as r:
                            data = r.read()
                        if len(data) > 500_000:
                            with open(p + ".part", "wb") as fh:
                                fh.write(data)
                            os.replace(p + ".part", p)
                            break
                    except Exception as e:  # noqa: BLE001
                        log.warning("Tai VAD loi (%s): %s", url, e)
            opt = ort.SessionOptions()
            opt.inter_op_num_threads = 1
            opt.intra_op_num_threads = 1
            self._vad = ort.InferenceSession(p, opt, providers=["CPUExecutionProvider"])
        except Exception as e:  # noqa: BLE001
            log.warning("Khong dung duoc Silero VAD (%s) -> dung bo do nang luong", e)
            self._vad_failed = True
            self._vad = None
        return self._vad

    def _silero_probs(self, x16):
        sess = self._vad_model()
        if sess is None:
            return None
        names = [i.name for i in sess.get_inputs()]
        n = 512
        probs = []
        if "state" in names:          # Silero v5
            state = np.zeros((2, 1, 128), dtype=np.float32)
            ctx = np.zeros((1, 64), dtype=np.float32)
            srv = np.array(16000, dtype=np.int64)
            for i in range(0, len(x16) - n + 1, n):
                chunk = x16[i:i + n][None, :]
                inp = np.concatenate([ctx, chunk], axis=1)
                out, state = sess.run(None, {"input": inp, "state": state, "sr": srv})
                ctx = inp[:, -64:]
                probs.append(float(np.asarray(out).reshape(-1)[0]))
        elif "h" in names:            # Silero v4
            h = np.zeros((2, 1, 64), dtype=np.float32)
            c = np.zeros((2, 1, 64), dtype=np.float32)
            srv = np.array(16000, dtype=np.int64)
            for i in range(0, len(x16) - n + 1, n):
                out, h, c = sess.run(None, {"input": x16[i:i + n][None, :], "h": h, "c": c, "sr": srv})
                probs.append(float(np.asarray(out).reshape(-1)[0]))
        else:
            return None
        return np.asarray(probs, dtype=np.float32), n / 16000.0

    @staticmethod
    def _energy_probs(x16):
        hop = 320                      # 20 ms
        n = len(x16) // hop
        if n < 3:
            return np.zeros(0, dtype=np.float32), hop / 16000.0
        fr = x16[: n * hop].reshape(n, hop)
        db = 10 * np.log10(np.mean(fr ** 2, axis=1) + 1e-10)
        floor = np.percentile(db, 10)
        top = np.percentile(db, 95)
        thr = max(floor + 0.35 * (top - floor), top - 38)
        p = 1.0 / (1.0 + np.exp(-(db - thr) / 2.0))
        return p.astype(np.float32), hop / 16000.0

    def regions_of(self, wav, sr=SR):
        """Vung co tieng noi [[a,b],...] cua 1 mang am thanh + ten bo do."""
        x16 = resample(wav, sr, 16000)
        res, engine = None, "energy"
        try:
            res = self._silero_probs(x16)
            if res is not None:
                engine = "silero"
        except Exception as e:  # noqa: BLE001
            log.warning("Silero VAD loi: %s", e)
        if res is None:
            res = self._energy_probs(x16)
        probs, step = res
        on, off = (0.5, 0.35) if engine == "silero" else (0.6, 0.4)
        regions, cur = [], None
        for i, pr in enumerate(probs):
            t = i * step
            if cur is None and pr >= on:
                cur = t
            elif cur is not None and pr < off:
                regions.append([cur, t])
                cur = None
        if cur is not None:
            regions.append([cur, len(probs) * step])
        merged = []
        for a, b in regions:
            if merged and a - merged[-1][1] < 0.12:
                merged[-1][1] = b
            else:
                merged.append([a, b])
        return [[round(a, 3), round(b, 3)] for a, b in merged if b - a >= 0.12], engine

    def speech(self, sid):
        """Cac vung co tieng noi cua 1 nguon. Luu lai de dung lan sau."""
        cp = self.path(sid, ".vad.json")
        if os.path.isfile(cp):
            try:
                with open(cp, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                pass
        wav = self.load(sid)
        regions, engine = self.regions_of(wav)
        out = {"regions": regions, "engine": engine, "duration": round(len(wav) / SR, 3)}
        try:
            with open(cp, "w", encoding="utf-8") as f:
                json.dump(out, f)
        except OSError:
            pass
        return out


def _speech_ratio(regions, a, b):
    tot = 0.0
    for x, y in regions:
        if y <= a:
            continue
        if x >= b:
            break
        tot += min(y, b) - max(x, a)
    return tot / max(1e-6, b - a)


def best_windows(wav, sr, regions, scorer, min_s=8.0, max_s=15.0, top=3, progress=None, check=None):
    """Tim cac doan giong sach nhat, nhieu tieng noi (de nhan ban giong). Tra ve [{a,b,score,mos,speech}]."""
    T = len(wav) / sr
    if T <= min_s + 0.5:
        return [{"a": 0.0, "b": round(T, 3), "score": None, "mos": None, "speech": round(_speech_ratio(regions, 0, T), 2)}]
    L = min(max_s, max(min_s, 12.0), T)
    n_win = 90
    step = max(0.75, (T - L) / n_win)
    cands = []
    t = 0.0
    while t + L <= T + 1e-6:
        a, b = t, t + L
        # dua mep vao cho lang gan nhat (khong cat giua chu)
        for x, y in regions:
            if x <= a < y:
                a = x if a - x < 1.0 else a
            if x < b <= y:
                b = y if y - b < 1.0 and y - a <= max_s else b
        sp = _speech_ratio(regions, a, b)
        if sp >= 0.6:
            cands.append([round(a, 3), round(b, 3), sp])
        t += step
    if not cands:
        cands = [[0.0, round(L, 3), _speech_ratio(regions, 0, L)]]
    out = []
    for i, (a, b, sp) in enumerate(cands):
        if check:
            check()
        seg = wav[int(a * sr):int(b * sr)]
        m = scorer(seg, sr)
        out.append({"a": a, "b": b, "speech": round(float(sp), 2), "mos": round(float(m["ovrl"]), 2),
                    "score": round(float(m["ovrl"] + 0.3 * m["p808"] + 0.6 * sp), 3)})
        if progress:
            progress(i + 1, len(cands))
    out.sort(key=lambda r: -r["score"])
    picked = []
    for r in out:
        if all(r["b"] <= p["a"] or r["a"] >= p["b"] for p in picked):
            picked.append(r)
        if len(picked) >= top:
            break
    return picked


def diarize(wav, sr, regions, embed, k=None, progress=None, check=None, win=2.0):
    """Gom nhom nguoi noi: dau van giong cho tung khuc ~2 giay roi gom nhom (lien ket trung binh, cosine).
    Tra ve (doan [{a,b,spk}], so nguoi)."""
    pieces = []
    for x, y in regions:
        t = x
        while y - t >= 0.6:
            e = min(y, t + win)
            if y - e < 0.6:
                e = y
            pieces.append([t, e])
            t = e
    if not pieces:
        return [], 0
    pieces = pieces[:600]
    E = []
    for i, (a, b) in enumerate(pieces):
        if check:
            check()
        E.append(embed(wav[int(a * sr):int(b * sr)], sr))
        if progress:
            progress(i + 1, len(pieces))
    E = np.asarray(E, dtype=np.float64)
    E /= np.linalg.norm(E, axis=1, keepdims=True) + 1e-9
    n = len(E)
    S = E @ E.T
    clusters = [[i] for i in range(n)]
    sim = S.copy()
    np.fill_diagonal(sim, -np.inf)
    alive = list(range(n))
    size = np.ones(n)
    thr = 0.55
    while len(alive) > 1:
        sub = sim[np.ix_(alive, alive)]
        idx = np.unravel_index(np.argmax(sub), sub.shape)
        i, j = alive[idx[0]], alive[idx[1]]
        best = sim[i, j]
        if k:
            if len(alive) <= k:
                break
        elif best < thr:
            break
        # gop j vao i (lien ket trung binh)
        for m in alive:
            if m in (i, j):
                continue
            v = (sim[i, m] * size[i] + sim[j, m] * size[j]) / (size[i] + size[j])
            sim[i, m] = sim[m, i] = v
        size[i] += size[j]
        clusters[i] += clusters[j]
        clusters[j] = []
        alive.remove(j)
    groups = [clusters[i] for i in alive]
    # nhom nho (< 3% thoi luong) gop vao nhom gan nhat
    durs = [sum(pieces[p][1] - pieces[p][0] for p in g) for g in groups]
    total = sum(durs) or 1
    cents = [E[g].mean(0) for g in groups]
    big = [i for i, d in enumerate(durs) if d / total >= 0.03] or [int(np.argmax(durs))]
    label = np.zeros(n, dtype=int)
    for gi, g in enumerate(groups):
        tgt = gi if gi in big else max(big, key=lambda b: float(cents[gi] @ cents[b]))
        for p in g:
            label[p] = tgt
    # danh so nguoi theo thu tu xuat hien
    order, mapping = [], {}
    for p in range(n):
        if label[p] not in mapping:
            mapping[label[p]] = len(mapping)
    segs = []
    for p in range(n):
        a, b = pieces[p]
        spk = mapping[label[p]]
        if segs and segs[-1]["spk"] == spk and a - segs[-1]["b"] < 0.6:
            segs[-1]["b"] = round(b, 3)
        else:
            segs.append({"a": round(a, 3), "b": round(b, 3), "spk": spk})
    return segs, len(mapping)
