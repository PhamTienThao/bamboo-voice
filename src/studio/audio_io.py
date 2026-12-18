# -*- coding: utf-8 -*-
"""Doc/ghi am thanh. Dung soundfile neu co (ho tro WAV/MP3/FLAC/OGG), neu khong dung module wave."""
import io
import os
import wave

import numpy as np

try:
    import soundfile as sf  # noqa: F401
    HAVE_SF = True
except Exception:  # noqa: BLE001
    sf = None
    HAVE_SF = False


def _to_mono(data):
    data = np.asarray(data, dtype=np.float32)
    if data.ndim > 1:
        data = data.mean(axis=1)
    return data


def read_audio(src):
    """src: duong dan hoac bytes. Tra ve (float32 mono, sr)."""
    if HAVE_SF:
        f = io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src
        data, sr = sf.read(f, dtype="float32", always_2d=False)
        return _to_mono(data), int(sr)
    f = io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else open(src, "rb")
    with wave.open(f, "rb") as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    if sw == 2:
        a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sw == 4:
        a = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif sw == 1:
        a = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128.0
    else:
        raise ValueError("Định dạng WAV không hỗ trợ")
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    return a, sr


def write_audio(path, data, sr, fmt="wav"):
    """Ghi file. fmt: wav|mp3. Tra ve duong dan thuc te (co the doi sang .wav neu mp3 loi)."""
    data = np.clip(np.asarray(data, dtype=np.float32).reshape(-1), -1.0, 1.0)
    fmt = (fmt or "wav").lower()
    base, _ = os.path.splitext(path)
    if fmt == "flac" and HAVE_SF:
        out = base + ".flac"
        try:
            sf.write(out, data, sr, format="FLAC", subtype="PCM_16")
            return out
        except Exception:  # noqa: BLE001
            pass
    if fmt == "mp3" and HAVE_SF:
        out = base + ".mp3"
        try:
            sf.write(out, data, sr, format="MP3")
            return out
        except Exception:  # noqa: BLE001
            try:
                os.remove(out)
            except OSError:
                pass
    out = base + ".wav"
    if HAVE_SF:
        sf.write(out, data, sr, subtype="PCM_16")
    else:
        pcm = (data * 32767).astype("<i2").tobytes()
        with wave.open(out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(pcm)
    return out


def duration_of(path):
    try:
        if HAVE_SF:
            info = sf.info(path)
            return float(info.frames) / float(info.samplerate)
        with wave.open(path, "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:  # noqa: BLE001
        return 0.0


def best_clip(data, sr, min_sec=6.0, max_sec=12.0):
    """Cat doan dau dai ~6-12s, cat tai cho im lang nhat. Tra ve mang moi."""
    if len(data) <= max_sec * sr:
        return data
    hop = max(1, int(0.02 * sr))
    # bo khoang lang dau
    env = np.abs(data)
    thr = max(1e-4, float(np.percentile(env, 90)) * 0.05)
    nz = np.nonzero(env > thr)[0]
    start = max(0, int(nz[0]) - int(0.1 * sr)) if len(nz) else 0
    lo, hi = start + int(min_sec * sr), start + int(max_sec * sr)
    seg = data[lo:hi]
    n = len(seg) // hop
    if n > 0:
        rms = np.sqrt((seg[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
        cut = lo + int(np.argmin(rms)) * hop + hop // 2
    else:
        cut = start + int(10 * sr)
    return data[start:cut]
