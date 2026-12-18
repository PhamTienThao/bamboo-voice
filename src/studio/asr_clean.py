# -*- coding: utf-8 -*-
"""Chong "ao giac" cua Whisper khi nhan dang tieng Viet.

Whisper hoc tu rat nhieu video YouTube nen khi gap doan im lang / tieng nho / nhac nen no hay "bia" ra cac cau
chao cuoi video ("Hay subscribe cho kenh Ghien Mi Go de khong bo lo nhung video hap dan", "Cam on cac ban da xem
video"...). Module nay:
  1) prep(): bo khoang lang (dau/cuoi/giua), chuan am luong truoc khi nhan dang
  2) clean_text() / clean_words(): xoa cac cau bia quen thuoc khoi ket qua
"""
import re

import numpy as np

# Cac cau Whisper hay bia (chi chua dau hieu rat dac trung, khong dung toi loi that kieu "theo doi kenh Tan A")
_SENT = r"(?:[^.!?\n]|\.(?=\w))*"
HALLU = [re.compile(p, re.I) for p in (
    _SENT + r"gh[iiề]+n\s+m[ìi]\s+g[õo]" + _SENT,                         # Ghien Mi Go
    _SENT + r"kh[ôo]ng\s+b[ỏo]\s+l[ỡo]\s+(?:nh[ữu]ng|c[áa]c)\s+video" + _SENT,
    _SENT + r"video\s+h[ấa]p\s+d[ẫa]n" + _SENT,
    r"(?:xin\s+)?c[ảa]m\s+[ơo]n\s+(?:c[áa]c\s+b[ạa]n|m[ọo]i\s+ng[ưu][ờo]i|qu[ýy]\s+v[ịi])\s+đ[ãa]\s+"
    r"(?:xem|theo\s+d[õo]i|l[ắa]ng\s+nghe)\s+(?:video|clip)" + _SENT,
    r"h[ẹe]n\s+g[ặa]p\s+l[ạa]i\s+(?:c[áa]c\s+b[ạa]n\s+)?(?:trong|[ởo])\s+(?:nh[ữu]ng|c[áa]c)\s+(?:video|clip)" + _SENT,
    r"(?:h[ãa]y\s+)?(?:like|đ[ăa]ng\s+k[ýy])\s*(?:,|v[àa])\s*(?:share|subscribe|chia\s+s[ẻe])\s+(?:video|k[êe]nh)" + _SENT,
    r"(?:h[ãa]y\s+)?subscribe\s+(?:cho\s+)?k[êe]nh\s+(?:đ[ểe]|nh[ée])\b" + _SENT,
    r"ph[ụu]\s+đ[ềe]\s+(?:đ[ưu][ợo]c\s+)?(?:th[ựu]c\s+hi[ệe]n|t[ạa]o|l[àa]m|d[ịi]ch)\s+b[ởo]i" + _SENT,
    r"(?:subtitles?|captions?)\s+by" + _SENT,
    r"amara\s*\.?\s*org" + _SENT,
    r"la\s+la\s+school" + _SENT,
    r"thanks?\s+(?:you\s+)?for\s+watching" + _SENT,
)]


def clean_text(text):
    """Xoa cac cau bia; gop khoang trang. Tra ve "" neu khong con gi."""
    t = (text or "").strip()
    if not t:
        return ""
    for rx in HALLU:
        t = rx.sub(" ", t)
    t = re.sub(r"\s+([,.!?])", r"\1", t)
    t = re.sub(r"(^|[.!?]\s*)[,.!?]+", r"\1", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" ,")
    # Whisper hay lap mot cum nhieu lan khi nghe tieng on -> gop lap qua 3 lan
    t = re.sub(r"\b((?:\S+\s+){0,6}?\S+)(?:\s+\1\b){3,}", r"\1", t, flags=re.I)
    return t if re.search(r"[\wÀ-ỹ]", t) else ""


def clean_words(words):
    """Bo cac chu thuoc cau bia trong danh sach [{'w','a','b'}]."""
    if not words:
        return words
    pos, starts = 0, []
    for w in words:
        starts.append(pos)
        pos += len(w["w"]) + 1
    text = " ".join(w["w"] for w in words)
    drop = set()
    for rx in HALLU:
        for m in rx.finditer(text):
            if not m.group(0).strip():
                continue
            for i, s in enumerate(starts):
                e = s + len(words[i]["w"])
                if s < m.end() and e > m.start():
                    drop.add(i)
    return [w for i, w in enumerate(words) if i not in drop]


def _resample16(x, sr):
    x = np.asarray(x, dtype=np.float32)
    if sr == 16000:
        return x
    n = int(round(len(x) * 16000 / sr))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32) if n > 0 else x[:0]


def speech_regions(x16, hop=320):
    """Vung co tieng (giay) bang do nang luong - nhanh, khong can mo hinh."""
    n = len(x16) // hop
    if n < 5:
        return [[0.0, len(x16) / 16000]] if len(x16) else []
    fr = x16[: n * hop].reshape(n, hop)
    db = 10 * np.log10(np.mean(fr ** 2, axis=1) + 1e-10)
    floor, top = np.percentile(db, 10), np.percentile(db, 97)
    if top - floor < 6:                       # gan nhu deu nhau: hoac toan tieng, hoac toan lang
        return [[0.0, len(x16) / 16000]] if top > -55 else []
    thr = max(floor + 0.3 * (top - floor), top - 40)
    on = db > thr
    regs, cur = [], None
    for i, v in enumerate(on):
        if v and cur is None:
            cur = i
        elif not v and cur is not None:
            regs.append([cur, i])
            cur = None
    if cur is not None:
        regs.append([cur, n])
    out = []
    for a, b in regs:
        a, b = a * hop / 16000, b * hop / 16000
        if out and a - out[-1][1] < 0.3:
            out[-1][1] = b
        else:
            out.append([a, b])
    return [r for r in out if r[1] - r[0] >= 0.12]


def prep(wav, sr, squeeze=True):
    """-> (am thanh 16 kHz da bo lang + chuan am luong, co_tieng_noi).
    squeeze=False: giu nguyen truc thoi gian (dung khi can moc thoi gian tung chu), chi chuan am luong."""
    x = _resample16(wav, sr)
    if x.size == 0:
        return x, False
    regs = speech_regions(x)
    if not regs or sum(b - a for a, b in regs) < 0.25:
        return x, False
    if squeeze:
        pad, gap = 0.2, np.zeros(int(16000 * 0.3), dtype=np.float32)
        parts = []
        for a, b in regs:
            parts.append(x[max(0, int((a - pad) * 16000)):min(len(x), int((b + pad) * 16000))])
            parts.append(gap)
        x = np.concatenate(parts[:-1]) if parts else x
    # chuan am luong: RMS phan co tieng ve ~ -20 dBFS, dinh toi da 0.95
    rms = float(np.sqrt(np.mean(x ** 2))) + 1e-9
    g = min(20.0, 0.1 / rms)
    pk = float(np.max(np.abs(x))) * g
    if pk > 0.95:
        g *= 0.95 / pk
    return (x * g).astype(np.float32), True
