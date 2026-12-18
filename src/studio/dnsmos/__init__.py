# -*- coding: utf-8 -*-
"""DNSMOS (Microsoft) - cham diem chat luong giong noi khong can ban goi y (thang 1–5).

SIG = do sach/tu nhien cua giong, BAK = do sach cua nen, OVRL = tong the, P808 = diem nghe theo chuan ITU-T P.808.
Mo hinh ONNX va cach tinh lay tu goi `speechmos` 0.0.1.1 (giay phep MIT, xem LICENSE.txt).
Dung de tu chon ban loc on tot nhat trong nhieu phuong an.
"""
import os
import threading

import numpy as np

SR = 16000
INPUT_LENGTH = 9.01
_HERE = os.path.dirname(os.path.abspath(__file__))
_lock = threading.Lock()
_sess = None


def _sessions():
    global _sess
    with _lock:
        if _sess is None:
            import onnxruntime as ort
            so = ort.SessionOptions()
            so.intra_op_num_threads = 2
            _sess = (ort.InferenceSession(os.path.join(_HERE, "sig_bak_ovr.onnx"), so, providers=["CPUExecutionProvider"]),
                     ort.InferenceSession(os.path.join(_HERE, "model_v8.onnx"), so, providers=["CPUExecutionProvider"]))
        return _sess


def _melspec(audio):
    import librosa
    mel = librosa.feature.melspectrogram(y=audio, sr=SR, n_fft=321, hop_length=160, n_mels=120)
    return ((librosa.power_to_db(mel, ref=np.max) + 40) / 40).T


def _poly(sig, bak, ovr):
    return (np.poly1d([-0.08397278, 1.22083953, 0.0052439])(sig),
            np.poly1d([-0.13166888, 1.60915514, -0.39604546])(bak),
            np.poly1d([-0.06766283, 1.11546468, 0.04602535])(ovr))


def score(y, sr, hop_s=3.0, max_windows=12):
    """Diem DNSMOS trung binh: {'sig','bak','ovrl','p808'}. Am thanh duoc dua ve 16 kHz, dinh 0.9."""
    from addons import _resample
    a = _resample(np.asarray(y, dtype=np.float32), int(sr), SR).astype(np.float32)
    pk = float(np.abs(a).max()) if a.size else 0.0
    if pk <= 1e-6:
        return {"sig": 1.0, "bak": 1.0, "ovrl": 1.0, "p808": 1.0}
    a = a / pk * 0.9
    n = int(INPUT_LENGTH * SR)
    while a.size < n:
        a = np.concatenate([a, a])
    starts = list(range(0, a.size - n + 1, int(hop_s * SR))) or [0]
    if len(starts) > max_windows:  # file dai: lay deu cac cua so tren toan bai
        starts = [starts[int(i)] for i in np.linspace(0, len(starts) - 1, max_windows)]
    s1, s2 = _sessions()
    res = []
    for st in starts:
        seg = a[st:st + n]
        p808 = s2.run(None, {"input_1": _melspec(seg[:-160]).astype(np.float32)[None]})[0][0][0]
        sig, bak, ovr = _poly(*s1.run(None, {"input_1": seg[None]})[0][0])
        res.append((sig, bak, ovr, p808))
    m = np.mean(np.array(res, dtype=np.float64), axis=0)
    return {"sig": round(float(m[0]), 2), "bak": round(float(m[1]), 2), "ovrl": round(float(m[2]), 2),
            "p808": round(float(m[3]), 2)}
